import subprocess
import threading
import os
import time
import sys
import queue
import json
import re
import wave
import io
import atexit
import collections
import ctypes
import difflib
from concurrent.futures import Future
import signal
import socket
import tempfile
import numpy as np
from pythonosc import udp_client, dispatcher, osc_server
from googletrans import Translator
from googletrans.constants import LANGUAGES
import context_editor
try:
    import requests
except ImportError:
    requests = None
try:
    from moonshine_voice import Transcriber as MoonshineTranscriber, ModelArch, get_model_for_language
except ImportError:
    MoonshineTranscriber = None

# ── Режим «канал» ────────────────────────────────────────────────────────────
# Виставляється, коли бота запускає osc-chatbox. Оголошено НА САМОМУ ПОЧАТКУ
# навмисно: у цьому режимі stdout — це потік JSON для батьківського процесу,
# тож усю людську діагностику (а її друкують ще до ініціалізації бекендів)
# треба відвести в stderr, інакше вона поламає розбір.
PIPE_MODE = os.environ.get("OSC_CHATBOX_PIPE") == "1"

if PIPE_MODE:
    _stderr_print = print

    def print(*args, **kwargs):          # noqa: A001 — навмисне затінення
        kwargs.setdefault("file", sys.stderr)
        _stderr_print(*args, **kwargs)

def emit(payload):
    """Один JSON-рядок у stdout. Пишемо і флашимо одразу — читач блокується."""
    try:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    except Exception:
        pass

def status(state, text=""):
    """Повідомити батьківський процес про стан (готовий / помилка / мікрофон)."""
    if PIPE_MODE:
        emit({"t": "status", "state": state, "text": text})

_exit_code = 0

def fail(text):
    """Зупинити бота з будь-якого потоку, пояснивши причину батьківському процесу."""
    global _exit_code
    _exit_code = 1
    status("error", text)
    os.kill(os.getpid(), signal.SIGTERM)

# ── Кольори ──────────────────────────────────────────────────────────────────
RESET  = "\033[0m"
GREEN  = "\033[0;32m"
RED    = "\033[0;31m"
YELLOW = "\033[1;33m"
CYAN   = "\033[0;36m"

# ── Налаштування за замовчуванням ─────────────────────────────────────────────
VRC_IP            = "127.0.0.1"
SEND_PORT         = 9000
LISTEN_PORT       = 9001
# Якщо 9001 вже зайнятий іншою OSC-програмою (напр. vrscale daemon), бот стає
# сюди — а та програма пересилає йому пакети від VRChat. VRChat шле OSC лише на
# ОДИН порт, тому двоє слухачів 9001 одночасно неможливі.
LISTEN_PORT_FALLBACK = 9002
DELAY_DISPLAY     = 12.0
SRC_LANG          = "uk"
DEST_LANG         = "en"
SILENCE_THRESHOLD = 800
MODEL_SIZE        = "small"
CPU_FALLBACK_MODEL = "small"   # чим підміняти модель, коли падаємо на CPU
BOT_MODE          = "realtime"
DEVICE            = "cpu"   # cpu | gpu | moonshine
MIC_TARGET        = os.environ.get("VRC_MIC_TARGET", "easyeffects_source")

# ── Адаптивна швидкість виводу ────────────────────────────────────────────────
MIN_CHUNK_DELAY  = 0.45
MAX_CHUNK_DELAY  = 1.60
MAX_FINAL_DELAY  = 2.50
BACKLOG_DECAY    = 0.75
# VRChat за надто часті повідомлення глушить чатбокс на ~30 с. Офіційного числа
# немає; за спостереженнями гравців межа — близько 1.25–1.5 с.
CHATBOX_MIN_INTERVAL = 1.3

# ── Життєвий цикл дочірніх процесів ──────────────────────────────────────────
# whisper-server / parakeet-serve тримають модель у VRAM і живуть стільки ж,
# скільки бот. Якщо бота вбити через SIGKILL, atexit не виконається і дочірній
# процес лишиться сиротою з зайнятою відеопам'яттю. PR_SET_PDEATHSIG наказує
# ядру надіслати дитині SIGTERM у мить смерті батька — незалежно від того, як
# саме батько помер.
PR_SET_PDEATHSIG = 1

def _die_with_parent():
    """preexec_fn для дочірніх процесів: помирати разом із ботом."""
    try:
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(PR_SET_PDEATHSIG, signal.SIGTERM)
    except Exception:
        pass
    os.setpgrp()  # свій process group, щоб Ctrl+C у терміналі не бив по дитині двічі

# ── whisper-server (постійний процес, модель у VRAM один раз) ────────────────
WHISPER_SERVER_HOST = "127.0.0.1"
WHISPER_SERVER_PORT = 8081
WHISPER_SERVER_URL  = f"http://{WHISPER_SERVER_HOST}:{WHISPER_SERVER_PORT}"
_whisper_server_proc = None

# Корінь проєкту визначаємо від розташування цього файлу, а не від $HOME —
# інакше при переміщенні теки (напр. в іншу домашню теку) бінарники
# й моделі не знаходяться, і всі GPU-бекенди мовчки падають у fallback на CPU.
BASE_DIR        = os.path.dirname(os.path.abspath(__file__))
WHISPER_CPP_DIR = os.path.join(BASE_DIR, "whisper-cpp")
WHISPER_CLI     = os.path.join(WHISPER_CPP_DIR, "whisper-cli")
WHISPER_SERVER_BIN = os.path.join(WHISPER_CPP_DIR, "whisper-server")
WHISPER_LIB_ENV = WHISPER_CPP_DIR  # LD_LIBRARY_PATH

PARAKEET_DIR    = os.path.join(BASE_DIR, "whisper-cpp-src")
PARAKEET_CLI    = os.path.join(PARAKEET_DIR, "build", "bin", "parakeet-cli")
PARAKEET_SERVE_BIN = os.path.join(PARAKEET_DIR, "build", "bin", "parakeet-serve")
CONTEXT_DIR     = os.path.join(BASE_DIR, "translate-llm")   # редактор перекладу
CONTEXT_SERVER_BIN = os.path.join(CONTEXT_DIR, "llama-server")
_parakeet_lock  = threading.Lock()
_parakeet_proc  = None
PARAKEET_READY_TIMEOUT = 120  # с на завантаження моделі у VRAM
PARAKEET_REPLY_TIMEOUT = 30   # с на одну фразу (зазвичай ~0.1 с)

def parakeet_model_file(model_size):
    """
    MODEL_SIZE прилітає з аргументів start.sh як "parakeet-tdt-0.6b-v3-{variant}"
    (напр. "parakeet-tdt-0.6b-v3-f32"). Реальний файл на диску:
    "ggml-parakeet-tdt-0.6b-v3-{variant}.bin" — тобто повний рядок model_size
    без змін просто підставляється в "ggml-{model_size}.bin".
    """
    return os.path.join(PARAKEET_DIR, "models", f"ggml-{model_size}.bin")

