# -*- coding: utf-8 -*-
"""Симуляція realtime-конвеєра бота поверх заміряних часів транскрибації.

Відтворює:
  * єдиний робочий потік transcribe_worker (черга FIFO);
  * правило скидання оновлень: проміжний шматок ставиться в чергу лише якщо
    в ній < 2 елементів; фінальний — завжди;
  * process_words_dynamic: бекенд повертає транскрипт усієї фрази з початку,
    але в чатбокс ідуть лише слова понад уже показані, шматками по 6 слів,
    і кожен шматок окремо перекладається;
  * sleep-и між шматками (adaptive_delay) + переклад — вони виконуються в
    тому ж робочому потоці, тобто відсувають обробку наступного аудіо.

Бот відтоді змінився: рядки діляться за розділовими знаками, а показ іде в
окремому потоці. Тут лишено старий конвеєр, з яким зроблено bench/results.
"""
WORDS_PER_BOX   = 6
MIN_CHUNK_DELAY = 0.45
MAX_CHUNK_DELAY = 1.60
MIN_FINAL_DELAY = 0.80
MAX_FINAL_DELAY = 2.50
BACKLOG_DECAY   = 0.75
SILENCE_TAIL    = 0.5
HOLD_LAST_WORD  = int(__import__('os').environ.get('HOLD_LAST_WORD', '1'))   # MAX_SILENCE_BYTES: пауза, після якої фраза вважається завершеною


def adaptive_delay(base, backlog, min_delay):
    if backlog <= 0:
        return base
    return max(min_delay, base * (BACKLOG_DECAY ** backlog))


def simulate(passes, dur, translate_latency=0.0):
    """passes: [{end_s, final, elapsed, text}] у хронологічному порядку."""
    accepted = []          # {enqueued, start, finish}
    worker_free = 0.0
    dropped = 0
    shown, buf = [], []    # стан process_words_dynamic
    log = []

    for p in passes:
        at = p["end_s"] + (SILENCE_TAIL if p["final"] else 0.0)
        # qsize() у момент постановки: скільки прийнятих ще не взяв воркер
        qsize = sum(1 for a in accepted if a["start"] > at)
        if not p["final"] and qsize >= 2:
            dropped += 1
            continue

        start = max(at, worker_free)

        # відтворюємо вивід у чатбокс, щоб порахувати і текст, і затримку.
        # HOLD_LAST_WORD=1 — нове правило: останнє слово проміжного проходу
        # притримуємо до наступного оновлення (межа вікна ріже слово навпіл).
        words = p["text"].split()
        if HOLD_LAST_WORD and not p["final"]:
            words = words[:-1]
        new = words[len(shown) + len(buf):]
        buf.extend(new)
        display = 0.0
        while len(buf) >= WORDS_PER_BOX or (p["final"] and buf):
            take = min(WORDS_PER_BOX, len(buf))
            shown.extend(buf[:take])
            buf = buf[take:]
            display += translate_latency + adaptive_delay(MAX_CHUNK_DELAY, 0, MIN_CHUNK_DELAY)
        if p["final"]:
            display += adaptive_delay(MAX_FINAL_DELAY, 0, MIN_FINAL_DELAY)

        finish = start + p["elapsed"] + display
        accepted.append({"enqueued": at, "start": start, "finish": finish,
                         "final": p["final"], "compute": p["elapsed"], "display": display})
        log.append((at, start, finish, p["final"]))
        worker_free = finish

    fin = accepted[-1]
    inter = [a for a in accepted if not a["final"]]
    return {
        "displayed": " ".join(shown),
        "final_text": passes[-1]["text"],
        "updates_planned": len(passes) - 1,
        "updates_dropped": dropped,
        "compute_total": sum(a["compute"] for a in accepted),
        "compute_final": fin["compute"],
        # з чого складається «хвіст»: очікування в черзі + транскрибація + вивід
        "tail_wait": fin["start"] - fin["enqueued"],
        "tail_display": fin["display"],
        "tail_silence": SILENCE_TAIL,
        "rtf_final": fin["compute"] / dur,
        # головна метрика відчутної затримки: скільки минає від кінця фрази
        # до моменту, коли останній шматок перекладу вже в чатбоксі
        "tail_latency": fin["finish"] - dur,
        # затримка проміжного оновлення: від межі 3-секундного вікна до появи слів
        "update_latency": (sum(a["finish"] - a["enqueued"] for a in inter) / len(inter)) if inter else None,
        "max_queue_wait": max(a["start"] - a["enqueued"] for a in accepted),
        "n_events": len(accepted),
    }
