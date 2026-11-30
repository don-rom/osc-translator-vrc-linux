# OSC Translator VRC Linux

[Українська](README.md) · **English**

A voice translator and chatbox companion for VRChat on Linux. You speak into
your microphone in Ukrainian (or another language) and the translation shows
up in the chatbox above your head.

| Folder | What it is |
|---|---|
| [`VRC-Translator/`](VRC-Translator) | Python translator: microphone (PipeWire) → speech recognition (Parakeet / Whisper / Moonshine) → Google Translate → VRChat chatbox |
| [`osc-chatbox/`](osc-chatbox) | Rust + Qt 6/QML GUI: chatbox, status, system stats, now playing, AFK, plus launching and controlling the translator |

The translator runs either on its own (`start.sh` in a terminal) or from the
"Translator" tab in osc-chatbox. In the latter case only one process writes to
the chatbox, so the two sources never talk over each other. osc-chatbox is
optional.

**osc-chatbox** is a modified version of
[OSC Chatbox by lemonxah](https://github.com/lemonxah/osc-chatbox) with an
improved interface and fixes, plus a new "Translator" tab: a GUI for
controlling VRC-Translator (choose backend, model and languages, start and
stop, see status and recognised text).

> [!IMPORTANT]
> **Tested only on Arch Linux with an AMD Radeon RX 9060 XT (RX 9000 series,
> RDNA 4).** The instructions for Debian/Ubuntu, Fedora and openSUSE, and for
> NVIDIA and Intel GPUs, are based on documentation and have not been tested;
> package names may differ. If something does not match, please open an issue.

> [!NOTE]
> **Made with the help of AI.** A large part of the code, scripts and
> documentation was written with an AI assistant (Claude by Anthropic). The
> author set the tasks, reviewed the results and tested everything on their own
> system.

The `start.sh` menu, logs and code comments are in Ukrainian; this README
explains every option.

## Contents

1. [How it works](#how-it-works)
2. [Requirements](#requirements)
3. [Step 1. System packages](#step-1-system-packages)
4. [Step 2. Python 3.12](#step-2-python-312)
5. [Step 3. Download and install the translator](#step-3-download-and-install-the-translator)
6. [Step 4. VRChat setup](#step-4-vrchat-setup)
7. [Step 5. Microphone](#step-5-microphone)
8. [Step 6. First run](#step-6-first-run)
9. [Step 7 (optional). osc-chatbox](#step-7-optional-osc-chatbox)
10. [OSC ports and other OSC apps](#osc-ports-and-other-osc-apps)
11. [Backends and models](#backends-and-models)
12. [Running by hand and environment variables](#running-by-hand-and-environment-variables)
13. [Updating and uninstalling](#updating-and-uninstalling)
14. [Troubleshooting](#troubleshooting)
15. [License](#license)

## How it works

```
microphone ──pw-record──► translate_bot.py ──► speech recognition (GPU or CPU)
                                │
                                ├──► Google Translate (over the internet)
                                │
                                └──OSC /chatbox/input──► VRChat (UDP 9000)

VRChat ──OSC /avatar/parameters/MuteSelf──► bot (UDP 9001 or 9002)
```

The bot listens to the microphone, waits for a pause (or refreshes the text
every few seconds in real-time mode), recognises the phrase, translates it and
sends it to the chatbox. While you are muted in game, it does not translate.

## Requirements

| | What | Why |
|---|---|---|
| OS | Linux with **PipeWire** | audio capture via `pw-record` |
| Python | **3.12** | the translator (other versions untested) |
| Build | `git`, `cmake`, `make`, a C++ compiler (gcc or clang) | building whisper.cpp and `parakeet-serve` |
| GPU (recommended) | a **Vulkan** driver, Vulkan headers, `glslc` | fast recognition on the GPU |
| Tools | `wget`, `pkill` (procps), `ss` (iproute2) | model downloads, process control, port diagnostics |
| Network | internet access | translation (Google Translate) and first model download |
| Disk | ~1.2 GB venv, ~0.5 GB build, model 0.4–3 GB | |
| VRAM | ~1 GB for Parakeet q8_0, up to ~4 GB for Whisper large-v3 | |

It also works without a GPU: the `cpu` (faster-whisper) and `moonshine`
backends run on the processor, just slower.

## Step 1. System packages

Pick your distribution. The Vulkan driver package depends on your GPU.

### Arch Linux, EndeavourOS, Manjaro (tested)

```bash
sudo pacman -S --needed base-devel git cmake wget pipewire iproute2 procps-ng \
    vulkan-icd-loader vulkan-headers shaderc vulkan-tools
# Vulkan driver for AMD:
sudo pacman -S --needed vulkan-radeon
# Intel: vulkan-intel; NVIDIA: nvidia-utils (with the proprietary driver)
```

### Debian 13 / Ubuntu 24.04 and newer (untested)

```bash
sudo apt install build-essential git cmake wget pipewire-bin iproute2 procps \
    libvulkan-dev glslc vulkan-tools mesa-vulkan-drivers
```

`mesa-vulkan-drivers` provides Vulkan for AMD and Intel. NVIDIA needs the
proprietary driver. If there is no `glslc` package, it ships with the
[Vulkan SDK](https://vulkan.lunarg.com/sdk/home#linux).

### Fedora 40 and newer (untested)

```bash
sudo dnf install gcc-c++ make git cmake wget pipewire-utils iproute procps-ng \
    vulkan-loader-devel vulkan-headers glslc vulkan-tools mesa-vulkan-drivers
```

### openSUSE Tumbleweed (untested)

```bash
sudo zypper install gcc-c++ make git cmake wget pipewire-tools iproute2 procps \
    vulkan-devel vulkan-headers shaderc vulkan-tools libvulkan_radeon
```

### Check

```bash
pw-record --version     # should report PipeWire
vulkaninfo --summary    # should list your GPU
glslc --version
```

## Step 2. Python 3.12

The translator is tested with Python 3.12. Check whether you have it:

```bash
python3.12 --version
```

If not (Arch's system Python is already newer, Debian 13 ships 3.13), the
easiest way is [uv](https://docs.astral.sh/uv/), which leaves the system Python
alone:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
# restart the terminal, then:
uv python install 3.12
```

`setup.sh` finds a uv-installed Python on its own. Alternatives: the
`python312` AUR package on Arch, `sudo apt install python3.12-venv` on Ubuntu
24.04, `sudo dnf install python3.12` on Fedora. Any other interpreter:
`PYTHON=/path/to/python3.12 ./setup.sh`.

## Step 3. Download and install the translator

```bash
git clone https://github.com/don-rom/osc-translator-vrc-linux.git ~/osc-translator-vrc-linux
cd ~/osc-translator-vrc-linux/VRC-Translator
./setup.sh
```

What `setup.sh` does:

1. Creates `venv/` and installs the Python dependencies from
   `requirements.txt` (about 1.2 GB).
2. Clones [whisper.cpp](https://github.com/ggml-org/whisper.cpp) into
   `whisper-cpp-src/` at a known-good commit.
3. Adds `parakeet-serve` (from the `parakeet-serve/` folder) and builds
   `whisper-cli`, `whisper-server` and `parakeet-serve` with Vulkan. This takes
   5–15 minutes.
4. Copies `whisper-cli` and `whisper-server` into `whisper-cpp/`, where the bot
   looks for them.

Options:

```bash
./setup.sh python                 # Python part only
./setup.sh native                 # whisper.cpp and parakeet-serve only
GGML_VULKAN=OFF ./setup.sh        # no GPU (everything on the CPU)
JOBS=4 ./setup.sh native          # limit build threads
```

The script is safe to re-run; it skips or updates what is already there.

No models are stored in the repository. `start.sh` downloads the one you pick
on first launch.

## Step 4. VRChat setup

1. In game, open **Action Menu → Options → OSC** and turn on **Enabled**. You
   only need to do this once.
2. If VRChat runs through Steam with Proton (including the Flatpak version of
   Steam), nothing else is needed: OSC goes over `127.0.0.1`, and Proton and
   Flatpak share the host network.
3. If you already use other OSC apps (heart rate, face tracking, etc.), read
   [OSC ports](#osc-ports-and-other-osc-apps).

## Step 5. Microphone

The bot captures audio with `pw-record` (16 kHz, mono). The default source is
the `easyeffects_source` node, the output of
[EasyEffects](https://github.com/wwmm/easyeffects). If you do not use
EasyEffects, PipeWire automatically falls back to your **default microphone**
and you do not need to do anything.

To use another microphone:

```bash
# list audio sources (look for media.class = Audio/Source)
pw-cli ls Node | grep -E 'node.name|media.class'
# run with a specific source
VRC_MIC_TARGET=alsa_input.usb-XXXX ./start.sh
# empty value = system default microphone
VRC_MIC_TARGET= ./start.sh
```

**Tip:** EasyEffects with noise suppression (RNNoise) and loudness
normalisation noticeably reduces false triggers on noise and breathing.

> [!WARNING]
> **PipeWire 1.6.11 and newer:** `pw-record … -` no longer writes raw PCM to
> stdout. It writes an AU file (24-byte header and big-endian samples). Without
> `--raw` the bot reads noise instead of your voice and "recognises" gibberish.
> This repository already passes `--raw`; add it to your own scripts too if you
> pipe `pw-record` into something.

## Step 6. First run

```bash
cd ~/osc-translator-vrc-linux/VRC-Translator
./start.sh
```

The menu (in Ukrainian):

| Option | What it does |
|---|---|
| **1. ШВИДКИЙ СТАРТ** (Quick start) | Parakeet q8_0 on GPU, real-time mode, UA → EN. Recommended |
| 2. Швидкий старт + вибір мови | same, but asks for the spoken and target language (codes like `uk`, `en`, `de`, `pl`, `ja`) |
| 3. Швидкий старт з вибором параметрів | choose backend, mode and model |
| 4. Кастомне налаштування | also languages, display time and noise threshold |
| 5. Режим розробника | a shell with the venv activated |

Prompts you will see: **Пристрій** = device/backend (1 CPU, 2 GPU Whisper,
3 Moonshine, 4 Parakeet), **Режим** = mode (1 push-to-talk, 2 real time),
**Модель / Якість** = model or quantisation, **Мова голосу** = spoken
language, **Мова перекладу** = target language, **Поріг шуму** = noise
threshold. Pressing Enter takes the default in brackets.

The first run downloads the model (Parakeet q8_0 is about 640 MB) and loads it
into VRAM, which takes up to a minute. After that the terminal shows the
recognised text and the translation, and it appears in the chatbox in game.

**Modes.** Real time ("Реальний час") shows text while you speak and refines
it. Push-to-talk ("Рація") translates the whole phrase after a pause.

**Noise threshold** (default 800) is the loudness above which sound counts as
speech. Raise it if the bot reacts to background noise; lower it if quiet
words are missed.

Stop with `Ctrl+C`.

## Step 7 (optional). osc-chatbox

A GUI with the chatbox, status, music, system stats and a button to start the
translator.

You need Rust (stable) and Qt 6 with the QtQuick, QtQuick.Controls,
QtQuick.Layouts and QtCore modules. Install Rust with
[rustup](https://rustup.rs); some distributions ship an old one.

**Arch (tested)**, as a package:

```bash
sudo pacman -S --needed rust clang qt6-base qt6-declarative pciutils
# optional: playerctl (now playing), xorg-xrandr (monitor refresh rate)
cd ~/osc-translator-vrc-linux/osc-chatbox
BUILDDIR=~/.cache/osc-chatbox-build makepkg -fsi
```

`BUILDDIR` is required: without it makepkg puts `$srcdir` in `./src`, right
inside the source tree.

**Debian/Ubuntu (untested):**

```bash
sudo apt install clang qt6-base-dev qt6-declarative-dev qml6-module-qtquick \
    qml6-module-qtquick-controls qml6-module-qtquick-layouts qml6-module-qtcore \
    qml6-module-qtquick-templates qml6-module-qtquick-window \
    qml6-module-qtqml-workerscript pciutils
```

**Fedora (untested):**

```bash
sudo dnf install clang qt6-qtbase-devel qt6-qtdeclarative-devel pciutils
```

Build on any distribution:

```bash
cd ~/osc-translator-vrc-linux/osc-chatbox
cargo build --release
./target/release/osc-chatbox
```

To get a menu entry (when not using the Arch package):

```bash
install -Dm755 target/release/osc-chatbox ~/.local/bin/osc-chatbox
install -Dm644 osc-chatbox.desktop ~/.local/share/applications/osc-chatbox.desktop
install -Dm644 osc-chatbox.png ~/.local/share/icons/hicolor/256x256/apps/osc-chatbox.png
```

**Connecting the translator.** In the "Перекладач" (Translator) tab, set the
`VRC-Translator` folder (picked up automatically if the repo is in
`~/osc-translator-vrc-linux`), choose backend and languages, and press start.
osc-chatbox launches `translate_bot.py` itself, so you do not need `start.sh`
in this case. While the translator is active the other modules stay quiet,
since the chatbox only holds 144 characters.

## OSC ports and other OSC apps

| Port (UDP, 127.0.0.1) | Listener | Purpose |
|---|---|---|
| **9000** | VRChat | the bot and osc-chatbox send `/chatbox/input` here |
| **9001** | the bot | VRChat sends avatar parameters here; the bot reads `MuteSelf` |
| **9002** | the bot (fallback) | used when 9001 is taken by another app |

Any number of apps can send to 9000 at once. **Receiving** from VRChat is
different: VRChat sends OSC to one port only (9001), and two programs cannot
listen on it together.

If 9001 is already taken (by a heart-rate app, face tracking, an avatar
daemon and so on), the bot moves to **9002** automatically and logs which
process holds 9001. Then you have three options:

1. **Forwarding (recommended).** Configure that app to forward the packets it
   gets from VRChat to `127.0.0.1:9002`. Many OSC tools can do this (forward,
   OSC router, OSC relay).
2. **Do nothing.** Translation works, but the bot cannot tell when you are
   muted in game and translates all the time.
3. **Redirect VRChat.** The Steam launch option `--osc=9000:127.0.0.1:9002`
   makes the game send to 9002. Port 9001 then gets nothing, so only do this if
   the other app does not need that data.

To see who holds which port:

```bash
ss -lunp | grep -E ':900[0-2]'
```

## Backends and models

| Backend | Runs on | Default model | Size | Notes |
|---|---|---|---|---|
| **parakeet** | GPU (Vulkan) | Parakeet TDT 0.6B v3 q8_0 | ~640 MB | most accurate; 25 European languages with auto-detection |
| **gpu** | GPU (Vulkan) | Whisper medium | 1.5 GB | also tiny, base, small, large-v3, large-v3-turbo |
| **cpu** | CPU | faster-whisper medium (int8) | 1.5 GB | works without a GPU |
| **moonshine** | CPU (ONNX) | Moonshine base-uk | small | Ukrainian only; non-commercial model license |

Where models are stored:

- Parakeet: `VRC-Translator/whisper-cpp-src/models/`
- Whisper for GPU: `VRC-Translator/whisper-cpp/`
- faster-whisper: `~/.cache/huggingface/hub/`
- Moonshine: `~/.cache/moonshine_voice/`

Several GPUs: whisper.cpp uses the first Vulkan device. To pick another, run
`GGML_VK_VISIBLE_DEVICES=1 ./start.sh` (index from `vulkaninfo --summary`).

### Benchmark

FLEURS uk_ua (30 utterances), real-time mode, RX 9060 XT. Scripts live in
[`VRC-Translator/bench/`](VRC-Translator/bench).

| Backend | WER | Time per phrase |
|---|---|---|
| Parakeet q8_0 / f16 / f32 (GPU) | **5.7 %** | 0.06 s |
| Parakeet q4_0 (GPU) | 7.3 % | 0.06 s |
| Whisper large-v3 (GPU) | 11.2 % | 0.66 s |
| Whisper medium (CPU, int8) | 11.4 % | 2.35 s |
| Moonshine base-uk (CPU) | 13.2 % | 0.42 s |
| Whisper small (GPU) | 25.5 % | 0.24 s |

1. **q8_0 is as accurate as f32** and takes 638 MiB instead of 2.4 GiB, which
   is why Quick start uses it.
2. **The delay after a phrase is not the model.** Of roughly 6 seconds,
   recognition takes 0.06 s; the rest is translation and output pacing.
3. **"GPU" means faster, not more accurate.** With the same model,
   faster-whisper on CPU beats whisper.cpp on Vulkan.

## Running by hand and environment variables

```bash
cd ~/osc-translator-vrc-linux/VRC-Translator
venv/bin/python translate_bot.py DELAY SRC_LANG DEST_LANG THRESHOLD MODEL MODE BACKEND
# example:
venv/bin/python translate_bot.py 12.0 uk en 800 parakeet-tdt-0.6b-v3-q8_0 realtime parakeet
```

| Argument | Meaning |
|---|---|
| `DELAY` | seconds a phrase stays on screen (`push_to_talk` only) |
| `SRC_LANG`, `DEST_LANG` | Google Translate language codes: `uk`, `en`, `de`, `pl`… |
| `THRESHOLD` | noise threshold, default 800 |
| `MODEL` | `parakeet-tdt-0.6b-v3-{q4_0,q4_k,q8_0,f16,f32}`, `tiny`…`large-v3-turbo`, `moonshine-uk-base` |
| `MODE` | `realtime` or `push_to_talk` |
| `BACKEND` | `parakeet`, `gpu`, `cpu`, `moonshine` |

For `parakeet` and `gpu` the model must already be on disk; `start.sh`
downloads it.

| Variable | Effect |
|---|---|
| `VRC_MIC_TARGET` | PipeWire audio source (see [Step 5](#step-5-microphone)) |
| `GGML_VK_VISIBLE_DEVICES` | which Vulkan GPU to use |
| `OSC_CHATBOX_PIPE=1` | osc-chatbox mode: the bot sends no OSC and prints JSON to stdout |

The osc-chatbox protocol, JSON lines on stdout:

```json
{"t": "line", "tr": "One, two, three.", "src": "Один, два, три.", "final": true}
{"t": "status", "state": "ready", "text": "Parakeet TDT 0.6B v3 (GPU/Vulkan)"}
{"t": "clear"}
```

## Updating and uninstalling

Update:

```bash
cd ~/osc-translator-vrc-linux
git pull
cd VRC-Translator && ./setup.sh
```

Uninstall: delete `~/osc-translator-vrc-linux` and the model caches
(`~/.cache/huggingface/hub/models--Systran--faster-whisper-*`,
`~/.cache/moonshine_voice`). If you installed osc-chatbox as an Arch package:
`sudo pacman -R osc-chatbox`.

## Troubleshooting

| Symptom | What to check |
|---|---|
| Gibberish or nothing recognised | `pw-record` must run with `--raw` (see [Step 5](#step-5-microphone)); `VRC_MIC_TARGET` must point to a live microphone. The last Parakeet phrase is saved to `/tmp/vrc_parakeet_last.wav` so you can listen to it |
| Reacts to noise, breathing, keyboard | raise the noise threshold (menu option 4) or enable noise suppression in EasyEffects |
| GPU backend does not start, bot falls back to CPU | `whisper-cpp/whisper-server` or `whisper-cpp-src/build/bin/parakeet-serve` is missing: run `./setup.sh native`. Check `vulkaninfo --summary` |
| `setup.sh`: "потрібен glslc" (glslc required) | install `shaderc` or `glslc` (Step 1), or build without GPU: `GGML_VULKAN=OFF ./setup.sh native` |
| `setup.sh`: "Python 3.12 не знайдено" (not found) | see [Step 2](#step-2-python-312) |
| "Порт 9001 зайняв …" (port 9001 taken by …) | see [OSC ports](#osc-ports-and-other-osc-apps) |
| Nothing appears in game | is OSC enabled in the Action Menu? Is the translator running twice (in a terminal and in osc-chatbox at once)? |
| Text is recognised but not translated | googletrans is an unofficial Google Translate client and can be rate-limited; check the terminal for errors |
| Moonshine unavailable | check that `moonshine-voice` installed: `venv/bin/pip show moonshine-voice`. The model downloads to `~/.cache/moonshine_voice` on first use |
| osc-chatbox shows no music | install `playerctl` |

## License

The code is released under the [MIT License](LICENSE). osc-chatbox is a fork of
[lemonxah/osc-chatbox](https://github.com/lemonxah/osc-chatbox) (MIT).

Models and libraries have their own licenses, see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Most importantly, Parakeet is
**CC-BY-4.0** (© NVIDIA) and the Ukrainian **Moonshine model is
non-commercial**, so pick Parakeet or Whisper for commercial use. Translation
goes through an unofficial Google Translate client and is subject to Google's
terms.

This is an unofficial project and is not affiliated with VRChat Inc., NVIDIA,
OpenAI or Google. Names are used only to describe compatibility.
