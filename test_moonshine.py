import sys
import time
import subprocess
import numpy as np
from moonshine_voice import Transcriber, ModelArch, get_model_for_language

LANG = "uk"
MODEL_ARCH = ModelArch.BASE  # спробуємо TINY / SMALL_STREAMING / MEDIUM_STREAMING пізніше

print(f"[1/3] Завантаження моделі '{LANG}' ({MODEL_ARCH.name})...")
model_path, model_arch = get_model_for_language(wanted_language=LANG, wanted_model_arch=MODEL_ARCH)
print(f"      Шлях: {model_path}")

print("[2/3] Ініціалізація Transcriber...")
transcriber = Transcriber(model_path=model_path, model_arch=model_arch)

print("[3/3] Запис 5 секунд з мікрофона (через EasyEffects)... Говори зараз!")
cmd = ["pw-record", "--raw", "--format=s16", "--rate=16000", "--channels=1",
       "--target", "easyeffects_source", "-"]
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
raw = proc.stdout.read(16000 * 2 * 5)  # 5 секунд, 16-bit, mono
proc.terminate()

audio_i16 = np.frombuffer(raw, dtype=np.int16)
audio_f32 = (audio_i16.astype(np.float32) / 32768.0).tolist()

print("\nТранскрибація...")
t0 = time.time()
result = transcriber.transcribe_without_streaming(audio_f32, sample_rate=16000)
elapsed = time.time() - t0

print(f"\n⏱  Час: {elapsed:.2f} сек")
print("📝 Результат:")
for line in result.lines:
    print(f"   {line.text}")

transcriber.close()
