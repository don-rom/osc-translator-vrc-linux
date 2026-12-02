#!/bin/bash
# Послідовний прогін усіх режимів. Строго по одному за раз — інакше
# заміри часу нічого не варті (спільні GPU і CPU).
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
export LD_LIBRARY_PATH="$PWD/whisper-cpp:$LD_LIBRARY_PATH"
B="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
N=${N:-30}
run () {  # label device model
  if [ -f "$B/results/$1.json" ]; then echo "== $1: вже є, пропускаю"; return; fi
  echo "===== $1 ($2 / $3) ====="
  ./venv/bin/python3.12 -u "$B/run_backend.py" "$1" "$2" "$3" "$N" 2>&1 | tail -4
  sleep 3
}
run parakeet-q4_0        parakeet  parakeet-tdt-0.6b-v3-q4_0
run parakeet-q4_k        parakeet  parakeet-tdt-0.6b-v3-q4_k
run parakeet-q8_0        parakeet  parakeet-tdt-0.6b-v3-q8_0
run parakeet-f16         parakeet  parakeet-tdt-0.6b-v3-f16
run parakeet-f32         parakeet  parakeet-tdt-0.6b-v3-f32
run gpu-small            gpu       small
run gpu-medium           gpu       medium
run gpu-large-v3-turbo   gpu       large-v3-turbo
run gpu-large-v3         gpu       large-v3
run moonshine-base       moonshine moonshine-uk-base
run cpu-small            cpu       small
run cpu-medium           cpu       medium
echo "БЕНЧМАРК ЗАВЕРШЕНО"
