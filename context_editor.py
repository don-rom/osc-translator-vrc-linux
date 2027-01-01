"""Редактор перекладу: мала нейронка на цьому ж комп'ютері.

Google Translate бачить лише один рядок і вірить кожному слову. Коли
розпізнавання помилилось («падри падають до двадцяти» замість «кадри»), він
так і перекладає: «Padres down to twenty». Редактор отримує цей рядок, дослівний
переклад Google і кілька попередніх фраз, здогадується, що було сказано, і
віддає виправлений рядок та його переклад.

Правило: гірше, ніж без редактора, бути не може. Не встиг, впав, повернув щось
підозріле — edit() дає None, і в чатбокс іде звичайний переклад Google.
Наприкінці модель окремо звіряє, чи виправлений рядок і англійський означають
те саме: людина не знає англійської і перевіряє переклад саме за цим рядком.

Модель крутить llama-server (llama.cpp). Встановлення: ./setup.sh context
"""
import atexit
import collections
import difflib
import glob
import os
import re
import socket
import subprocess
import threading
import time

import requests

HOST = "127.0.0.1"
PORT = 8082
CONTEXT_LINES   = 4      # скільки попередніх рядків показувати моделі
CONTEXT_MAX_AGE = 90.0   # с; після довшої мовчанки тема, найпевніше, інша
READY_TIMEOUT   = 120    # с на завантаження моделі
MAX_MISSES      = 3      # стільки запізнень поспіль — і редактор відпочиває
REST_TIME       = 30.0   # с
MIN_SIMILARITY  = 0.75   # менша схожість на почуте — це вже вигадка
MAX_RESTARTS    = 3

SYSTEM_PROMPT = """You correct and translate live speech of one VRChat player. The speaker mixes Ukrainian and Russian (surzhyk).
The phrase comes from speech recognition, so words can be wrong: the first letters may be missing, or a word may be replaced by one that only sounds similar. If a word does not fit, find the similar-sounding word that fits the earlier phrases. Typical topics: avatars, worlds, headsets, computers, games, friends, daily life.
Reply with exactly two lines.
Line 1: the phrase as it was really said. Fix only misheard words. Keep every other word exactly as it is, including Russian and slang words. If you are not sure, leave the word unchanged.
Line 2: natural spoken English translation of line 1. The speaker checks line 1 to know what line 2 says, so both lines must mean exactly the same: if you understood a misheard word, write the understood word in line 1; if you left a word unchanged in line 1, translate it literally or keep it as a name. The literal machine translation is made without context: keep it where it is right, fix it where it is wrong or unnatural.
Use only the last phrase, even if it is an unfinished part of a sentence. Do not repeat earlier phrases and do not add anything that was not said."""

# (попередні фрази, розпізнаний рядок, переклад Google, виправлений рядок, переклад)
EXAMPLES = [
    (["Вчора скачав нову гру."], "Рафіка там просто супер.",
     "Rafika is just super there.",
     "Графіка там просто супер.", "The graphics there are just great."),
    ([], "Дай мені води, бо я хочу пить.",
     "Give me some water, because I want to drink.",
     "Дай мені води, бо я хочу пить.", "Give me some water, I'm thirsty."),
    (["Ми сидимо коло костра.", "Дуже холодно."], "Підкинь ще трохи кров.",
     "Throw in some more blood.",
     "Підкинь ще трохи дров.", "Throw some more wood on."),
    (["Моя сестра приїхала з Польщі."], "Она там рабо та є вже два год а.",
     "She has been working there for two years.",
     "Она там работає вже два года.", "She's been working there for two years already."),
]


CHECK_PROMPT = """You check translations from surzhyk (mixed Ukrainian and Russian) to English. Compare every word that carries meaning. Answer "same" if the English says the same thing as the original, freely worded is fine. Answer "different" if any noun, verb or adjective means something else, was invented, or if the original contains a wrong word that the translation silently replaced."""

CHECK_EXAMPLES = [
    ("Батарейка здохла за годину.", "The battery died in an hour.", "same"),
    ("Падри падають до тридцяти.", "The frame rate drops to thirty.", "different"),
    ("Він по-русськи не понімає.", "He doesn't understand Russian.", "same"),
    ("Пішли в сад, там тихо.", "Let's go to the house, it's quiet there.", "different"),
    ("Короче, я вже задовбався чекати.", "Anyway, I'm sick of waiting.", "same"),
    ("Я так встав, що ледве йду.", "I'm so angry that I can barely walk.", "different"),
]


