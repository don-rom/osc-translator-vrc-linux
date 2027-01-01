# Third-party notices

This repository contains **source code only**. No model weights, binaries,
Python wheels or datasets are committed. The components below are either
fetched by the setup scripts at install time or linked at build time; each is
governed by its own license.

## Code included in this repository

| Component | Where | License | Notes |
|---|---|---|---|
| parakeet-serve | `parakeet-serve/` | MIT | Written for this project as an example program for whisper.cpp; links against whisper.cpp / ggml (MIT, © The ggml authors). |

## Fetched or built by `setup.sh`

| Component | License | Source |
|---|---|---|
| whisper.cpp + ggml (built from source, pinned commit) | MIT, © The ggml authors | <https://github.com/ggml-org/whisper.cpp> |
| numpy | BSD-3-Clause | PyPI |
| python-osc | Unlicense (public domain) | PyPI |
| requests | Apache-2.0 | PyPI |
| googletrans 4.0.0rc1 (+ httpx 0.13 etc.) | MIT | <https://github.com/ssut/py-googletrans> |
| faster-whisper | MIT | <https://github.com/SYSTRAN/faster-whisper> |
| CTranslate2 | MIT | <https://github.com/OpenNMT/CTranslate2> |
| onnxruntime | MIT | <https://github.com/microsoft/onnxruntime> |
| moonshine-voice (library) | MIT, © Moonshine AI | <https://github.com/moonshine-ai/moonshine> |

## Models (downloaded on first use, not redistributed here)

| Model | License | Source |
|---|---|---|
| NVIDIA Parakeet TDT 0.6B v3 (GGUF conversion by ggml-org) | **CC-BY-4.0**, © NVIDIA | <https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3>, <https://huggingface.co/ggml-org/parakeet-GGUF> |
| OpenAI Whisper (ggml conversions) | MIT, © OpenAI | <https://github.com/openai/whisper>, <https://huggingface.co/ggerganov/whisper.cpp> |
| faster-whisper (CTranslate2 conversions of Whisper) | MIT | <https://huggingface.co/Systran> |
| Gemma 4 E4B (GGUF by Unsloth; optional, `./setup.sh context`) | Apache-2.0, © Google | <https://huggingface.co/google/gemma-4-E4B-it>, <https://huggingface.co/unsloth/gemma-4-E4B-it-GGUF> |
| Moonshine base-uk | **Moonshine AI Community License — non-commercial** | <https://moonshine-voice.readthedocs.io/en/latest/license/> |

**Moonshine Ukrainian model:** unlike the Moonshine library, the non-English
Moonshine models are released under a non-commercial community license. The
Moonshine backend is optional; if you use this project commercially, pick
Parakeet or Whisper instead.

**Parakeet attribution (CC-BY-4.0):** "Parakeet TDT 0.6B v3" by NVIDIA,
licensed under CC BY 4.0, <https://creativecommons.org/licenses/by/4.0/>.
Used unmodified (format conversion to GGUF only).

## Online services

The translator calls Google Translate through the unofficial `googletrans`
library. This is not an official Google API and is subject to Google's terms of
service; it may stop working or be rate-limited at any time.

## System libraries (used at runtime, not distributed)

PipeWire (`pw-record`) — MIT; Vulkan loader — Apache-2.0.

## Benchmark data

`bench/results/*.json` contain reference transcripts from the
Google FLEURS dataset (uk_ua), licensed **CC-BY-4.0**,
<https://huggingface.co/datasets/google/fleurs>. The audio itself is not in the
repository; `bench/common.py` reads it from `FLEURS_DIR`.
