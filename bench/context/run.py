#!/usr/bin/env python3
"""Редактор перекладу на тестових фразах: якість, час і відеопам'ять.

    bench/context/run.py [набір] [варіант] [шарів на GPU]
    bench/context/run.py unseen clean 14

Набори dialogs.json і unseen.json: фрази суржиком, озвучені синтезатором і
розпізнані Parakeet Ultra (clean — як є, snr5 — із шумом), тож помилки в них
справжні. Переклад Google збережено, інтернет не потрібен. Кожне речення
друкується з перекладом Google, результатом редактора і правильним перекладом;
❓ означає, що редактор не певен і лишив переклад Google.
"""
import glob
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)
import context_editor


def vram():
    """МіБ відеопам'яті, зайняті на AMD-картах (в інших драйверів файлу немає)."""
    return sum(int(open(f).read()) >> 20
               for f in glob.glob("/sys/class/drm/card*/device/mem_info_vram_used"))


name, variant, layers = (sys.argv[1:] + ["unseen", "clean", "14"][len(sys.argv) - 1:])[:3]
with open(os.path.join(HERE, name + ".json")) as f:
    phrases = json.load(f)
files = context_editor.find_files(
    os.environ.get("CONTEXT_DIR", os.path.join(ROOT, "translate-llm")))
if not files:
    sys.exit("Редактор не встановлено: ./setup.sh context")

before = peak = vram()
editor = context_editor.ContextEditor(*files, gpu_layers=layers, timeout=60)
editor.start()
if not editor._ready.wait(180):
    sys.exit("Модель не завантажилась.")
times, sure, topic = [], 0, None
for phrase in phrases:
    if phrase["topic"] != topic:
        topic = phrase["topic"]
        editor._history.clear()
    heard, google = phrase[variant]["heard"], phrase[variant]["google"]
    started = time.monotonic()
    result = editor.edit(heard, google)
    times.append(time.monotonic() - started)
    peak = max(peak, vram())
    sure += bool(result)
    print(f"почуто: {heard}\n  Google:   {google}\n"
          + (f"  редактор: {result[1]}  ↳ {result[0]}\n" if result else "  редактор: ❓\n")
          + f"  треба:    {phrase['ref']}")
editor.stop()
times.sort()
print(f"\n{os.path.basename(files[1])}, шарів на GPU: {layers}. Певен у {sure} з {len(phrases)}. "
      f"Час на рядок: медіана {times[len(times) // 2]:.2f} с, 90 % до {times[int(len(times) * .9)]:.2f} с, "
      f"найдовше {times[-1]:.2f} с. Відеопам'ять: +{peak - before} МіБ.")