def supports(src_lang, dest_lang):
    """Підказка і приклади написані й перевірені лише для цієї пари."""
    return src_lang in ("uk", "ru", "auto") and dest_lang == "en"


def _user_message(earlier, phrase, literal):
    lines = ["Earlier: " + " ".join(earlier)] if earlier else []
    lines.append(f"Phrase: {phrase}")
    if literal:
        lines.append(f"Literal machine translation: {literal}")
    return "\n".join(lines)


def build_messages(earlier, phrase, literal):
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for ex_earlier, ex_phrase, ex_literal, fixed, answer in EXAMPLES:
        messages.append({"role": "user",
                         "content": _user_message(ex_earlier, ex_phrase, ex_literal)})
        messages.append({"role": "assistant", "content": f"{fixed}\n{answer}"})
    messages.append({"role": "user", "content": _user_message(earlier, phrase, literal)})
    return messages


def build_check(fixed, translated):
    """Чи означають обидва рядки те саме: людина звіряє переклад за нижнім."""
    def pair(original, english):
        return {"role": "user", "content": f"Original: {original}\nEnglish: {english}"}
    messages = [{"role": "system", "content": CHECK_PROMPT}]
    for original, english, verdict in CHECK_EXAMPLES:
        messages += [pair(original, english), {"role": "assistant", "content": verdict}]
    return messages + [pair(fixed, translated)]


def _plain(text):
    return re.sub(r"[^\w]+", " ", text.lower()).strip()


def sound_similarity(heard, fixed):
    """0…1: наскільки виправлений рядок схожий на почутий (без пробілів)."""
    a, b = (_plain(t).replace(" ", "") for t in (heard, fixed))
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _same_ending(text, heard):
    """Рядок реального часу часто обривається посеред речення, а модель ставить
    у кінці крапку. Якщо її не було в почутому, прибираємо."""
    unfinished = heard.rstrip()[-1:] not in tuple(".!?…")
    return text[:-1] if unfinished and re.search(r"[^.]\.$", text) else text


def parse_answer(answer, phrase, literal, previous_answer, previous_phrase):
    """(виправлений рядок, переклад) або None, якщо відповідь підозріла."""
    lines = [line.strip() for line in answer.splitlines() if line.strip()]
    if len(lines) != 2:
        return None
    fixed, translated = lines
    if not re.search(r"[а-яіїєґё]", fixed, re.I) or re.search(r"[а-яіїєґё]", translated, re.I):
        return None
    # Помилка розпізнавання звучить схоже на сказане. Якщо рядок змінився
    # сильніше, модель не виправила його, а вигадала новий.
    if sound_similarity(phrase, fixed) < MIN_SIMILARITY:
        return None
    if len(translated) > 2 * len(literal or phrase) + 25:
        return None   # пояснення замість перекладу
    # Малі моделі інколи повторюють попередню фразу замість нової.
    before = _plain(previous_answer)
    if (len(before.split()) >= 3 and before in _plain(translated)
            and _plain(previous_phrase) != _plain(phrase)
            and before not in _plain(literal or "")):
        return None
    return _same_ending(fixed, phrase), _same_ending(translated, phrase)


def find_files(directory):
    """(llama-server, модель) або None, якщо редактор не встановлено."""
    server = os.path.join(directory, "llama-server")
    model = os.environ.get("VRC_CONTEXT_MODEL") or next(
        iter(sorted(glob.glob(os.path.join(directory, "*.gguf")))), "")
    return (server, model) if os.path.isfile(server) and os.path.isfile(model) else None


