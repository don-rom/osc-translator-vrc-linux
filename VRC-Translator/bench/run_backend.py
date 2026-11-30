# -*- coding: utf-8 -*-
"""Прогін одного бекенду по вибірці FLEURS у режимі realtime.

Ключова ідея: режим realtime у боті НЕ інкрементальний — кожні STREAM_TRIGGER
секунд він віддає бекенду ВЕСЬ накопичений буфер від початку фрази, а після
паузи — ще раз усю фразу цілком. Тому для кожної репліки ми міряємо окремо
кожен такий «проміжний» прохід (аудіо 0..k*S) і фінальний (0..T). Часи цих
проходів потім згодовуються симуляції черги, яка відтворює логіку
transcribe_worker + process_words_dynamic.
"""
import json, os, sys, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_sample, read_wav_f32, SR

label, device, model, n_str = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
N = int(n_str)

sys.argv = ["bot", "12.0", "uk", "en", "800", model, "realtime", device]
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import translate_bot as tb   # noqa: E402  (ініціалізація бекенду — на імпорті)

active = ("parakeet" if tb.USE_PARAKEET_BACKEND else
          "moonshine" if tb.USE_MOONSHINE_BACKEND else
          "gpu" if tb.USE_GPU_BACKEND else "cpu")
if active != device:
    print(f"!!! бекенд не піднявся: просили {device}, активний {active}", file=sys.stderr)
    sys.exit(2)

STREAM_TRIGGER = 4.0 if tb.USE_MOONSHINE_BACKEND else 3.0
SILENCE_TAIL = 0.5          # MAX_SILENCE_BYTES у боті

sample = load_sample(N)

# прогрів (перший виклик завжди довший — компіляція шейдерів/алокації)
warm = read_wav_f32(sample[0]["path"])[:SR * 3]
for _ in range(2):
    tb.transcribe(warm, "uk")

out = {"label": label, "device": device, "model": model,
       "stream_trigger": STREAM_TRIGGER, "utterances": []}

for i, u in enumerate(sample, 1):
    audio = read_wav_f32(u["path"])
    peak = float(np.abs(audio).max())
    if peak > 0:
        audio = audio * (0.7 / peak)      # вирівнюємо рівень, як робить EasyEffects
    T = len(audio) / SR
    ends = []
    k = 1
    while k * STREAM_TRIGGER < T:
        ends.append(k * STREAM_TRIGGER)
        k += 1
    passes = []
    for e in ends:                        # проміжні оновлення
        seg = audio[:int(e * SR)]
        t0 = time.perf_counter()
        txt = tb.transcribe(seg, "uk")
        passes.append({"end_s": e, "final": False,
                       "elapsed": time.perf_counter() - t0, "text": txt})
    t0 = time.perf_counter()              # фінальний прохід по всій фразі
    txt = tb.transcribe(audio, "uk")
    passes.append({"end_s": T, "final": True,
                   "elapsed": time.perf_counter() - t0, "text": txt})

    out["utterances"].append({
        "file": u["file"], "dur": T, "ref": u["ref"], "raw": u["raw"],
        "gender": u["gender"], "passes": passes,
    })
    print(f"[{label}] {i}/{len(sample)}  T={T:5.1f}s  проходів={len(passes)}  "
          f"фінал={passes[-1]['elapsed']:5.2f}s  RTF={passes[-1]['elapsed']/T:.3f}",
          flush=True)

dst = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", f"{label}.json")
os.makedirs(os.path.dirname(dst), exist_ok=True)
with open(dst, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print("збережено:", dst)