def start_parakeet_serve(model_size):
    """Запускає довгоживучий parakeet-serve, чекає на рядок READY."""
    global _parakeet_proc
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = WHISPER_LIB_ENV + ":" + env.get("LD_LIBRARY_PATH", "")
    env["PARAKEET_CONFIDENCE"] = "1"
    if SRC_LANG in ("uk", "ru"):
        # Коротку фразу модель інколи чує іншою мовою («To ja ponę» замість
        # «Та я поняв»). Чітка англійська лишається англійською. Перевірено на
        # 238 живих фразах: 3 — найбільше збігів із Whisper, далі губиться англійська.
        env.setdefault("PARAKEET_LATIN_BIAS", "3")
    _parakeet_proc = subprocess.Popen(
        [PARAKEET_SERVE_BIN, "-m", parakeet_model_file(model_size)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        text=True,
        bufsize=1,  # line-buffered
        preexec_fn=_die_with_parent,
    )
    # readline() блокується назавжди, якщо процес помер до друку READY
    # (напр. пошкоджена модель) — сторожовий таймер це розриває.
    proc = _parakeet_proc
    watchdog = threading.Timer(PARAKEET_READY_TIMEOUT, lambda: proc.kill())
    watchdog.daemon = True
    watchdog.start()
    try:
        ready_line = proc.stdout.readline()
    finally:
        watchdog.cancel()
    if ready_line.strip() == "READY":
        return True
    stop_parakeet_serve(graceful=False)
    return False

def stop_parakeet_serve(graceful=True):
    global _parakeet_proc
    if _parakeet_proc is None:
        return
    proc, _parakeet_proc = _parakeet_proc, None
    if graceful:
        try:
            proc.stdin.write("###QUIT###\n")
            proc.stdin.flush()
        except Exception:
            pass
    else:
        proc.kill()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

atexit.register(stop_parakeet_serve)

# ── Аргументи ─────────────────────────────────────────────────────────────────
def _number_arg(text, default, name):
    """Число з аргументу. Кожне окремо: раніше одна описка («12,5» чи «800 »)
    мовчки скидала ВСІ налаштування — мови, модель і режим — до типових."""
    try:
        return type(default)(float(text.strip().replace(",", ".")))
    except (ValueError, OverflowError):
        print(f"{YELLOW}[Параметри]{RESET} {name}: «{text}» — не число, беру {default}.")
        return default

# Коди країн, які часто пишуть замість кодів мов.
LANG_ALIASES = {"ua": "uk", "jp": "ja", "cz": "cs", "kr": "ko", "cn": "zh-cn",
                "zh": "zh-cn", "gr": "el", "dk": "da"}

def _language_arg(text, allow_auto=False):
    code = text.strip().lower()
    code = LANG_ALIASES.get(code, code)
    if code in LANGUAGES or (allow_auto and code == "auto"):
        return code
    print(f"{RED}[Параметри]{RESET} Невідомий код мови «{text}». "
          f"Приклади: uk, en, de, pl, ja.")
    status("error", f"невідомий код мови «{text}»")
    sys.exit(1)

if len(sys.argv) >= 7:
    DELAY_DISPLAY     = _number_arg(sys.argv[1], DELAY_DISPLAY, "Час відображення")
    SRC_LANG          = _language_arg(sys.argv[2], allow_auto=True)
    DEST_LANG         = _language_arg(sys.argv[3])
    SILENCE_THRESHOLD = _number_arg(sys.argv[4], SILENCE_THRESHOLD, "Поріг шуму")
    MODEL_SIZE        = sys.argv[5]
    BOT_MODE          = sys.argv[6]
if len(sys.argv) >= 8:
    DEVICE = sys.argv[7].lower()
# Моделям розпізнавання потрібен код без регіону: «zh», а не «zh-cn».
STT_LANG = SRC_LANG.split("-")[0]

def model_file(size):
    return os.path.join(WHISPER_CPP_DIR, f"ggml-{size}.bin")

_gpu_lock = threading.Lock()

_http = requests.Session() if requests else None
if _http:
    _http.headers.update({"Connection": "keep-alive"})

# ── WAV утиліти (для whisper-server) ──────────────────────────────────────────
def wav_bytes(audio_f32, sample_rate=16000):
    MIN_SAMPLES = sample_rate * 2
    if len(audio_f32) < MIN_SAMPLES:
        audio_f32 = np.concatenate([
            audio_f32, np.zeros(MIN_SAMPLES - len(audio_f32), dtype=np.float32)
        ])
    audio_i16 = np.clip(audio_f32 * 32767, -32768, 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(audio_i16.tobytes())
    buf.seek(0)
    return buf

# ── whisper-server: старт / зупинка ───────────────────────────────────────────
def _free_port(preferred):
    """preferred, якщо вільний, інакше будь-який вільний TCP-порт."""
    for port in (preferred, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((WHISPER_SERVER_HOST, port))
                return sock.getsockname()[1]
            except OSError:
                pass
    return preferred

def start_whisper_server():
    global _whisper_server_proc, WHISPER_SERVER_URL
    # На 8081 може стояти чужий веб-сервер. Він відповідав на перевірку нижче,
    # бот вважав його своїм whisper-server і слав йому записи голосу.
    port = _free_port(WHISPER_SERVER_PORT)
    WHISPER_SERVER_URL = f"http://{WHISPER_SERVER_HOST}:{port}"
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = WHISPER_LIB_ENV + ":" + env.get("LD_LIBRARY_PATH", "")
    _whisper_server_proc = subprocess.Popen(
        [
            WHISPER_SERVER_BIN,
            "-m", model_file(MODEL_SIZE),
            "--host", WHISPER_SERVER_HOST,
            "--port", str(port),
            "-l", STT_LANG,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env,
        preexec_fn=_die_with_parent,
    )
    for _ in range(60):
        if _whisper_server_proc.poll() is not None:
            break  # процес впав — далі чекати нема сенсу
        try:
            requests.get(WHISPER_SERVER_URL, timeout=1)
            return True
        except Exception:
            time.sleep(0.5)
    # не піднявся — не лишаємо його висіти з моделлю у VRAM
    stop_whisper_server()
    return False

def stop_whisper_server():
    global _whisper_server_proc
    if _whisper_server_proc is None:
        return
    proc, _whisper_server_proc = _whisper_server_proc, None
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except Exception:
        proc.kill()

atexit.register(stop_whisper_server)

# ── Бекенди транскрибації ─────────────────────────────────────────────────────
USE_GPU_BACKEND       = False
USE_MOONSHINE_BACKEND = False
USE_PARAKEET_BACKEND  = False
cpu_model             = None
moonshine_transcriber = None

def load_cpu_model(size):
    from faster_whisper import WhisperModel
    return WhisperModel(size, device="cpu", compute_type="int8", cpu_threads=6)

def load_moonshine_model(language):
    """Наразі для української офіційно доступний лише розмір BASE."""
    model_path, model_arch = get_model_for_language(
        wanted_language=language, wanted_model_arch=ModelArch.BASE
    )
    return MoonshineTranscriber(model_path=model_path, model_arch=model_arch)

def _revive(name, alive, start):
    """Підняти бекенд, якщо його процес помер. Не вийшло — зупинити бота.

    Без цього бот лишався «живим, але глухим»: кожна фраза давала Broken pipe
    і порожній текст, а osc-chatbox показував, що все гаразд.
    """
    if alive():
        return True
    print(f"{RED}[{name}]{RESET} Процес розпізнавання завершився — перезапускаю...")
    if start():
        print(f"{GREEN}[{name}]{RESET} Знову працює.")
        return True
    print(f"{RED}[{name}]{RESET} Не вдалося перезапустити — зупиняюсь.")
    fail(f"{name}: розпізнавання не запускається")
    return False

def transcribe_gpu(audio_f32, language):
    """whisper-server через HTTP — модель лишається в VRAM, без перезавантаження."""
    with _gpu_lock:
        if not _revive("GPU", lambda: _whisper_server_proc and _whisper_server_proc.poll() is None,
                       start_whisper_server):
            return ""
        try:
            wav = wav_bytes(audio_f32)
            files = {"file": ("audio.wav", wav, "audio/wav")}
            data  = {"language": language, "response_format": "json"}
            resp  = _http.post(f"{WHISPER_SERVER_URL}/inference", files=files, data=data, timeout=30)
            if resp.status_code == 200:
                # Сервер ставить \n після кожних ~60 символів, часто посеред
                # слова («моз\nку»). Нове слово починається з пробілу, тож
                # перенос просто прибираємо.
                return resp.json().get("text", "").replace("\n", "").strip()
            print(f"{RED}[GPU]{RESET} HTTP {resp.status_code}: {resp.text}")
            return ""
        except Exception as e:
            print(f"{RED}[GPU]{RESET} {e}")
            return ""

def transcribe_cpu(audio_f32, language):
    segments, _ = cpu_model.transcribe(audio_f32, beam_size=1, language=language)
    return "".join([s.text for s in segments]).strip()

def transcribe_parakeet(audio_f32, language):
    """Parakeet TDT 0.6B v3 через довгоживучий parakeet-serve — модель лишається
    у VRAM між викликами, без перезавантаження на кожен шматок аудіо."""
    with _parakeet_lock:
        try:
            path = f"/tmp/vrc_parakeet_{os.getpid()}.wav"
            with open(path, "wb") as f:
                f.write(wav_bytes(audio_f32).read())

            # Друга спроба — якщо процес помер саме на цій фразі.
            for _ in range(2):
                text = None
                if not _revive("Parakeet",
                               lambda: _parakeet_proc and _parakeet_proc.poll() is None,
                               lambda: start_parakeet_serve(MODEL_SIZE)):
                    break
                text = _ask_parakeet(path)
                if text is not None:
                    break

            # Останню фразу лишаємо на диску — для діагностики «нічого не
            # розпізнає»: її можна прослухати або прогнати через parakeet вручну.
            try:
                os.replace(path, "/tmp/vrc_parakeet_last.wav")
            except OSError:
                pass
            return text or ""
        except Exception as e:
            print(f"{RED}[Parakeet]{RESET} {e}")
            return ""

# Впевненість розпізнавання в останніх словах. Рядок перекладається пізніше, ніж
# розпізнається, тому шукаємо за самим словом, а не за номером фрази.
_word_confidence = collections.OrderedDict()

def _remember_confidence(line):
    for item in line.split()[1:]:
        word, _, value = item.rpartition("=")
        try:
            _word_confidence[word] = float(value)
        except ValueError:
            continue
        _word_confidence.move_to_end(word)
    while len(_word_confidence) > 300:
        _word_confidence.popitem(last=False)

def phrase_confidence(text):
    """Найменша впевненість серед слів рядка; 1.0, якщо бекенд її не дає."""
    words = [w for w in text.split() if len(re.sub(r"\W", "", w)) > 2] or text.split()
    return min((_word_confidence.get(w, 1.0) for w in words), default=1.0)

def _ask_parakeet(path):
    """Розпізнаний текст або None, якщо процес помер, не відповівши."""
    proc = _parakeet_proc
    try:
        proc.stdin.write(path + "\n")
        proc.stdin.flush()
    except OSError:
        proc.wait()
        return None
    # Якщо процес завис (напр. збій GPU), readline() чекав би вічно, і бот
    # глух до перезапуску. Убитий процес підніме _revive().
    watchdog = threading.Timer(PARAKEET_REPLY_TIMEOUT, proc.kill)
    watchdog.daemon = True
    watchdog.start()
    lines = []
    try:
        while True:
            line = proc.stdout.readline()
            if not line:
                proc.wait()
                return None
            line = line.rstrip("\n")
            if line == "###END###":
                return " ".join(lines).strip()
            if line.startswith("###CONF###"):
                _remember_confidence(line)
            elif line:
                lines.append(line)
    finally:
        watchdog.cancel()

def transcribe_moonshine_fn(audio_f32, language):
    try:
        audio_list = audio_f32.tolist() if isinstance(audio_f32, np.ndarray) else list(audio_f32)
        result = moonshine_transcriber.transcribe_without_streaming(audio_list, sample_rate=16000)
        return " ".join(line.text for line in result.lines).strip()
    except Exception as e:
        print(f"{RED}[Moonshine]{RESET} {e}")
        return ""

def transcribe(audio_f32, language):
    if USE_PARAKEET_BACKEND:
        return transcribe_parakeet(audio_f32, language)
    if USE_MOONSHINE_BACKEND:
        return transcribe_moonshine_fn(audio_f32, language)
    if USE_GPU_BACKEND:
        return transcribe_gpu(audio_f32, language)
    return transcribe_cpu(audio_f32, language)

# ── Прибирання «хвостів» від попереднього запуску ─────────────────────────────
def _running_commands():
    """(PID, аргументи) усіх процесів, крім нашого."""
    me = os.getpid()
    for entry in os.listdir("/proc"):
        if not entry.isdigit() or int(entry) == me:
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as fh:
                args = fh.read().decode(errors="replace").split("\0")[:-1]
        except OSError:
            continue  # процес уже завершився
        if args:
            yield int(entry), args

def _is_bot_command(args):
    """Чи це `python [опції] …/translate_bot.py …`, а не будь-що з цією назвою
    в аргументах (редактор, less, grep, timeout, термінал)."""
    if not os.path.basename(args[0]).startswith("python"):
        return False
    script = next((a for a in args[1:] if not a.startswith("-")), "")
    return os.path.basename(script) == os.path.basename(__file__)

def kill_stale_processes():
    """Знімає процеси, що лишились від попереднього запуску.

    Викликати ОБОВ'ЯЗКОВО до старту власних бекендів: раніше це прибирання
    стояло в блоці __main__, тобто виконувалось вже ПІСЛЯ ініціалізації, і бот
    убивав свій же щойно запущений whisper-server — GPU-режим рапортував
    «готовий» (перевірка порту встигала пройти), а далі кожен запит падав з
    ConnectionError.

    Порівнюємо саму програму, а не шукаємо підрядок у командному рядку, як
    pkill -f / pgrep -f: ті закривали й чужі процеси — редактор з відкритим
    translate_bot.py або чужий запис через pw-record.
    """
    # Попередня копія САМОГО бота тримає OSC-порт 9001, і новий запуск через це
    # лишається без зв'язку з VRChat: стан мікрофона ніколи не приходить,
    # is_vrc_muted назавжди True, і бот мовчки викидає все аудіо.
    killed_copy = False
    for pid, args in list(_running_commands()):
        is_copy = _is_bot_command(args)
        if not is_copy and args[0] not in (WHISPER_SERVER_BIN, PARAKEET_SERVE_BIN,
                                               CONTEXT_SERVER_BIN):
            continue
        if is_copy:
            print(f"{YELLOW}[Система]{RESET} Знімаю попередню копію бота (PID {pid}) — "
                  f"вона тримає порт {LISTEN_PORT}.")
        try:
            os.kill(pid, signal.SIGTERM)
            killed_copy = killed_copy or is_copy
        except OSError:
            pass

    # Чекаємо, поки звільниться OSC-порт, інакше бот стане на запасний і буде
    # «живий, але глухий». Лише якщо справді знімали копію бота: інакше порт
    # законно тримає інша програма, і чекати марно.
    for _ in range(24 if killed_copy else 0):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            try:
                sock.bind((VRC_IP, LISTEN_PORT))
                break
            except OSError:
                time.sleep(0.25)

kill_stale_processes()

# ── Ініціалізація ─────────────────────────────────────────────────────────────
print(f"\n{CYAN}[Параметри запуску]{RESET} "
      f"Мова: {YELLOW}{SRC_LANG.upper()} ➔ {DEST_LANG.upper()}{RESET} | "
      f"Поріг шуму: {YELLOW}{SILENCE_THRESHOLD}{RESET}")
print(f"{CYAN}[Параметри запуску]{RESET} "
      f"Модель: {YELLOW}{MODEL_SIZE.upper()}{RESET} | "
      f"Режим: {GREEN}{BOT_MODE.upper()}{RESET} | "
      f"Пристрій: {YELLOW}{DEVICE.upper()}{RESET}\n")

if DEVICE == "parakeet":
    if not os.path.exists(PARAKEET_SERVE_BIN):
        print(f"{RED}[Parakeet]{RESET} parakeet-serve не знайдено: {PARAKEET_SERVE_BIN}")
        print(f"{YELLOW}[Parakeet]{RESET} Fallback на CPU...")
        DEVICE = "cpu"
    elif not os.path.exists(parakeet_model_file(MODEL_SIZE)):
        print(f"{RED}[Parakeet]{RESET} Модель не знайдена: {parakeet_model_file(MODEL_SIZE)}")
        print(f"{YELLOW}[Parakeet]{RESET} Fallback на CPU...")
        DEVICE = "cpu"
    else:
        print(f"{CYAN}[Parakeet]{RESET} Запуск parakeet-serve і завантаження моделі у VRAM...")
        if start_parakeet_serve(MODEL_SIZE):
            USE_PARAKEET_BACKEND = True
            print(f"{GREEN}[Parakeet]{RESET} Готовий (TDT 0.6B v3, GPU/Vulkan, мультимовний)! Модель у VRAM.")
            print(f"{GREEN}[Система]{RESET} Активний бекенд: "
                  f"{GREEN}Parakeet TDT 0.6B v3 (GPU/Vulkan){RESET}\n")
        else:
            print(f"{RED}[Parakeet]{RESET} parakeet-serve не відповів вчасно.")
            print(f"{YELLOW}[Parakeet]{RESET} Fallback на CPU...")

if DEVICE == "moonshine":
    if MoonshineTranscriber is None:
        print(f"{RED}[Moonshine]{RESET} Пакет 'moonshine-voice' не встановлено (pip install moonshine-voice).")
        print(f"{YELLOW}[Moonshine]{RESET} Fallback на CPU (faster-whisper)...")
        DEVICE = "cpu"
    else:
        print(f"{CYAN}[Moonshine]{RESET} Завантаження моделі '{SRC_LANG}' (base)...")
        try:
            moonshine_transcriber = load_moonshine_model(SRC_LANG)
            USE_MOONSHINE_BACKEND = True
            print(f"{GREEN}[Moonshine]{RESET} Модель готова!")
            print(f"{GREEN}[Система]{RESET} Активний бекенд: "
                  f"{GREEN}Moonshine ({SRC_LANG}-base, CPU/ONNX){RESET}\n")
        except Exception as e:
            print(f"{RED}[Moonshine]{RESET} Помилка завантаження: {e}")
            print(f"{YELLOW}[Moonshine]{RESET} Fallback на CPU (faster-whisper)...")
            DEVICE = "cpu"

if DEVICE == "gpu":
    if requests is None:
        print(f"{RED}[GPU]{RESET} Бракує пакету 'requests' (pip install requests).")
        print(f"{YELLOW}[GPU]{RESET} Fallback на CPU...")
        DEVICE = "cpu"
    elif not os.path.exists(WHISPER_SERVER_BIN):
        print(f"{RED}[GPU]{RESET} whisper-server не знайдено: {WHISPER_SERVER_BIN}")
        print(f"{YELLOW}[GPU]{RESET} Fallback на CPU...")
        DEVICE = "cpu"
    elif not os.path.exists(model_file(MODEL_SIZE)):
        print(f"{RED}[GPU]{RESET} Модель не знайдена: {model_file(MODEL_SIZE)}")
        print(f"{YELLOW}[GPU]{RESET} Fallback на CPU...")
        DEVICE = "cpu"
    else:
        print(f"{CYAN}[GPU]{RESET} Запуск whisper-server (Vulkan) і завантаження моделі у VRAM...")
        if start_whisper_server():
            USE_GPU_BACKEND = True
            print(f"{GREEN}[GPU]{RESET} whisper-server готовий! Модель у VRAM, перезавантаження більше не потрібне.")
            print(f"{GREEN}[Система]{RESET} Активний бекенд: "
                  f"{GREEN}GPU (whisper-server / Vulkan){RESET}\n")
        else:
            print(f"{RED}[GPU]{RESET} whisper-server не відповів вчасно.")
            print(f"{YELLOW}[GPU]{RESET} Fallback на CPU...")

if not USE_GPU_BACKEND and not USE_MOONSHINE_BACKEND and not USE_PARAKEET_BACKEND:
    # Назви моделей parakeet/moonshine не існують для faster-whisper: якщо ми
    # сюди потрапили через fallback, MODEL_SIZE треба замінити на реальний
    # розмір whisper, інакше «fallback на CPU» гарантовано падає з помилкою.
    WHISPER_SIZES = {"tiny", "tiny.en", "base", "base.en", "small", "small.en",
                     "medium", "medium.en", "large-v1", "large-v2", "large-v3",
                     "large", "large-v3-turbo", "turbo", "distil-large-v3"}
    if MODEL_SIZE not in WHISPER_SIZES:
        print(f"{YELLOW}[CPU]{RESET} Модель '{MODEL_SIZE}' не існує для faster-whisper — "
              f"беремо '{CPU_FALLBACK_MODEL}'.")
        MODEL_SIZE = CPU_FALLBACK_MODEL
    print(f"{CYAN}[Whisper]{RESET} Завантаження CPU моделі '{MODEL_SIZE}'...")
    try:
        cpu_model = load_cpu_model(MODEL_SIZE)
        print(f"{GREEN}[Система]{RESET} Активний бекенд: "
              f"{YELLOW}CPU (faster-whisper){RESET}\n")
    except Exception as e:
        print(f"{RED}[Помилка]{RESET} {e}")
        status("error", f"не вдалося завантажити модель '{MODEL_SIZE}'")
        sys.exit(1)

# ── VRChat ────────────────────────────────────────────────────────────────────
client        = udp_client.SimpleUDPClient(VRC_IP, SEND_PORT)
translator    = Translator()
is_vrc_muted     = True
_osc_seen        = False   # чи прийшло хоч одне повідомлення від VRChat
msg_queue        = queue.Queue()
words_buffer     = []
chunk_counter    = 0
shown_words      = []  # слова поточної фрази, які вже забрано на показ

# ── Режим «канал» (для osc-chatbox) ──────────────────────────────────────────
# Коли бот запущений як дочірній процес osc-chatbox, у чатбокс має писати рівно
# один процес — інакше два джерела перебивають одне одного. Тому в цьому режимі
# ми не чіпаємо OSC взагалі, а віддаємо структуровані рядки в stdout; хто їх
# читає — той і вирішує, як показувати.
_last_sent = 0.0

def send_to_vrc(text):
    global _last_sent
    if PIPE_MODE:
        # Порожній рядок — команда прибрати чатбокс.
        emit({"t": "clear"} if not text else {"t": "raw", "text": text})
        return
    time.sleep(max(0.0, _last_sent + CHATBOX_MIN_INTERVAL - time.monotonic()))
    _last_sent = time.monotonic()
    try:
        client.send_message("/chatbox/input", [text, True, False])
    except Exception:
        pass

_translate_down = False   # чи впав останній переклад

def _join_parts(result):
    """Текст перекладу з пробілами між реченнями.

    googletrans інколи склеює їх: «Hello!How are you?». Самі речення в
    result.parts правильні. У японській, китайській і тайській пробілів немає.
    """
    parts = [p.text.strip() for p in (getattr(result, "parts", None) or []) if p.text]
    if len(parts) < 2:
        return result.text
    no_spaces = DEST_LANG.lower().split("-")[0] in ("ja", "zh", "th")
    return ("" if no_spaces else " ").join(parts)

def translate_text(text):
    """Повертає (текст, чи справді перекладено).

    Якщо Google недоступний, віддаємо оригінал, але кажемо про це: раніше він
    мовчки йшов у чатбокс під міткою перекладу.
    """
    global translator, _translate_down
    # Поки зв'язку немає, другої спроби не робимо, щоб не подвоювати затримку.
    attempts = 1 if _translate_down else 2
    for attempt in range(attempts):
        try:
            result = _join_parts(translator.translate(text, src=SRC_LANG, dest=DEST_LANG))
        except Exception as e:
            error = e
            translator = Translator()   # старе з'єднання могло «зависнути»
            continue
        if _translate_down:
            _translate_down = False
            print(f"{GREEN}[Переклад]{RESET} Google Translate знову доступний.")
            status("translate", "ok")
        return result, True
    if not _translate_down:
        _translate_down = True
        print(f"{RED}[Переклад]{RESET} Google Translate недоступний: {error}")
        print(f"{YELLOW}[Переклад]{RESET} Показую оригінал без перекладу. Перевір інтернет.")
        status("translate", "down")
    return text, False

# ── Редактор перекладу ────────────────────────────────────────────────────────
# Необов'язковий: вмикається сам, якщо виконати ./setup.sh context.
# VRC_CONTEXT=0 вимикає. Скільки шарів моделі тримати у відеопам'яті, каже
# VRC_CONTEXT_NGL або файл translate-llm/gpu-layers (osc-chatbox змінних не передає).
CONTEXT_GPU_LAYERS = "0"   # майже без відеопам'яті; 99 — уся модель, вчетверо швидше

# Журнал для перевірки: пишеться, лише якщо створити файл translate-llm/journal.jsonl
# (touch). У ньому ваші фрази текстом; видаліть файл, щоб вимкнути.
JOURNAL = os.path.join(CONTEXT_DIR, "journal.jsonl")

def journal(event, **data):
    if not os.path.exists(JOURNAL):
        return
    try:
        with open(JOURNAL, "a", encoding="utf-8") as f:
            f.write(json.dumps({"time": round(time.time(), 2), "event": event, **data},
                               ensure_ascii=False) + "\n")
    except OSError:
        pass

def context_gpu_layers():
    value = os.environ.get("VRC_CONTEXT_NGL")
    if value is None:
        try:
            with open(os.path.join(CONTEXT_DIR, "gpu-layers")) as f:
                value = f.read()
        except OSError:
            value = CONTEXT_GPU_LAYERS
    value = value.strip()
    if value.isdigit():
        return value
    print(f"{YELLOW}[Контекст]{RESET} Кількість шарів «{value}» — не число, "
          f"беру {CONTEXT_GPU_LAYERS}.")
    return CONTEXT_GPU_LAYERS

_editor = None

def start_context_editor():
    global _editor
    files = context_editor.find_files(CONTEXT_DIR)
    if os.environ.get("VRC_CONTEXT") == "0" or not files:
        return
    if not context_editor.supports(SRC_LANG, DEST_LANG):
        print(f"{YELLOW}[Контекст]{RESET} Виправлення перекладу працює лише "
              f"з української чи російської на англійську.")
        return
    _editor = context_editor.ContextEditor(
        *files, gpu_layers=context_gpu_layers(),
        preexec=_die_with_parent,
        log=lambda text: print(f"{CYAN}[Контекст]{RESET} Редактор перекладу {text}"))
    _editor.start()

UNSURE_MARK = "❓ "

def translate_line(text, google=None):
    """(переклад, оригінал для показу, чи перекладено).

    Показаний оригінал — те, як бота зрозуміли, вже виправлене. Якщо редактор
    не певен, лишається переклад Google і почутий текст із позначкою ❓: краще
    повторити фразу, ніж думати, що сказав одне, а в чаті інше.

    google — уже запущений переклад Google (Future), щоб не чекати його тут.
    """
    started = time.monotonic()
    literal, ok = google.result() if google else translate_text(text)
    google_done = time.monotonic()
    confidence = phrase_confidence(text)
    result = _editor.edit(text, literal if ok else None, confidence) if _editor else None
    if result:
        (shown, translated), ok = result, True
    else:
        shown = UNSURE_MARK + text if _editor and ok else text
        translated = literal
    journal("line", heard=text, google=literal, translated=translated, shown=shown, ok=ok,
            confidence=confidence,
            google_s=round(google_done - started, 2),
            editor_s=round(time.monotonic() - google_done, 2))
    if result and shown != text:
        print(f"{CYAN}[Контекст]{RESET} почуто:     {text}\n"
              f"{CYAN}[Контекст]{RESET} виправлено: {shown}")
    return translated, shown, ok

def format_line(translated, original, ok, counter=""):
    """Рядок для чатбоксу; без перекладу — оригінал з ⚠ замість мітки мов."""
    if counter:
        counter += " "
    if not ok:
        return f"{counter}⚠ [{SRC_LANG.upper()}] {original}"
    line = f"{counter}🌐 [{SRC_LANG.upper()}➔{DEST_LANG.upper()}] {translated}"
    with_original = f"{line}\n↳ ({original})"
    # Не влазить — краще переклад без оригіналу, ніж обрізаний посередині.
    return with_original if len(with_original) <= CHATBOX_LIMIT else line

def send_segment(translated, original, index=None, total=None, final=False, ok=True):
    """Структурований варіант: адресат сам вирішує, як це відформатувати."""
    if PIPE_MODE:
        emit({
            "t": "line",
            "tr": translated,
            "src": original,
            "i": index,
            "n": total,
            "final": final,
            "ok": ok,       # False — переклад не вдався, "tr" дорівнює "src"
        })
        return False   # текст у чатбокс не пішов — це зробить osc-chatbox
    return True

# ── Поділ на рядки ────────────────────────────────────────────────────────────
# Кожен рядок перекладається окремо, тож розріз посеред речення псує переклад:
# «Laka Singh then took over / initiative in singing» замість «…took the lead
# in singing». Тому ріжемо після розділових знаків, а не рівно по 6 слів.
CHATBOX_LIMIT   = 144
LINE_MIN_WORDS  = 4    # для розрізу після коми; після крапки можна й коротше
LINE_MAX_WORDS  = 10
LINE_MAX_CHARS  = 64   # щоб разом із перекладом влізло в CHATBOX_LIMIT
LINE_MIN_TAIL   = 3    # не лишати наприкінці фрази обривок з 1–2 слів

def next_line_length(words, is_final):
    """Скільки перших слів віддати наступним рядком; 0 — зачекати ще слів."""
    limit, chars = 0, 0
    for word in words[:LINE_MAX_WORDS]:
        chars += len(word) + 1
        if limit and chars > LINE_MAX_CHARS:
            break
        limit += 1
    if is_final and limit == len(words):
        return limit

    def allowed(n):
        return not is_final or len(words) - n >= LINE_MIN_TAIL
    for marks, shortest in ((".!?…", 2), (",;:—–", LINE_MIN_WORDS)):
        for n in range(limit, shortest - 1, -1):
            if words[n - 1].rstrip("\"'»”)")[-1:] in tuple(marks) and allowed(n):
                return n
    # Розділових знаків немає: ріжемо, лише коли рядок уже повний.
    if not is_final and limit == len(words) < LINE_MAX_WORDS:
        return 0
    if is_final and not allowed(limit):
        return max(1, len(words) - LINE_MIN_TAIL)
    return limit

def split_into_lines(text):
    words, lines = text.split(), []
    while words:
        n = next_line_length(words, is_final=True)
        lines.append(" ".join(words[:n]))
        words = words[n:]
    return lines

def adaptive_delay(base_delay, backlog, min_delay):
    if backlog <= 0:
        return base_delay
    factor = BACKLOG_DECAY ** backlog
    return max(min_delay, base_delay * factor)

# ── Режим рації ───────────────────────────────────────────────────────────────
def queue_worker_ptt():
    while True:
        try:
            full_user_text = msg_queue.get()
            uk_chunks    = split_into_lines(full_user_text)
            total_chunks = len(uk_chunks)
            for i, uk_text in enumerate(uk_chunks):
                en_text, uk_text, ok = translate_line(uk_text)
                counter = f"[{i+1}/{total_chunks}]" if total_chunks > 1 else ""
                display_text = format_line(en_text, uk_text, ok, counter)
                if send_segment(en_text, uk_text, i + 1, total_chunks, final=True, ok=ok):
                    print(f"{GREEN}[VRChat Рація] ➔{RESET}\n{display_text}")
                    send_to_vrc(display_text)

                base = DELAY_DISPLAY if total_chunks == 1 else 4.0
                # Нова фраза не чекає, поки стара довисить увесь свій час:
                # досить MAX_FINAL_DELAY, щоб її встигли прочитати.
                started = time.monotonic()
                while time.monotonic() - started < base:
                    if (not msg_queue.empty()
                            and time.monotonic() - started >= MAX_FINAL_DELAY):
                        break
                    time.sleep(0.05)
            if msg_queue.empty():
                send_to_vrc("")
            msg_queue.task_done()
        except Exception as e:
            print(f"Помилка черги: {e}")
            time.sleep(1)

# ── Реальний час ──────────────────────────────────────────────────────────────
def count_shown(shown, words):
    """Скільки перших слів нового транскрипту вже показано.

    Просто len(shown) не годиться: модель переписує фразу з початку, і зайве
    слово спереду («Поки на день…» замість «на день…») зсуває все, тож останнє
    показане слово виходило в чатбокс удруге. Тому шукаємо, де в новому тексті
    закінчується вже показане.
    """
    def key(word):
        return re.sub(r"[^\w]", "", word).lower() or word
    blocks = difflib.SequenceMatcher(
        None, [key(w) for w in shown], [key(w) for w in words], autojunk=False
    ).get_matching_blocks()[:-1]   # останній блок — завжди порожній
    if not blocks:
        return min(len(shown), len(words))
    last = blocks[-1]
    # Показані слова після останнього збігу модель переписала — рахуємо їх штуками.
    rewritten = len(shown) - (last.a + last.size)
    return min(last.b + last.size + rewritten, len(words))

def process_words_dynamic(new_text, is_final=False):
    """Забрати з транскрипту нові слова і поставити готові рядки в чергу показу."""
    global words_buffer, chunk_counter, shown_words
    all_words = new_text.split()
    # Останнє слово проміжного проходу навмисно НЕ забираємо: межа вікна
    # (кожні 3 с) майже завжди ріже слово посеред звучання, і модель повертає
    # огризок («скарб» -> «с»). Показане слово вже не відкликається, тож
    # огризок лишався б у чатбоксі назавжди. Притримуємо його до наступного
    # проходу, де воно вже дозвучало; фінальний прохід забирає все.
    usable = all_words if is_final else all_words[:-1]
    # Бекенд щоразу повертає транскрипт ВСІЄЇ фрази з початку, тому беремо
    # лише слова понад ті, що вже забрали.
    new_words = usable[count_shown(shown_words, usable):]
    if new_words:
        shown_words = usable
        words_buffer.extend(new_words)
    while words_buffer:
        take = next_line_length(words_buffer, is_final)
        if not take:
            break
        text = " ".join(words_buffer[:take])
        words_buffer = words_buffer[take:]
        chunk_counter += 1
        last = is_final and not words_buffer
        # Google відповідає близько секунди: просимо одразу, поки показ зайнятий
        # попереднім рядком.
        google = Future()
        _google_queue.put((text, google))
        _display_queue.put((text, chunk_counter, last, google))
    # Скидаємо завжди, навіть якщо фінальний транскрипт порожній: інакше слова
    # цієї фрази потрапляли в наступну.
    if is_final:
        if chunk_counter:
            _display_queue.put(None)   # кінець фрази — прибрати чатбокс
        chunk_counter = 0
        shown_words   = []
        words_buffer  = []

# Переклад і паузи між рядками — в окремому потоці. Раніше вони стояли в потоці
# транскрибації, і поки рядок висів у чатбоксі, нове аудіо не розпізнавалось.
_display_queue = queue.Queue()
_google_queue  = queue.Queue()

def google_worker():
    """Один потік: рядки йдуть до Google по черзі, а не пачкою.

    Не ThreadPoolExecutor: той на виході чекав би на незакінчені запити.
    """
    while True:
        text, future = _google_queue.get()
        try:
            future.set_result(translate_text(text))
        except Exception as e:
            future.set_exception(e)

def display_worker():
    while True:
        item = _display_queue.get()
        try:
            if item is None:
                # Рядок ще трохи висить, але нова фраза чекати його не мусить.
                deadline = time.monotonic() + MAX_FINAL_DELAY
                if PIPE_MODE:
                    deadline += MAX_CHUNK_DELAY
                while _display_queue.empty() and time.monotonic() < deadline:
                    time.sleep(0.05)
                if _display_queue.empty():
                    send_to_vrc("")
                continue
            uk_segment, index, last, google = item
            en_segment, uk_segment, ok = translate_line(uk_segment, google)
            only_chunk = last and index == 1
            display_text = format_line(en_segment, uk_segment, ok,
                                       "" if only_chunk else f"[{index}]")
            if send_segment(en_segment, uk_segment, index, None, final=last, ok=ok):
                print(f"{GREEN}[VRChat Реальний Час]{RESET}\n{display_text}")
                send_to_vrc(display_text)
            # У режимі каналу темп показу тримає osc-chatbox. Пауза ще й тут лише
            # затримувала б переклад наступних рядків.
            if not PIPE_MODE:
                time.sleep(adaptive_delay(MAX_CHUNK_DELAY, _display_queue.qsize(),
                                          MIN_CHUNK_DELAY))
        except Exception as e:
            print(f"Помилка показу: {e}")

# ── Черга транскрибації ────────────────────────────────────────────────────────
_transcribe_queue = queue.Queue()

def transcribe_worker():
    while True:
        try:
            audio_bytes, is_final = _transcribe_queue.get()
            # У черзі вже є новіший запис цієї ж фрази, і він містить цей.
            if not is_final and not _transcribe_queue.empty():
                continue
            arr  = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            _t0 = time.time()
            try:
                text = transcribe(arr, STT_LANG)
            except Exception as e:
                # Далі йдемо з порожнім текстом: фінальний прохід мусить
                # скинути стан, інакше слова фрази потраплять у наступну.
                print(f"{RED}[Розпізнавання]{RESET} {e}")
                text = ""
            _elapsed = time.time() - _t0
            audio_sec = len(arr) / 16000.0
            print(f"{CYAN}[Час обробки]{RESET} {_elapsed:.2f}с  "
                  f"(аудіо: {audio_sec:.1f}с, RTF: {_elapsed/audio_sec:.2f}x)")
            journal("speech", text=text, final=is_final, seconds=round(audio_sec, 1),
                    recognition_s=round(_elapsed, 2))
            # У режимі каналу самі переклади в лог не друкуються (їх показує
            # osc-chatbox), тож без цього рядка не видно, чи бекенд узагалі
            # повернув текст, чи порожнечу.
            if is_final:
                if text.strip():
                    print(f"{GREEN}[Почуто]{RESET} {text}")
                else:
                    saved = ("; фраза збережена в /tmp/vrc_parakeet_last.wav"
                             if USE_PARAKEET_BACKEND else "")
                    print(f"{YELLOW}[Почуто]{RESET} (порожньо — бекенд не повернув тексту{saved})")
            if BOT_MODE == "realtime":
                process_words_dynamic(text, is_final=is_final)
            else:
                if is_final and len(text) > 1:
                    print(f"{CYAN}[Почуто рацією]{RESET} {text}")
                    msg_queue.put(text)
        except Exception as e:
            print(f"Помилка транскрибації: {e}")
            time.sleep(0.1)

# ── Запис звуку ───────────────────────────────────────────────────────────────
def _pw_record_command():
    # З PipeWire 1.6.11 pw-record у stdout пише не сирий PCM, а AU-файл (.snd):
    # 24 байти заголовка і BIG-endian семпли, тож там потрібен --raw, інакше в
    # модель іде шум. Старіші версії (напр. 1.0.5 в Ubuntu 24.04) пишуть сирий
    # PCM самі, а на незнайомий --raw одразу завершуються.
    help_text = subprocess.run(["pw-record", "--help"], capture_output=True,
                               text=True, errors="replace")
    raw = ["--raw"] if "--raw" in help_text.stdout + help_text.stderr else []
    return [
        "pw-record", *raw,
        "--format=s16", "--rate=16000", "--channels=1",
        # Звідки брати звук. За замовчуванням — вихід EasyEffects (там шумодав
        # і нормалізація); якщо такого вузла немає, PipeWire сам падає на
        # мікрофон за замовчуванням. Інше джерело — через VRC_MIC_TARGET
        # (назва вузла з `pw-cli ls Node`), порожнє значення = мікрофон системи.
        *(["--target", MIC_TARGET] if MIC_TARGET else []),
        "-",
    ]

class MicRecorder:
    """pw-record, який перезапускається після збою, а якщо не може — каже про це.

    Раніше бот не помічав смерті pw-record: писав «готовий» і назавжди глух.
    """
    MAX_FAILURES = 3      # поспіль, перш ніж здатися
    HEALTHY_AFTER = 5.0   # с роботи, після яких лічильник збоїв скидається

    def __init__(self):
        self._failures = 0
        self._proc = None

    def _start(self):
        # stderr — у файл, а не в PIPE: його ніхто не читає під час роботи.
        self._stderr = tempfile.TemporaryFile()
        self._started = time.monotonic()
        self._proc = subprocess.Popen(_pw_record_command(), stdout=subprocess.PIPE,
                                      stderr=self._stderr, preexec_fn=_die_with_parent)

    def read(self, size):
        """Наступний шматок PCM; b"", якщо запис перервався і буде перезапущений."""
        try:
            if self._proc is None:
                self._start()
            data = self._proc.stdout.read(size)
            if data:
                return data
            code = self._proc.wait()
            self._stderr.seek(0)
            lines = self._stderr.read().decode(errors="replace").strip().splitlines()
            reason = lines[0] if lines else f"код {code}"
            if time.monotonic() - self._started >= self.HEALTHY_AFTER:
                self._failures = 0
        except OSError as e:
            reason = str(e)
        self._proc = None
        self._failures += 1
        print(f"{RED}[Мікрофон]{RESET} pw-record зупинився: {reason}")
        if self._failures >= self.MAX_FAILURES:
            print(f"{RED}[Мікрофон]{RESET} Запис звуку не працює — зупиняюсь. "
                  f"Перевір PipeWire: {CYAN}pw-record --version{RESET}")
            status("error", f"немає звуку, pw-record: {reason}")
            sys.exit(1)
        time.sleep(1)
        return b""

# ── Основний цикл ─────────────────────────────────────────────────────────────
def voice_recognition_loop():
    threading.Thread(target=transcribe_worker, daemon=True).start()
    threading.Thread(target=google_worker, daemon=True).start()
    threading.Thread(target=display_worker, daemon=True).start()
    start_context_editor()

    recorder = MicRecorder()

    CHUNK_SIZE           = 1024 * 2
    MAX_SILENCE_BYTES    = int(16000 * 2 * 0.5)
    # Довший поріг = менше галюцинацій на коротких шматках і менше "дрейфу"
    # вже показаних слів між оновленнями (модель щоразу перерахунковує весь
    # накопичений буфер заново, тому короткі, часті апдейти шкодять якості).
    if USE_MOONSHINE_BACKEND:
        STREAM_TRIGGER_BYTES = int(16000 * 2 * 4.0)
    else:
        STREAM_TRIGGER_BYTES = int(16000 * 2 * 3.0)

    speech_buffer    = bytearray()
    # Останні ~0.25 с тиші перед фразою. Слово часто починається тихіше за
    # поріг («п», «с», «ф»), і без цього запасу модель чула його обрізаним.
    PRE_ROLL_BYTES   = CHUNK_SIZE * 4
    pre_roll         = bytearray()
    pre_roll_used    = 0
    silence_counter  = 0
    is_speaking      = False
    last_stream_size = 0

    # Мінімальна довжина фрази перед відправкою на розпізнавання. Занадто
    # короткі шматки (шум/дихання/випадковий писк понад поріг гучності)
    # плутають Parakeet — мультимовна модель автовизначає мову на кожному
    # шматку окремо, і на короткому/нечіткому фрагменті іноді "вгадує"
    # не ту мову (звідси випадкові англійські фрази при розмові українською).
    MIN_SPEECH_BYTES = int(16000 * 2 * 1.0)  # 1.0 секунда

    # Фраза без паузи (музика, шум вентилятора, довга розповідь) росла б без
    # межі, а кожні 3 с наново розпізнається вся. Після LONG вистачає короткої
    # паузи між словами, на MAX закінчуємо фразу в будь-якому разі.
    LONG_SPEECH_BYTES  = int(16000 * 2 * 15.0)
    MAX_SPEECH_BYTES   = int(16000 * 2 * 25.0)
    SHORT_PAUSE_BYTES  = int(16000 * 2 * 0.15)

    if USE_PARAKEET_BACKEND:
        backend_label = f"{GREEN}Parakeet TDT 0.6B v3 (GPU/Vulkan){RESET}"
    elif USE_MOONSHINE_BACKEND:
        backend_label = f"{GREEN}Moonshine ({SRC_LANG}-base, CPU/ONNX){RESET}"
    elif USE_GPU_BACKEND:
        backend_label = f"{GREEN}GPU (whisper-server / Vulkan){RESET}"
    else:
        backend_label = f"{YELLOW}CPU (faster-whisper){RESET}"

    print(f"{CYAN}=========================================================================={RESET}")
    print(f"🎙  {GREEN}ШІ-ПЕРЕКЛАДАЧ ГОТОВИЙ ДО РОБОТИ.{RESET}")
    print(f"⚙  Режим: {YELLOW}{BOT_MODE.upper()}{RESET}  |  Пристрій: {backend_label}")
    print(f"{CYAN}=========================================================================={RESET}")
    print(f"{YELLOW}[VRChat]{RESET} Стартовий стан мікрофона — {RED}ВИМКНЕНО{RESET}. "
          f"Перемкни його в грі (V), щоб бот почав слухати.\n")
    status("ready", re.sub(r"\033\[[0-9;]*m", "", backend_label))

    while True:
        try:
            data = recorder.read(CHUNK_SIZE)
            if not data:
                continue

            if is_vrc_muted and not is_speaking:
                speech_buffer.clear()
                pre_roll.clear()   # сказане з вимкненим мікрофоном не беремо
                last_stream_size = 0
                continue

            audio_chunk = np.frombuffer(data, dtype=np.int16, count=len(data)//2)
            max_volume = np.abs(audio_chunk.astype(np.int32)).max() if audio_chunk.size else 0

            loud = max_volume > SILENCE_THRESHOLD and not is_vrc_muted
            if not loud and not is_speaking:
                pre_roll.extend(data)
                del pre_roll[:-PRE_ROLL_BYTES]
                continue
            if not is_speaking:
                print(f"{YELLOW}[Голос]{RESET} Запис фрази...")
                is_speaking = True
                speech_buffer.extend(pre_roll)
                pre_roll_used = len(pre_roll)
                # Запас не рахуємо до 3 с проміжного проходу: інакше вікно
                # закінчується на 0.25 с раніше, посеред іншого слова.
                last_stream_size = pre_roll_used
                pre_roll.clear()
            speech_buffer.extend(data)
            silence_counter = 0 if loud else silence_counter + len(data)

            pause = (SHORT_PAUSE_BYTES if len(speech_buffer) >= LONG_SPEECH_BYTES
                     else MAX_SILENCE_BYTES)
            if (silence_counter >= pause or is_vrc_muted
                    or len(speech_buffer) >= MAX_SPEECH_BYTES):
                raw_bytes        = bytes(speech_buffer)
                speech_buffer.clear()
                is_speaking      = False
                silence_counter  = 0
                last_stream_size = 0
                if len(raw_bytes) - pre_roll_used < MIN_SPEECH_BYTES:
                    print(f"{YELLOW}[Голос]{RESET} Фраза занадто коротка "
                          f"({(len(raw_bytes) - pre_roll_used)/(16000*2):.2f}с) — ігноруємо (шум/писк).")
                else:
                    print(f"{YELLOW}[Голос]{RESET} Фраза записана, відправляємо на обробку...")
                    _transcribe_queue.put((raw_bytes, True))
            elif (loud and BOT_MODE == "realtime"
                    and len(speech_buffer) - last_stream_size >= STREAM_TRIGGER_BYTES):
                last_stream_size = len(speech_buffer)
                _transcribe_queue.put((bytes(speech_buffer), False))

        except KeyboardInterrupt:
            print(f"\n{YELLOW}[Система]{RESET} Зупинка.")
            stop_whisper_server()
            stop_parakeet_serve()
            sys.exit(0)
        except Exception as e:
            print(f"Помилка циклу: {e}")
            time.sleep(0.1)

# ── OSC ───────────────────────────────────────────────────────────────────────
def mute_handler(address, *args):
    global is_vrc_muted, _osc_seen
    _osc_seen = True
    try:
        is_vrc_muted = args[0]
        if is_vrc_muted:
            print(f"{RED}[VRChat] 🤐 Мікрофон ВИМКНЕНО.{RESET}")
        else:
            print(f"{GREEN}[VRChat] 🎙  Мікрофон УВІМКНЕНО.{RESET}")
        status("mic", "muted" if is_vrc_muted else "live")
    except Exception:
        pass

def _udp_port_owner(port):
    """Хто тримає UDP-порт — для зрозумілого повідомлення (через ss)."""
    try:
        out = subprocess.run(["ss", "-lunpH", f"sport = :{port}"],
                             capture_output=True, text=True, timeout=2).stdout
        m = re.search(r'\(\("([^"]+)",pid=(\d+)', out)
        if m:
            name, pid = m.group(1), m.group(2)
            try:
                cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode().strip()
            except OSError:
                cmd = name
            return f"{cmd} (PID {pid})"
    except Exception:
        pass
    return None

def start_osc_server():
    disp = dispatcher.Dispatcher()
    disp.map("/avatar/parameters/MuteSelf", mute_handler)
    errors = []
    for port in (LISTEN_PORT, LISTEN_PORT_FALLBACK):
        try:
            server = osc_server.ThreadingOSCUDPServer((VRC_IP, port), disp)
        except OSError as e:
            errors.append((port, e))
            continue
        if port != LISTEN_PORT:
            owner = _udp_port_owner(LISTEN_PORT) or "інша програма"
            print(f"{YELLOW}[OSC]{RESET} Порт {LISTEN_PORT} зайняв {CYAN}{owner}{RESET} — "
                  f"слухаю {CYAN}{port}{RESET}.")
            print(f"{YELLOW}[OSC]{RESET} Стан мікрофона прийде, лише якщо та програма "
                  f"пересилає пакети VRChat на {port} (vrscale daemon це робить).")
        server.serve_forever()
        return
    # Без OSC бот не дізнається стан мікрофона й лишиться назавжди
    # «замкненим» — працювати далі немає сенсу, тому падаємо гучно.
    print(f"\n{RED}=========================================================================={RESET}")
    for port, e in errors:
        owner = _udp_port_owner(port)
        print(f"{RED}[OSC]{RESET} Не вдалось зайняти порт {port}: {e}"
              + (f" — його тримає {CYAN}{owner}{RESET}" if owner else ""))
    print(f"{YELLOW}[OSC]{RESET} Перевір: {CYAN}ss -lunp | grep -E '{LISTEN_PORT}|{LISTEN_PORT_FALLBACK}'{RESET}")
    print(f"{RED}[OSC]{RESET} Без цього порту стан мікрофона з VRChat не приходить "
          f"і бот нічого не розпізнає — зупиняюсь.")
    print(f"{RED}=========================================================================={RESET}\n")
    fail(f"порти {LISTEN_PORT} і {LISTEN_PORT_FALLBACK} зайняті іншими програмами")

def warn_if_no_osc():
    """VRChat міг не надіслати MuteSelf — напр. OSC вимкнено в самій грі.

    Стан за замовчуванням — «мікрофон вимкнено», тож бот у цьому разі мовчить,
    і зовні це виглядає як «нічого не працює». Краще сказати про це прямо.
    """
    time.sleep(20)
    if not _osc_seen:
        print(f"\n{YELLOW}[OSC]{RESET} За 20 с не прийшло жодного "
              f"/avatar/parameters/MuteSelf — стан мікрофона досі невідомий, "
              f"тому бот вважає його {RED}ВИМКНЕНИМ{RESET} і мовчить.")
        print(f"{YELLOW}[OSC]{RESET} 1) Найпростіше: {CYAN}перемкни мікрофон у грі "
              f"(V){RESET} — VRChat шле цей параметр лише коли він ЗМІНЮЄТЬСЯ.")
        print(f"{YELLOW}[OSC]{RESET} 2) Якщо не допомогло — увімкни OSC: Radial Menu ➔ "
              f"Options ➔ OSC ➔ Enable, потім {CYAN}Reset Config{RESET}.\n")

# ── Коректне завершення ───────────────────────────────────────────────────────
def _shutdown(signum, frame):
    print(f"\n{YELLOW}[Система]{RESET} Сигнал {signum} — зупиняємось.")
    sys.exit(_exit_code)  # піднімає SystemExit -> відпрацьовують atexit-хендлери

# ── Точка входу ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    signal.signal(signal.SIGINT,  _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGHUP,  _shutdown)
    if BOT_MODE == "push_to_talk":
        threading.Thread(target=queue_worker_ptt, daemon=True).start()
        time.sleep(0.1)

    threading.Thread(target=start_osc_server, daemon=True).start()
    threading.Thread(target=warn_if_no_osc, daemon=True).start()
    time.sleep(0.1)

    voice_recognition_loop()
