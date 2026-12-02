# -*- coding: utf-8 -*-
"""Спільні утиліти бенчмарку: читання FLEURS, нормалізація, WER/CER."""
import csv, os, re, struct
import numpy as np

FLEURS = os.environ.get("FLEURS_DIR", os.path.join(os.path.dirname(os.path.abspath(__file__)), "fleurs"))
SR = 16000


def read_wav_f32(path):
    """FLEURS-и лежать як RIFF/WAVE з IEEE float32 — модуль wave їх не читає."""
    with open(path, "rb") as f:
        data = f.read()
    assert data[:4] == b"RIFF" and data[8:12] == b"WAVE", path
    pos, fmt, audio = 12, None, None
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        size = struct.unpack("<I", data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + size]
        if cid == b"fmt ":
            fmt = struct.unpack("<HHIIHH", body[:16])
        elif cid == b"data":
            audio = body
        pos += 8 + size + (size & 1)
    audio_fmt, ch, rate = fmt[0], fmt[1], fmt[2]
    assert ch == 1 and rate == SR, (ch, rate, path)
    if audio_fmt == 3:      # IEEE float
        a = np.frombuffer(audio, dtype=np.float32)
    elif audio_fmt == 1:    # PCM16
        a = np.frombuffer(audio, dtype=np.int16).astype(np.float32) / 32768.0
    else:
        raise ValueError(f"невідомий формат {audio_fmt}")
    return np.ascontiguousarray(a, dtype=np.float32)


_PUNCT = re.compile(r"[^\w\sЀ-ӿ']", re.UNICODE)
_APO = str.maketrans({"’": "'", "‘": "'", "`": "'", "ʼ": "'"})


def norm(text):
    """Нормалізація для WER: нижній регістр, без пунктуації, єдиний апостроф."""
    t = text.lower().translate(_APO)
    t = t.replace("ё", "е")
    t = _PUNCT.sub(" ", t)
    return " ".join(t.split())


def _lev(a, b):
    if not a:
        return len(b)
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def wer(ref, hyp):
    r, h = norm(ref).split(), norm(hyp).split()
    return (_lev(r, h) / len(r), len(r)) if r else (0.0, 0)


def cer(ref, hyp):
    r, h = list(norm(ref)), list(norm(hyp))
    return (_lev(r, h) / len(r), len(r)) if r else (0.0, 0)


def load_sample(n=30, seed=20260909, max_dur=25.0):
    """Вибірка з FLEURS uk_ua test.

    Свідомо відкидаємо репліки з цифрами в еталоні: whisper/parakeet пишуть
    числа цифрами, а еталон — словами, і WER роздувався б на розбіжності
    формату, а не на реальних помилках розпізнавання.
    """
    rows = []
    with open(os.path.join(FLEURS, "test.tsv"), encoding="utf-8") as f:
        for r in csv.reader(f, delimiter="\t"):
            if len(r) >= 7 and not re.search(r"\d", r[2]):
                rows.append({"file": r[1], "raw": r[2], "ref": r[3], "gender": r[6]})
    seen, uniq = set(), []
    for r in rows:                      # одна репліка на речення (у FLEURS їх 2-3 диктори)
        if r["ref"] in seen:
            continue
        seen.add(r["ref"])
        uniq.append(r)
    rng = np.random.default_rng(seed)
    rng.shuffle(uniq)
    out = []
    for r in uniq:
        p = os.path.join(FLEURS, "test", r["file"])
        if not os.path.exists(p):
            continue
        dur = os.path.getsize(p) / 4 / SR
        if dur > max_dur or dur < 3.0:
            continue
        r["dur"] = dur
        r["path"] = p
        out.append(r)
        if len(out) >= n:
            break
    return out
