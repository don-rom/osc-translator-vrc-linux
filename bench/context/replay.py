#!/usr/bin/env python3
"""Прогнати редактор ще раз по журналу живої розмови.

    bench/context/replay.py translate-llm/journal.jsonl [шарів на GPU]

Журнал бот пише, якщо створити translate-llm/journal.jsonl. Друкуються рядки,
де новий результат відрізняється від показаного тоді, і підсумок.
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import context_editor

with open(sys.argv[1], encoding="utf-8") as f:
    lines = [e for e in map(json.loads, f) if e["event"] == "line"]
files = context_editor.find_files(
    os.environ.get("CONTEXT_DIR", os.path.join(ROOT, "translate-llm")))
if not files:
    sys.exit("Редактор не встановлено: ./setup.sh context")
editor = context_editor.ContextEditor(*files, sys.argv[2] if len(sys.argv) > 2 else "0", timeout=60)
editor.start()
if not editor._ready.wait(180):
    sys.exit("Модель не завантажилась.")
times, before, after, previous = [], 0, 0, 0.0
for n, line in enumerate(lines, 1):
    if line["time"] - previous > context_editor.CONTEXT_MAX_AGE:
        editor._history.clear()
    previous = line["time"]
    started = time.monotonic()
    result = editor.edit(line["heard"], line["google"], line.get("confidence", 1.0))
    times.append(time.monotonic() - started)
    shown, translated = result or ("❓ " + line["heard"], line["google"])
    before += line["shown"].startswith("❓")
    after += not result
    if (shown, translated) != (line["shown"], line["translated"]):
        print(f"{n}|{line['heard']}|{line['google']}\n  було: {line['translated']} ↳ {line['shown']}"
              f"\n  є:    {translated} ↳ {shown}")
editor.stop()
times.sort()
print(f"\nРядків {len(lines)}, ❓ було {before}, стало {after}. "
      f"Медіана {times[len(times) // 2]:.2f} с, найдовше {times[-1]:.2f} с.")
