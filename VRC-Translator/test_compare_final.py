import time
import subprocess
import numpy as np
from moonshine_voice import Transcriber, ModelArch, get_model_for_language

print("Запис 7 секунд (EasyEffects)... Скажи ту саму фразу ще раз, природно!")
cmd = ["pw-record", "--raw", "--format=s16", "--rate=16000", "--channels=1",
       "--target", "easyeffects_source", "-"]
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
raw = proc.stdout.read(16000 * 2 * 7)
proc.terminate()

audio_i16 = np.frombuffer(raw, dtype=np.int16)
audio_f32_list = (audio_i16.astype(np.float32) / 32768.0).tolist()

# ── Moonshine base-uk ─────────────────────────────────────────────
model_path, model_arch = get_model_for_language(wanted_language="uk", wanted_model_arch=ModelArch.BASE)
transcriber = Transcriber(model_path=model_path, model_arch=model_arch)
t0 = time.time()
result = transcriber.transcribe_without_streaming(audio_f32_list, sample_rate=16000)
moonshine_time = time.time() - t0
moonshine_text = " ".join(l.text for l in result.lines)
transcriber.close()

print(f"\n[Moonshine base-uk]  ⏱ {moonshine_time:.3f}с   📝 {moonshine_text}")
print("\nПорівняй з тим, що зазвичай видає твій whisper-server (medium/GPU) на такій фразі.")
