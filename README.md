# OSC Translator VRC Linux

**Українська** · [English](README.en.md)

Голосовий перекладач і чатбокс для VRChat під Linux. Ви говорите в мікрофон
українською (чи іншою мовою), а в чатбоксі над головою з'являється переклад.

| Тека | Що це |
|---|---|
| [`VRC-Translator/`](VRC-Translator) | Перекладач на Python: мікрофон (PipeWire) → розпізнавання мовлення (Parakeet / Whisper / Moonshine) → Google Translate → чатбокс VRChat |
| [`osc-chatbox/`](osc-chatbox) | GUI на Rust + Qt 6/QML: чатбокс, статус, метрики системи, музика, AFK, а також запуск і керування перекладачем |

Перекладач працює і сам по собі (`start.sh` у терміналі), і з вкладки
«Перекладач» в osc-chatbox. У другому випадку в чатбокс пише лише один процес,
тож два джерела не перебивають одне одного. osc-chatbox не обов'язковий.

**osc-chatbox** це модифікована версія
[OSC Chatbox від lemonxah](https://github.com/lemonxah/osc-chatbox): з
покращеним інтерфейсом і виправленнями, а також з новою вкладкою
«Перекладач», графічним інтерфейсом для керування VRC-Translator (вибір
бекенда, моделі й мов, запуск і зупинка, статус і розпізнаний текст).

> [!IMPORTANT]
> **Перевірено лише на Arch Linux з відеокартою AMD Radeon RX 9060 XT
> (покоління RX 9000, RDNA 4).** Інструкції для Debian/Ubuntu, Fedora,
> openSUSE, а також для відеокарт NVIDIA та Intel складені за документацією і
> не перевірялись, назви пакетів можуть відрізнятися. Якщо щось не зійшлося,
> відкрийте issue.

> [!NOTE]
> **Зроблено за допомогою AI.** Значну частину коду, скриптів і документації
> написано з допомогою AI-асистента (Claude від Anthropic). Автор ставив
> задачі, перевіряв результат і тестував усе на своїй системі.

## Зміст

1. [Як це працює](#як-це-працює)
2. [Що потрібно](#що-потрібно)
3. [Крок 1. Системні пакети](#крок-1-системні-пакети)
4. [Крок 2. Python 3.12](#крок-2-python-312)
5. [Крок 3. Завантаження і встановлення перекладача](#крок-3-завантаження-і-встановлення-перекладача)
6. [Крок 4. Налаштування VRChat](#крок-4-налаштування-vrchat)
7. [Крок 5. Мікрофон](#крок-5-мікрофон)
8. [Крок 6. Перший запуск](#крок-6-перший-запуск)
9. [Крок 7 (необов'язковий). osc-chatbox](#крок-7-необовязковий-osc-chatbox)
10. [OSC-порти і сумісність з іншими OSC-програмами](#osc-порти-і-сумісність-з-іншими-osc-програмами)
11. [Бекенди і моделі](#бекенди-і-моделі)
12. [Запуск вручну і змінні середовища](#запуск-вручну-і-змінні-середовища)
13. [Оновлення і видалення](#оновлення-і-видалення)
14. [Якщо щось не так](#якщо-щось-не-так)
15. [Ліцензія](#ліцензія)

## Як це працює

```
мікрофон ──pw-record──► translate_bot.py ──► розпізнавання (GPU або CPU)
                              │
                              ├──► Google Translate (через інтернет)
                              │
                              └──OSC /chatbox/input──► VRChat (UDP 9000)

VRChat ──OSC /avatar/parameters/MuteSelf──► бот (UDP 9001 або 9002)
```

Бот слухає мікрофон, чекає паузу (або оновлює текст кожні кілька секунд у
режимі реального часу), розпізнає фразу, перекладає її і шле в чатбокс. Коли
мікрофон у грі вимкнено, бот не перекладає.

## Що потрібно

| | Що | Для чого |
|---|---|---|
| ОС | Linux із **PipeWire** | захоплення звуку через `pw-record` |
| Python | **3.12** | перекладач (інші версії не перевірялись) |
| Збірка | `git`, `cmake`, `make`, компілятор C++ (gcc або clang) | збирання whisper.cpp і `parakeet-serve` |
| GPU (бажано) | драйвер **Vulkan**, заголовки Vulkan, `glslc` | швидке розпізнавання на відеокарті |
| Утиліти | `wget`, `pkill` (procps), `ss` (iproute2) | завантаження моделей, керування процесами, діагностика портів |
| Мережа | інтернет | переклад (Google Translate) і перше завантаження моделей |
| Диск | ~1.2 ГБ venv, ~0.5 ГБ збірка, модель 0.4–3 ГБ | |
| Відеопам'ять | ~1 ГБ для Parakeet q8_0, до ~4 ГБ для Whisper large-v3 | |

Без відеокарти теж працює: бекенди `cpu` (faster-whisper) і `moonshine`
обходяться процесором, просто повільніше.

## Крок 1. Системні пакети

Оберіть свій дистрибутив. Пакет драйвера Vulkan залежить від відеокарти.

### Arch Linux, EndeavourOS, Manjaro (перевірено)

```bash
sudo pacman -S --needed base-devel git cmake wget pipewire iproute2 procps-ng \
    vulkan-icd-loader vulkan-headers shaderc vulkan-tools
# драйвер Vulkan для AMD:
sudo pacman -S --needed vulkan-radeon
# для Intel: vulkan-intel; для NVIDIA: nvidia-utils (з пропрієтарним драйвером)
```

### Debian 13 / Ubuntu 24.04 і новіші (не перевірено)

```bash
sudo apt install build-essential git cmake wget pipewire-bin iproute2 procps \
    libvulkan-dev glslc vulkan-tools mesa-vulkan-drivers
```

`mesa-vulkan-drivers` дає Vulkan для AMD та Intel. Для NVIDIA потрібен
пропрієтарний драйвер. Якщо пакета `glslc` немає, він є у
[Vulkan SDK](https://vulkan.lunarg.com/sdk/home#linux).

### Fedora 40 і новіші (не перевірено)

```bash
sudo dnf install gcc-c++ make git cmake wget pipewire-utils iproute procps-ng \
    vulkan-loader-devel vulkan-headers glslc vulkan-tools mesa-vulkan-drivers
```

### openSUSE Tumbleweed (не перевірено)

```bash
sudo zypper install gcc-c++ make git cmake wget pipewire-tools iproute2 procps \
    vulkan-devel vulkan-headers shaderc vulkan-tools libvulkan_radeon
```

### Перевірка

```bash
pw-record --version     # має бути PipeWire
vulkaninfo --summary    # має показати вашу відеокарту
glslc --version
```

## Крок 2. Python 3.12

Перекладач перевірено на Python 3.12. Перевірте, чи він у вас є:

```bash
python3.12 --version
```

Якщо команди немає (на Arch системний Python уже новіший, на Debian 13 це
3.13), найпростіше поставити 3.12 через [uv](https://docs.astral.sh/uv/). Він
не чіпає системний Python:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
# перезапустіть термінал, потім:
uv python install 3.12
```

`setup.sh` сам знайде Python, встановлений через uv. Інші варіанти: на Arch
пакет `python312` з AUR, на Ubuntu 24.04 `sudo apt install python3.12-venv`, на
Fedora `sudo dnf install python3.12`. Будь-який інший шлях можна вказати так:
`PYTHON=/шлях/до/python3.12 ./setup.sh`.

## Крок 3. Завантаження і встановлення перекладача

```bash
git clone https://github.com/don-rom/osc-translator-vrc-linux.git ~/osc-translator-vrc-linux
cd ~/osc-translator-vrc-linux/VRC-Translator
./setup.sh
```

Що робить `setup.sh`:

1. Створює `venv/` і ставить Python-залежності з `requirements.txt`
   (близько 1.2 ГБ).
2. Клонує [whisper.cpp](https://github.com/ggml-org/whisper.cpp) у
   `whisper-cpp-src/` на перевіреному коміті.
3. Додає до нього `parakeet-serve` (з теки `parakeet-serve/`) і збирає з
   Vulkan `whisper-cli`, `whisper-server` і `parakeet-serve`. Це займає 5–15 хвилин.
4. Копіює `whisper-cli` і `whisper-server` у `whisper-cpp/`, де бот їх шукає.

Варіанти:

```bash
./setup.sh python                 # лише Python-частина
./setup.sh native                 # лише збірка whisper.cpp і parakeet-serve
GGML_VULKAN=OFF ./setup.sh        # без GPU (усе на процесорі)
JOBS=4 ./setup.sh native          # обмежити кількість потоків збірки
```

Скрипт можна запускати повторно, готове він пропускає або оновлює.

Моделей у репозиторії немає. `start.sh` завантажує обрану при першому запуску.

## Крок 4. Налаштування VRChat

1. У грі відкрийте **Action Menu → Options → OSC** і ввімкніть **Enabled**.
   Це робиться один раз.
2. Якщо VRChat запущено через Steam із Proton (зокрема у Flatpak-версії Steam),
   більше нічого налаштовувати не треба: OSC іде через `127.0.0.1`, а мережа
   в Proton і Flatpak спільна з системою.
3. Якщо ви вже користуєтесь іншими OSC-програмами (пульс, трекінг обличчя
   тощо), прочитайте розділ
   [OSC-порти](#osc-порти-і-сумісність-з-іншими-osc-програмами).

## Крок 5. Мікрофон

Бот бере звук через `pw-record` (16 кГц, моно). Типове джерело це вузол
`easyeffects_source`, тобто вихід [EasyEffects](https://github.com/wwmm/easyeffects).
Якщо EasyEffects у вас немає, PipeWire автоматично бере **мікрофон за
замовчуванням**, і окремо нічого робити не треба.

Щоб вказати інший мікрофон:

```bash
# список джерел звуку (шукайте media.class = Audio/Source)
pw-cli ls Node | grep -E 'node.name|media.class'
# запуск з конкретним джерелом
VRC_MIC_TARGET=alsa_input.usb-XXXX ./start.sh
# порожнє значення = мікрофон системи за замовчуванням
VRC_MIC_TARGET= ./start.sh
```

**Порада:** EasyEffects із шумодавом (RNNoise) і нормалізацією гучності
помітно зменшує хибні спрацювання на шум і дихання.

> [!WARNING]
> **PipeWire 1.6.11 і новіші:** `pw-record … -` пише в stdout уже не сирий PCM,
> а AU-файл (24 байти заголовка і big-endian семпли). Без прапорця `--raw`
> бот отримує шум замість голосу й «розпізнає» нісенітницю. У цьому
> репозиторії `--raw` уже стоїть. Якщо ви пишете власні скрипти з `pw-record`
> у трубу, додавайте його теж.

## Крок 6. Перший запуск

```bash
cd ~/osc-translator-vrc-linux/VRC-Translator
./start.sh
```

Меню українською:

| Пункт | Що робить |
|---|---|
| **1. Швидкий старт** | Parakeet q8_0 на GPU, режим реального часу, UA → EN. Рекомендовано |
| 2. Швидкий старт + мова | те саме, але питає мову голосу й мову перекладу (коди `uk`, `en`, `de`, `pl`, `ja`…) |
| 3. Вибір параметрів | вибір бекенда, режиму й моделі |
| 4. Кастомне | те саме плюс мови, час показу і поріг шуму |
| 5. Режим розробника | shell з активованим venv |

Перший запуск завантажує модель (Parakeet q8_0 це ~640 МБ) і вантажить її у
відеопам'ять, це до хвилини. Далі в терміналі видно розпізнаний текст і
переклад, а в грі він з'являється в чатбоксі.

**Режими.** «Реальний час» показує текст, поки ви говорите, і уточнює його.
«Рація» перекладає фразу цілком після паузи.

**Поріг шуму** (типово 800) це гучність, вище якої звук вважається мовленням.
Якщо бот реагує на фоновий шум, підніміть його. Якщо пропускає тихі слова,
знизьте.

Зупинка: `Ctrl+C`.

## Крок 7 (необов'язковий). osc-chatbox

GUI з чатбоксом, статусом, музикою, метриками системи і кнопкою запуску
перекладача.

Потрібні Rust (stable) і Qt 6 з модулями QtQuick, QtQuick.Controls,
QtQuick.Layouts і QtCore. Rust краще ставити через [rustup](https://rustup.rs),
бо в репозиторіях деяких дистрибутивів він застарий.

**Arch (перевірено)**, як пакет:

```bash
sudo pacman -S --needed rust clang qt6-base qt6-declarative pciutils
# необов'язково: playerctl (поточний трек), xorg-xrandr (частота монітора)
cd ~/osc-translator-vrc-linux/osc-chatbox
BUILDDIR=~/.cache/osc-chatbox-build makepkg -fsi
```

`BUILDDIR` обов'язковий: без нього makepkg кладе `$srcdir` у `./src`, тобто
прямо в теку з кодом.

**Debian/Ubuntu (не перевірено):**

```bash
sudo apt install clang qt6-base-dev qt6-declarative-dev qml6-module-qtquick \
    qml6-module-qtquick-controls qml6-module-qtquick-layouts qml6-module-qtcore \
    qml6-module-qtquick-templates qml6-module-qtquick-window \
    qml6-module-qtqml-workerscript pciutils
```

**Fedora (не перевірено):**

```bash
sudo dnf install clang qt6-qtbase-devel qt6-qtdeclarative-devel pciutils
```

Збірка на будь-якому дистрибутиві:

```bash
cd ~/osc-translator-vrc-linux/osc-chatbox
cargo build --release
./target/release/osc-chatbox
```

Щоб з'явився значок у меню програм (якщо ставили не пакетом Arch):

```bash
install -Dm755 target/release/osc-chatbox ~/.local/bin/osc-chatbox
install -Dm644 osc-chatbox.desktop ~/.local/share/applications/osc-chatbox.desktop
install -Dm644 osc-chatbox.png ~/.local/share/icons/hicolor/256x256/apps/osc-chatbox.png
```

**Зв'язок із перекладачем.** На вкладці «Перекладач» вкажіть теку
`VRC-Translator` (якщо репозиторій у `~/osc-translator-vrc-linux`, вона
підхопиться сама), виберіть бекенд і мови та натисніть запуск. osc-chatbox
запускає `translate_bot.py` сам, тож `start.sh` у цьому випадку не потрібен.
Поки перекладач активний, решта модулів мовчить, бо в чатбоксі лише 144 символи.

## OSC-порти і сумісність з іншими OSC-програмами

| Порт (UDP, 127.0.0.1) | Хто слухає | Навіщо |
|---|---|---|
| **9000** | VRChat | бот і osc-chatbox шлють сюди `/chatbox/input` |
| **9001** | бот | VRChat шле сюди параметри аватара; бот читає `MuteSelf` |
| **9002** | бот (запасний) | якщо 9001 уже зайнятий іншою програмою |

Слати на 9000 можуть скільки завгодно програм одночасно. А от **приймати**
від VRChat може лише одна: VRChat надсилає OSC лише на один порт (9001), і
дві програми не можуть слухати його разом.

Якщо 9001 уже зайнятий (наприклад, програмою для пульсу, трекінгу обличчя чи
демоном, що стежить за аватаром), бот автоматично перейде на **9002** і напише
в лог, який процес тримає 9001. Далі є три варіанти:

1. **Пересилання (рекомендовано).** Налаштуйте ту програму пересилати отримані
   від VRChat пакети на `127.0.0.1:9002`. Багато OSC-утиліт це вміють
   (forward, OSC router, OSC relay).
2. **Нічого не робити.** Переклад працює, але бот не знає, чи вимкнено
   мікрофон у грі, і перекладатиме завжди.
3. **Перенаправити VRChat.** Параметр запуску VRChat у Steam
   `--osc=9000:127.0.0.1:9002` змушує гру слати на 9002. Тоді 9001 перестане
   отримувати дані, тож це годиться, лише якщо інша програма їх не потребує.

Перевірити, хто тримає порти:

```bash
ss -lunp | grep -E ':900[0-2]'
```

## Бекенди і моделі

| Бекенд | Де працює | Модель за замовчуванням | Розмір | Примітка |
|---|---|---|---|---|
| **parakeet** | GPU (Vulkan) | Parakeet TDT 0.6B v3 q8_0 | ~640 МБ | найточніший; 25 європейських мов з автовизначенням |
| **gpu** | GPU (Vulkan) | Whisper medium | 1.5 ГБ | також tiny, base, small, large-v3, large-v3-turbo |
| **cpu** | процесор | faster-whisper medium (int8) | 1.5 ГБ | працює без відеокарти |
| **moonshine** | процесор (ONNX) | Moonshine base-uk | невелика | лише українська; некомерційна ліцензія моделі |

Куди кладуться моделі:

- Parakeet: `VRC-Translator/whisper-cpp-src/models/`
- Whisper для GPU: `VRC-Translator/whisper-cpp/`
- faster-whisper: `~/.cache/huggingface/hub/`
- Moonshine: `~/.cache/moonshine_voice/`

Кілька відеокарт: whisper.cpp бере першу Vulkan-карту. Щоб вибрати іншу,
запустіть `GGML_VK_VISIBLE_DEVICES=1 ./start.sh` (номер із
`vulkaninfo --summary`).

### Що показав замір

Бенчмарк на FLEURS uk_ua (30 реплік), режим реального часу, RX 9060 XT.
Скрипти лежать у [`VRC-Translator/bench/`](VRC-Translator/bench).

| Бекенд | WER | Час на фразу |
|---|---|---|
| Parakeet q8_0 / f16 / f32 (GPU) | **5.7 %** | 0.06 с |
| Parakeet q4_0 (GPU) | 7.3 % | 0.06 с |
| Whisper large-v3 (GPU) | 11.2 % | 0.66 с |
| Whisper medium (CPU, int8) | 11.4 % | 2.35 с |
| Moonshine base-uk (CPU) | 13.2 % | 0.42 с |
| Whisper small (GPU) | 25.5 % | 0.24 с |

1. **q8_0 не гірший за f32**, а займає 638 МіБ замість 2.4 ГіБ. Саме він
   стоїть у «Швидкому старті».
2. **Пауза після фрази залежить не від моделі.** З приблизно 6 секунд на
   розпізнавання йде 0.06 с, решту забирають переклад і паузи виводу.
3. **«GPU» означає «швидше», а не «точніше».** На однаковій моделі
   faster-whisper на CPU точніший за whisper.cpp на Vulkan.

## Запуск вручну і змінні середовища

```bash
cd ~/osc-translator-vrc-linux/VRC-Translator
venv/bin/python translate_bot.py ЧАС МОВА_ГОЛОСУ МОВА_ПЕРЕКЛАДУ ПОРІГ МОДЕЛЬ РЕЖИМ БЕКЕНД
# приклад:
venv/bin/python translate_bot.py 12.0 uk en 800 parakeet-tdt-0.6b-v3-q8_0 realtime parakeet
```

| Аргумент | Значення |
|---|---|
| `ЧАС` | скільки секунд показувати фразу (лише для `push_to_talk`) |
| `МОВА_ГОЛОСУ`, `МОВА_ПЕРЕКЛАДУ` | коди мов Google Translate: `uk`, `en`, `de`, `pl`… |
| `ПОРІГ` | поріг шуму, типово 800 |
| `МОДЕЛЬ` | `parakeet-tdt-0.6b-v3-{q4_0,q4_k,q8_0,f16,f32}`, `tiny`…`large-v3-turbo`, `moonshine-uk-base` |
| `РЕЖИМ` | `realtime` або `push_to_talk` |
| `БЕКЕНД` | `parakeet`, `gpu`, `cpu`, `moonshine` |

Модель для `parakeet` і `gpu` має вже лежати на диску: її качає `start.sh`.

| Змінна | Що робить |
|---|---|
| `VRC_MIC_TARGET` | джерело звуку PipeWire (див. [Крок 5](#крок-5-мікрофон)) |
| `GGML_VK_VISIBLE_DEVICES` | яку Vulkan-карту використовувати |
| `OSC_CHATBOX_PIPE=1` | режим для osc-chatbox: бот не шле OSC, а друкує JSON у stdout |

Протокол з osc-chatbox, рядки JSON у stdout:

```json
{"t": "line", "tr": "One, two, three.", "src": "Один, два, три.", "final": true}
{"t": "status", "state": "ready", "text": "Parakeet TDT 0.6B v3 (GPU/Vulkan)"}
{"t": "clear"}
```

## Оновлення і видалення

Оновлення:

```bash
cd ~/osc-translator-vrc-linux
git pull
cd VRC-Translator && ./setup.sh
```

Видалення: видаліть теку `~/osc-translator-vrc-linux` і кеші моделей
(`~/.cache/huggingface/hub/models--Systran--faster-whisper-*`,
`~/.cache/moonshine_voice`). Якщо ставили osc-chatbox пакетом Arch:
`sudo pacman -R osc-chatbox`.

## Якщо щось не так

| Симптом | Що перевірити |
|---|---|
| Розпізнає нісенітницю або нічого | `pw-record` має йти з `--raw` (див. [Крок 5](#крок-5-мікрофон)); `VRC_MIC_TARGET` має вказувати на живий мікрофон. Остання фраза Parakeet зберігається в `/tmp/vrc_parakeet_last.wav`, її можна прослухати |
| Реагує на шум, дихання, клавіатуру | підніміть поріг шуму (пункт 4 меню) або увімкніть шумодав в EasyEffects |
| GPU-бекенд не стартує, бот переходить на CPU | бракує `whisper-cpp/whisper-server` або `whisper-cpp-src/build/bin/parakeet-serve`: запустіть `./setup.sh native`. Перевірте `vulkaninfo --summary` |
| `setup.sh`: «потрібен glslc» | поставте `shaderc` або `glslc` (Крок 1) або збирайте без GPU: `GGML_VULKAN=OFF ./setup.sh native` |
| `setup.sh`: «Python 3.12 не знайдено» | див. [Крок 2](#крок-2-python-312) |
| «Порт 9001 зайняв …» | див. [OSC-порти](#osc-порти-і-сумісність-з-іншими-osc-програмами) |
| У грі нічого не з'являється | чи ввімкнено OSC в Action Menu? Чи не запущено перекладач двічі (у терміналі й в osc-chatbox одночасно)? |
| Розпізнаний текст є, а перекладу немає | googletrans це неофіційний клієнт Google Translate, він може тимчасово блокуватися. Подивіться помилки в терміналі |
| Moonshine недоступний | перевірте, що `moonshine-voice` встановився: `venv/bin/pip show moonshine-voice`. Модель качається при першому запуску в `~/.cache/moonshine_voice` |
| osc-chatbox не показує музику | поставте `playerctl` |

## Ліцензія

Код поширюється під ліцензією [MIT](LICENSE). osc-chatbox є форком
[lemonxah/osc-chatbox](https://github.com/lemonxah/osc-chatbox) (MIT).

Моделі й бібліотеки мають власні ліцензії, див.
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Головне: Parakeet поширюється
під **CC-BY-4.0** (© NVIDIA), а українська модель **Moonshine під некомерційною
ліцензією**, тож для комерційного використання обирайте Parakeet або Whisper.
Переклад іде через неофіційний клієнт Google Translate і підпадає під умови
використання Google.

Це неофіційний проєкт, він не пов'язаний з VRChat Inc., NVIDIA, OpenAI чи
Google. Назви використано лише для опису сумісності.
