# -*- coding: utf-8 -*-
"""Точна ідентичність кожної протестованої конфігурації.

name    — як підписувати в графіку й таблиці
file    — що саме лежить на диску / як зветься каталог моделі
origin  — звідки взялась вага (репозиторій-джерело) та її оригінал
engine  — чим виконується
prec    — точність ваг
size    — МіБ на диску (заміряно)
"""
PK_ORIGIN = "ggml-org/parakeet-GGUF · оригінал nvidia/parakeet-tdt-0.6b-v3"
PK_ENGINE = "parakeet-serve (whisper.cpp fork) · Vulkan"
WH_ORIGIN = "ggerganov/whisper.cpp · оригінал openai/whisper-{}"
WH_ENGINE = "whisper-server (whisper.cpp) · Vulkan"
CT_ENGINE = "faster-whisper (CTranslate2) · CPU, 6 потоків"

MODELS = {
 "parakeet-q4_0": dict(name="Parakeet TDT 0.6B v3 · q4_0", file="ggml-parakeet-tdt-0.6b-v3-q4_0.bin",
                       origin=PK_ORIGIN, engine=PK_ENGINE, prec="4-біт", size=339),
 "parakeet-q4_k": dict(name="Parakeet TDT 0.6B v3 · q4_k", file="ggml-parakeet-tdt-0.6b-v3-q4_k.bin",
                       origin=PK_ORIGIN, engine=PK_ENGINE, prec="4-біт K-quant", size=396),
 "parakeet-q8_0": dict(name="Parakeet TDT 0.6B v3 · q8_0", file="ggml-parakeet-tdt-0.6b-v3-q8_0.bin",
                       origin=PK_ORIGIN, engine=PK_ENGINE, prec="8-біт", size=638),
 "parakeet-f16":  dict(name="Parakeet TDT 0.6B v3 · f16",  file="ggml-parakeet-tdt-0.6b-v3-f16.bin",
                       origin=PK_ORIGIN, engine=PK_ENGINE, prec="f16", size=1198),
 "parakeet-f32":  dict(name="Parakeet TDT 0.6B v3 · f32",  file="ggml-parakeet-tdt-0.6b-v3-f32.bin",
                       origin=PK_ORIGIN, engine=PK_ENGINE, prec="f32", size=2392),
 "gpu-small":     dict(name="Whisper small · GPU",         file="ggml-small.bin",
                       origin=WH_ORIGIN.format("small"), engine=WH_ENGINE, prec="f16", size=465),
 "gpu-medium":    dict(name="Whisper medium · GPU",        file="ggml-medium.bin",
                       origin=WH_ORIGIN.format("medium"), engine=WH_ENGINE, prec="f16", size=1463),
 "gpu-large-v3-turbo": dict(name="Whisper large-v3-turbo · GPU", file="ggml-large-v3-turbo.bin",
                       origin=WH_ORIGIN.format("large-v3-turbo"), engine=WH_ENGINE, prec="f16", size=1549),
 "gpu-large-v3":  dict(name="Whisper large-v3 · GPU",      file="ggml-large-v3.bin",
                       origin=WH_ORIGIN.format("large-v3"), engine=WH_ENGINE, prec="f16", size=2952),
 "moonshine-base":dict(name="Moonshine base-uk · CPU",     file="base-uk/quantized (encoder+decoder .ort)",
                       origin="download.moonshine.ai · Moonshine Community License (некомерційна)",
                       engine="moonshine-voice (onnxruntime) · CPU", prec="int8 ONNX", size=135),
 "cpu-small":     dict(name="Whisper small · CPU",         file="Systran/faster-whisper-small",
                       origin="Systran/faster-whisper-small · оригінал openai/whisper-small",
                       engine=CT_ENGINE, prec="int8", size=464),
 "cpu-medium":    dict(name="Whisper medium · CPU",        file="Systran/faster-whisper-medium",
                       origin="Systran/faster-whisper-medium · оригінал openai/whisper-medium",
                       engine=CT_ENGINE, prec="int8", size=1460),
}
