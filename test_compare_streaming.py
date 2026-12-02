import subprocess
import time
import os
import io
import wave
import numpy as np
import requests

# Корінь проєкту = тека цього скрипта, а не жорстко ~/VRC-Translator.
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
WHISPER_CPP_DIR = os.path.join(PROJECT_DIR, "whisper-cpp")
WHISPER_SERVER_BIN = os.path.join(WHISPER_CPP_DIR, "whisper-server")
MODEL_FILE = os.path.join(WHISPER_CPP_DIR, "ggml-medium.bin")
WHISPER_URL = "http://127.0.0.1:8081"

RECORD_SECONDS = 15
SAMPLE_RATE = 16000

# ── 1. Запис 15 секунд ────────────────────────────────────────────
print(f"🎙  Запис {RECORD_SECONDS} секунд (EasyEffects)... Говори природно, БЕЗ довгих пауз!")
cmd = ["pw-record", "--raw", "--format=s16", "--rate=16000", "--channels=1",
       "--target", "easyeffects_source", "-"]
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
raw = proc.stdout.read(SAMPLE_RATE * 2 * RECORD_SECONDS)
proc.terminate()
audio_i16_full = np.frombuffer(raw, dtype=np.int16)
print(f"✅ Записано {len(audio_i16_full)/SAMPLE_RATE:.1f} сек аудіо.\n")

# ── WAV helper ────────────────────────────────────────────────────
def wav_bytes(audio_f32, sample_rate=16000):
    audio_i16 = np.clip(audio_f32 * 32767, -32768, 32767).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sample_rate)
        wf.writeframes(audio_i16.tobytes())
    buf.seek(0)
    return buf

# ── 2. Whisper-server ─────────────────────────────────────────────
def start_whisper_server():
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = WHISPER_CPP_DIR + ":" + env.get("LD_LIBRARY_PATH", "")
    p = subprocess.Popen(
        [WHISPER_SERVER_BIN, "-m", MODEL_FILE, "--host", "127.0.0.1", "--port", "8081", "-l", "uk"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
    )
    for _ in range(60):
        try:
            requests.get(WHISPER_URL, timeout=1)
            return p
        except Exception:
            time.sleep(0.5)
    return p

def transcribe_whisper(audio_f32, session):
    wav = wav_bytes(audio_f32)
    files = {"file": ("audio.wav", wav, "audio/wav")}
    data = {"language": "uk", "response_format": "json"}
    resp = session.post(f"{WHISPER_URL}/inference", files=files, data=data, timeout=30)
    if resp.status_code == 200:
        return resp.json().get("text", "").strip()
    return f"[HTTP {resp.status_code}]"

# ── 3. Moonshine ──────────────────────────────────────────────────
from moonshine_voice import Transcriber as MoonshineTranscriber, ModelArch, get_model_for_language

# ── Parakeet ──────────────────────────────────────────────────────
PARAKEET_DIR = os.path.join(PROJECT_DIR, "whisper-cpp-src")
PARAKEET_CLI = os.path.join(PARAKEET_DIR, "build", "bin", "parakeet-cli")
PARAKEET_MODEL = os.path.join(PARAKEET_DIR, "models", "ggml-parakeet-tdt-0.6b-v3-q8_0.bin")

def transcribe_parakeet(audio_f32):
    import wave as wavemod
    tmp_path = "/tmp/vrc_parakeet_test.wav"
    audio_i16 = np.clip(audio_f32 * 32767, -32768, 32767).astype(np.int16)
    with wavemod.open(tmp_path, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(16000)
        wf.writeframes(audio_i16.tobytes())
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = os.path.join(WHISPER_CPP_DIR) + ":" + env.get("LD_LIBRARY_PATH", "")
    result = subprocess.run(
        [PARAKEET_CLI, "-m", PARAKEET_MODEL, "-f", tmp_path, "-np"],
        capture_output=True, text=True, env=env, timeout=30,
    )
    lines = [l.strip() for l in result.stdout.splitlines() if l.strip()]
    return " ".join(lines).strip()


def load_moonshine():
    model_path, model_arch = get_model_for_language(wanted_language="uk", wanted_model_arch=ModelArch.BASE)
    return MoonshineTranscriber(model_path=model_path, model_arch=model_arch)

def transcribe_moonshine(audio_f32, transcriber):
    result = transcriber.transcribe_without_streaming(audio_f32.tolist(), sample_rate=16000)
    return " ".join(l.text for l in result.lines).strip()

# ── 4. Симуляція чанкового стрімінгу — так само, як в реальному боті ─
def simulate_streaming(audio_i16_full, chunk_interval_sec, transcribe_fn, label):
    print(f"\n{'='*70}\n▶ {label}  (тригер кожні {chunk_interval_sec}с)\n{'='*70}")
    chunk_samples = int(SAMPLE_RATE * chunk_interval_sec)
    total_samples = len(audio_i16_full)
    pos = chunk_samples
    chunk_num = 0
    while pos <= total_samples:
        chunk_num += 1
        # Бот щоразу шле НАКОПИЧЕНИЙ буфер з початку фрази (не тільки новий
        # шматок) — так само, як реальний voice_recognition_loop().
        buf_i16 = audio_i16_full[:pos]
        audio_f32 = buf_i16.astype(np.float32) / 32768.0
        t0 = time.time()
        text = transcribe_fn(audio_f32)
        elapsed = time.time() - t0
        print(f"[{chunk_num}] ({pos/SAMPLE_RATE:.1f}с накопичено) ⏱ {elapsed:.2f}с   📝 {text}")
        pos += chunk_samples
    if pos - chunk_samples < total_samples:
        audio_f32 = audio_i16_full.astype(np.float32) / 32768.0
        t0 = time.time()
        text = transcribe_fn(audio_f32)
        elapsed = time.time() - t0
        print(f"[фінал] (повні {total_samples/SAMPLE_RATE:.1f}с) ⏱ {elapsed:.2f}с   📝 {text}")

# ── Запуск тестів ────────────────────────────────────────────────
print("Запуск whisper-server (GPU/Vulkan)...")
wserver_proc = start_whisper_server()
session = requests.Session()
simulate_streaming(audio_i16_full, 3.0, lambda af: transcribe_whisper(af, session),
                    "WHISPER medium (GPU, тригер 3.0с — як в боті)")
wserver_proc.terminate()
try:
    wserver_proc.wait(timeout=5)
except Exception:
    wserver_proc.kill()

print("\nЗавантаження Moonshine base-uk...")
moonshine_transcriber = load_moonshine()
simulate_streaming(audio_i16_full, 4.0, lambda af: transcribe_moonshine(af, moonshine_transcriber),
                    "MOONSHINE base-uk (CPU, тригер 4.0с — як в боті)")
moonshine_transcriber.close()

print("\nЗавантаження Parakeet TDT 0.6B v3 (q8_0)...")
simulate_streaming(audio_i16_full, 3.0, lambda af: transcribe_parakeet(af),
                    "PARAKEET TDT 0.6B v3 (GPU, тригер 3.0с — як в боті)")

print("\n✅ Готово! Порівняй якість і швидкість вище.")
