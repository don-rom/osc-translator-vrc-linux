import time
import subprocess
import numpy as np
from moonshine_voice import Transcriber, ModelArch, get_model_for_language

LANG = "uk"
ARCHS_TO_TEST = [
    ModelArch.TINY,
    ModelArch.TINY_STREAMING,
    ModelArch.BASE,
    ModelArch.BASE_STREAMING,
    ModelArch.SMALL_STREAMING,
    ModelArch.MEDIUM_STREAMING,
]

print("Запис 7 секунд з мікрофона (EasyEffects)... Говори зараз, природну фразу!")
cmd = ["pw-record", "--raw", "--format=s16", "--rate=16000", "--channels=1",
       "--target", "easyeffects_source", "-"]
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
raw = proc.stdout.read(16000 * 2 * 7)
proc.terminate()

audio_i16 = np.frombuffer(raw, dtype=np.int16)
audio_f32 = (audio_i16.astype(np.float32) / 32768.0).tolist()

print("\n" + "=" * 70)
results = []
for arch in ARCHS_TO_TEST:
    try:
        print(f"\n[{arch.name}] Завантаження...")
        model_path, model_arch = get_model_for_language(wanted_language=LANG, wanted_model_arch=arch)
        transcriber = Transcriber(model_path=model_path, model_arch=model_arch)

        t0 = time.time()
        result = transcriber.transcribe_without_streaming(audio_f32, sample_rate=16000)
        elapsed = time.time() - t0

        text = " ".join(line.text for line in result.lines)
        print(f"[{arch.name}] ⏱ {elapsed:.3f}с  📝 {text}")
        results.append((arch.name, elapsed, text))
        transcriber.close()
    except Exception as e:
        print(f"[{arch.name}] ПОМИЛКА: {e}")
        results.append((arch.name, None, f"ПОМИЛКА: {e}"))

print("\n" + "=" * 70)
print("ПІДСУМОК:")
for name, elapsed, text in results:
    t_str = f"{elapsed:.3f}с" if elapsed is not None else "—"
    print(f"  {name:20s} {t_str:8s} {text}")