class ContextEditor:
    def __init__(self, server, model, gpu_layers, timeout=3.5, threads=4,
                 preexec=None, log=print):
        self._command = [server, "-m", model, "--host", HOST,
                         "-ngl", str(gpu_layers), "-t", str(threads),
                         "-c", "3072", "-np", "2", "--kv-unified", "--jinja", "--reasoning-budget", "0"]
        self._timeout = timeout
        self._preexec = preexec
        self._log = log
        self._http = requests.Session()
        self._http.trust_env = False   # localhost — повз системний проксі
        self._history = collections.deque(maxlen=CONTEXT_LINES)  # (час, рядок)
        self._previous = ("", "")      # (рядок, відповідь)
        self._proc = None
        self._url = ""
        self._ready = threading.Event()
        self._stopping = False
        self._misses = 0
        self._rest_until = 0.0
        self._restarts = 0
        atexit.register(self.stop)

    # ── процес ───────────────────────────────────────────────────────────────
    def start(self):
        """Завантажує модель у фоні: перекладач тим часом уже працює."""
        self._ready.clear()
        threading.Thread(target=self._run, daemon=True).start()

    def _setup_child(self):
        if self._preexec:
            self._preexec()
        os.nice(10)   # гра важливіша

    def _run(self):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((HOST, PORT))
            except OSError:
                sock.bind((HOST, 0))
            port = sock.getsockname()[1]
        self._url = f"http://{HOST}:{port}"
        proc = None
        try:
            # Popen тут, а не в start(): PR_SET_PDEATHSIG спрацьовує на смерть
            # ПОТОКУ, що породив процес, тому цей потік живе, доки живе сервер.
            proc = self._proc = subprocess.Popen(
                self._command + ["--port", str(port)],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                preexec_fn=self._setup_child)
            deadline = time.monotonic() + READY_TIMEOUT
            while proc.poll() is None and time.monotonic() < deadline:
                try:
                    if self._http.get(self._url + "/health", timeout=1).ok:
                        # Прогрів: перший запит обробляє всю підказку.
                        warm = time.monotonic() + 60
                        self._chat(0, build_messages([], "Привіт!", "Hello!"), 20, warm)
                        self._chat(1, build_check("Привіт!", "Hello!"), 3, warm)
                        self._ready.set()
                        self._log("готовий: виправляю переклад за контекстом.")
                        break
                except requests.RequestException:
                    pass
                time.sleep(0.3)
            else:
                proc.kill()
            proc.wait()
        except OSError as e:
            self._log(f"не запустився: {e}")
        self._ready.clear()
        if self._stopping:
            return
        self._restarts += 1
        if self._restarts <= MAX_RESTARTS:
            self._log("процес завершився, перезапускаю.")
            time.sleep(1)
            self.start()
        else:
            self._log("не працює, далі лише Google Translate.")

    def stop(self):
        self._stopping = True
        proc = self._proc
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()

    # ── переклад ─────────────────────────────────────────────────────────────
    def _chat(self, slot, messages, max_tokens, deadline):
        # Окремий слот на кожен вид запиту: спільний початок лишається в кеші.
        reply = self._http.post(
            self._url + "/v1/chat/completions",
            timeout=max(0.05, deadline - time.monotonic()),
            json={"messages": messages, "temperature": 0, "max_tokens": max_tokens,
                  "id_slot": slot, "cache_prompt": True,
                  "chat_template_kwargs": {"enable_thinking": False}})
        reply.raise_for_status()
        choice = reply.json()["choices"][0]
        return choice["message"]["content"].strip(), choice["finish_reason"] == "stop"

    def edit(self, phrase, literal):
        """(виправлений рядок, його переклад) або None, якщо певності немає.

        literal — переклад Google; None, якщо він недоступний.
        """
        now = time.monotonic()
        earlier = [text for at, text in self._history if now - at < CONTEXT_MAX_AGE]
        result = None
        if self._ready.is_set() and now >= self._rest_until:
            # Без Google показувати більше нічого, тож чекаємо довше.
            deadline = now + (self._timeout if literal else 2 * self._timeout)
            try:
                result = self._edit(earlier, phrase, literal, deadline)
                self._misses = 0
            except (requests.RequestException, ValueError, KeyError, IndexError):
                self._misses += 1
                if self._misses >= MAX_MISSES:
                    self._misses = 0
                    self._rest_until = time.monotonic() + REST_TIME
                    self._log(f"не встигає, {REST_TIME:.0f} с перекладає лише Google.")
        fixed, translated = result or (phrase, literal or "")
        self._history.append((now, fixed))   # далі як контекст — уже виправлене
        self._previous = (phrase, translated)
        return result

    def _edit(self, earlier, phrase, literal, deadline):
        answer, complete = self._chat(0, build_messages(earlier, phrase, literal), 120, deadline)
        previous_phrase, previous_answer = self._previous
        result = complete and parse_answer(answer, phrase, literal,
                                           previous_answer, previous_phrase)
        if not result:
            return None
        verdict, _ = self._chat(1, build_check(*result), 3, deadline)
        return result if verdict.lower().startswith("same") else None
