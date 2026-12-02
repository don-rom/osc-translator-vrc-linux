#!/bin/bash
# Корінь проєкту = тека цього скрипта (а не жорстко ~/VRC-Translator),
# щоб проєкт працював з будь-якого шляху, включно з пробілами в назві.
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR" || { echo "Не вдалось перейти в $PROJECT_DIR"; exit 1; }
source "$PROJECT_DIR/venv/bin/activate"

# Запускаємо інтерпретатор venv за абсолютним шляхом: якщо activate з якоїсь
# причини не спрацював (напр. теку проєкту перенесли), "python" з PATH — це
# системний Python без faster-whisper/googletrans, і бот падає на імпортах.
PY="$PROJECT_DIR/venv/bin/python"
if [ ! -x "$PY" ]; then
    echo -e "\033[0;31m[Помилка]\033[0m venv не знайдено: $PY"
    exit 1
fi

export LD_LIBRARY_PATH="$PROJECT_DIR/whisper-cpp:$LD_LIBRARY_PATH"

CYAN='\033[0;36m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'

pkill -f whisper-server > /dev/null 2>&1
pkill -f pw-record      > /dev/null 2>&1

# ── Функція завантаження моделі ───────────────────────────────────────────────
download_model() {
    local name="$1"
    local dest_dir="$2"
    local dest="$dest_dir/ggml-${name}.bin"
    local url="https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-${name}.bin"
    if [ -f "$dest" ]; then
        echo -e "${GREEN}[Модель]${NC} '${name}' вже є."
        return 0
    fi
    echo -e "${CYAN}[Модель]${NC} Завантаження '${name}' з HuggingFace..."
    mkdir -p "$dest_dir"
    wget -q --show-progress -O "${dest}.tmp" "$url"
    if [ $? -eq 0 ] && [ -s "${dest}.tmp" ]; then
        mv "${dest}.tmp" "$dest"
        echo -e "${GREEN}[Модель]${NC} '${name}' завантажена."
        return 0
    else
        rm -f "${dest}.tmp"
        echo -e "${RED}[Модель]${NC} Не вдалось завантажити '${name}'. Перевір інтернет."
        return 1
    fi
}

download_parakeet_model() {
    local variant="$1"
    local dest_dir="$PROJECT_DIR/whisper-cpp-src/models"
    local dest="$dest_dir/ggml-parakeet-tdt-0.6b-v3-${variant}.bin"
    local url="https://huggingface.co/ggml-org/parakeet-GGUF/resolve/main/ggml-parakeet-tdt-0.6b-v3-${variant}.bin"
    if [ -f "$dest" ]; then
        echo -e "${GREEN}[Parakeet]${NC} '${variant}' вже є."
        return 0
    fi
    echo -e "${CYAN}[Parakeet]${NC} Завантаження '${variant}' з HuggingFace..."
    mkdir -p "$dest_dir"
    wget -q --show-progress -O "${dest}.tmp" "$url"
    if [ $? -eq 0 ] && [ -s "${dest}.tmp" ]; then
        mv "${dest}.tmp" "$dest"
        echo -e "${GREEN}[Parakeet]${NC} '${variant}' завантажена."
        return 0
    else
        rm -f "${dest}.tmp"
        echo -e "${RED}[Parakeet]${NC} Не вдалось завантажити '${variant}'. Перевір інтернет."
        return 1
    fi
}

# ── Функція друку структури проєкту (для режиму розробника) ──────────────────
print_project_tree() {
    echo -e "${CYAN}=======================================================${NC}"
    echo -e "${CYAN}          📂 СТРУКТУРА ПРОЄКТУ VRC-Translator          ${NC}"
    echo -e "${CYAN}=======================================================${NC}"

    echo -e "${YELLOW}── Python / Bash файли проєкту ──${NC}"
    find "$PROJECT_DIR" -maxdepth 1 \( -name "*.py" -o -name "*.sh" \) | sort | while read -r f; do
        size=$(du -h "$f" 2>/dev/null | cut -f1)
        echo -e "  ${GREEN}${f}${NC}  (${size})"
    done

    echo -e "\n${YELLOW}── whisper-cpp/ (бінарники) ──${NC}"
    find "$PROJECT_DIR/whisper-cpp" -maxdepth 1 -type f ! -name "*.bin" 2>/dev/null | sort | while read -r f; do
        size=$(du -h "$f" 2>/dev/null | cut -f1)
        echo -e "  ${GREEN}${f}${NC}  (${size})"
    done

    echo -e "\n${YELLOW}── whisper-cpp/ (моделі *.bin) ──${NC}"
    find "$PROJECT_DIR/whisper-cpp" -maxdepth 1 -name "*.bin" 2>/dev/null | sort | while read -r f; do
        size=$(du -h "$f" 2>/dev/null | cut -f1)
        echo -e "  ${GREEN}${f}${NC}  (${size})"
    done

    echo -e "\n${YELLOW}── whisper-cpp-src/ (якщо є, збірка з джерел) ──${NC}"
    if [ -d "$PROJECT_DIR/whisper-cpp-src" ]; then
        find "$PROJECT_DIR/whisper-cpp-src/build/bin" -maxdepth 1 -type f 2>/dev/null | sort | while read -r f; do
            echo -e "  ${GREEN}${f}${NC}"
        done
    else
        echo -e "  ${YELLOW}(відсутня)${NC}"
    fi

    echo -e "\n${YELLOW}── venv ──${NC}"
    echo -e "  ${GREEN}$PROJECT_DIR/venv${NC}  (активне оточення Python)"

    echo -e "${CYAN}=======================================================${NC}\n"
}

# ─── ГОЛОВНЕ МЕНЮ ─────────────────────────────────────────────────────────────
clear
echo -e "${CYAN}=======================================================${NC}"
echo -e "${CYAN}       🤖 AI SPEECH TRANSLATOR FOR VRCHAT 🤖          ${NC}"
echo -e "${CYAN}=======================================================${NC}"
echo -e "  ${GREEN}1)${NC} ${GREEN}★ ШВИДКИЙ СТАРТ${NC} — Parakeet q8_0 + Реальний час (UA➔EN)"
echo -e "  ${GREEN}2)${NC} Швидкий старт + вибір мови"
echo -e "  ${GREEN}3)${NC} Швидкий старт з вибором параметрів"
echo -e "  ${GREEN}4)${NC} Кастомне налаштування (мови, таймінги, чутливість)"
echo -e "  ${GREEN}5)${NC} Режим розробника"
echo -e "${CYAN}=======================================================${NC}"
read -p "Введіть цифру (1/2/3/4/5): " mode

# ── Пункт 1: миттєвий старт ───────────────────────────────────────────────────
if [ "$mode" == "1" ]; then
    echo -e ""
    echo -e "${GREEN}[★ Швидкий старт]${NC} Parakeet TDT 0.6B v3 (q8_0) + Реальний час | UA ➔ EN"
    download_parakeet_model "q8_0" || exit 1
    "$PY" translate_bot.py 12.0 uk en 800 parakeet-tdt-0.6b-v3-q8_0 realtime parakeet
    exit 0
fi

if [ "$mode" == "2" ]; then
    echo -e ""
    echo -e "${GREEN}[Швидкий старт + мова]${NC} Parakeet TDT 0.6B v3 (q8_0) + Реальний час"
    read -p "Мова голосу (uk): "    quick_src_lang
    read -p "Мова перекладу (en): " quick_dest_lang
    [ -z "$quick_src_lang" ]  && quick_src_lang="uk"
    [ -z "$quick_dest_lang" ] && quick_dest_lang="en"
    download_parakeet_model "q8_0" || exit 1
    echo -e "\n${GREEN}[Старт]${NC} Реальний час | parakeet-tdt-0.6b-v3-q8_0 | ${quick_src_lang^^} ➔ ${quick_dest_lang^^}"
    "$PY" translate_bot.py 12.0 "$quick_src_lang" "$quick_dest_lang" 800 parakeet-tdt-0.6b-v3-q8_0 realtime parakeet
    exit 0
fi

if [ "$mode" == "5" ]; then
    clear
    print_project_tree
    exec bash --init-file <(echo "source '$PROJECT_DIR/venv/bin/activate'; export LD_LIBRARY_PATH='$PROJECT_DIR/whisper-cpp':\$LD_LIBRARY_PATH")
fi

# ─── ВИБІР ПРИСТРОЮ / БЕКЕНДУ ─────────────────────────────────────────────────
clear
echo -e "${CYAN}=======================================================${NC}"
echo -e "          ⚡ ОБЕРІТЬ ПРИСТРІЙ / БЕКЕНД                   "
echo -e "${CYAN}=======================================================${NC}"
echo -e "  ${GREEN}1)${NC} CPU        — faster-whisper (завжди працює)"
echo -e "  ${GREEN}2)${NC} GPU        — whisper.cpp / Vulkan (AMD, NVIDIA, Intel)"
echo -e "  ${GREEN}3)${NC} Moonshine  — українська (CPU/ONNX, дуже швидко, ~0.3-0.5с)"
echo -e "  ${GREEN}4)${NC} Parakeet   — TDT 0.6B v3 (GPU/Vulkan, мультимовний) ${GREEN}★ найстабільніший${NC}"
echo -e "${CYAN}=======================================================${NC}"
read -p "Пристрій (1-4) [2]: " device_choice

if [ "$device_choice" == "1" ]; then
    bot_device="cpu"
    device_print="${YELLOW}CPU (faster-whisper)${NC}"
elif [ "$device_choice" == "3" ]; then
    bot_device="moonshine"
    device_print="${GREEN}Moonshine (uk-base, CPU/ONNX)${NC}"
elif [ "$device_choice" == "4" ]; then
    bot_device="parakeet"
    device_print="${GREEN}Parakeet TDT 0.6B v3 (GPU/Vulkan)${NC}"
else
    WSERVER="$PROJECT_DIR/whisper-cpp/whisper-cli"
    if [ ! -f "$WSERVER" ]; then
        echo -e "${RED}[GPU] whisper-cli не знайдено.${NC}"
        read -p "Продовжити на CPU? (y/n): " fb
        [ "$fb" != "y" ] && exit 1
        bot_device="cpu"; device_print="${YELLOW}CPU (fallback)${NC}"
    else
        bot_device="gpu"
        device_print="${GREEN}GPU (whisper.cpp / Vulkan)${NC}"
    fi
fi

# ─── РЕЖИМ РОЗПІЗНАВАННЯ ──────────────────────────────────────────────────────
clear
echo -e "${CYAN}=======================================================${NC}"
echo -e "          🎤 РЕЖИМ РОЗПІЗНАВАННЯ                        "
echo -e "${CYAN}=======================================================${NC}"
echo -e "  ${GREEN}1)${NC} Рація        — переклад після паузи"
echo -e "  ${GREEN}2)${NC} Реальний час — потоковий переклад"
echo -e "${CYAN}=======================================================${NC}"
read -p "Режим (1-2) [2]: " stream_choice

if [ "$stream_choice" == "1" ]; then
    bot_mode="push_to_talk"; mode_print="Рація"
else
    bot_mode="realtime"; mode_print="Реальний час"
fi

# ─── ВИБІР МОДЕЛІ (тільки для whisper cpu/gpu; moonshine має лише 1 варіант) ──
if [ "$bot_device" == "moonshine" ]; then
    model_name="moonshine-uk-base"
    echo -e "${YELLOW}[Moonshine]${NC} Для української наразі доступний лише розмір 'base' — модель якісна й дуже швидка навіть на CPU."
elif [ "$bot_device" == "parakeet" ]; then
    clear
    echo -e "${CYAN}=======================================================${NC}"
    echo -e "          🦜 ЯКІСТЬ PARAKEET TDT 0.6B v3                 "
    echo -e "${CYAN}=======================================================${NC}"
    echo -e "  ${GREEN}1)${NC} q4_0   — 4-біт,        найшвидша,    ~400 MB"
    echo -e "  ${GREEN}2)${NC} q4_k   — 4-біт K-quant, швидка,      ~420 MB"
    echo -e "  ${GREEN}3)${NC} q8_0   — 8-біт,        баланс,       ~670 MB  ${GREEN}★ рекомендовано (як у швидкому старті)${NC}"
    echo -e "  ${GREEN}4)${NC} f16    — half precision, точна,      ~1.3 GB"
    echo -e "  ${GREEN}5)${NC} f32    — full precision,           ~2.6 GB  ${YELLOW}точність та сама, що в q8_0${NC}"
    echo -e "${CYAN}=======================================================${NC}"
    read -p "Якість (1-5) [3]: " parakeet_choice

    case "$parakeet_choice" in
        1) parakeet_variant="q4_0" ;;
        2) parakeet_variant="q4_k" ;;
        4) parakeet_variant="f16"  ;;
        5) parakeet_variant="f32"  ;;
        *) parakeet_variant="q8_0" ;;
    esac

    download_parakeet_model "$parakeet_variant" || exit 1
    model_name="parakeet-tdt-0.6b-v3-${parakeet_variant}"
else
    clear
    echo -e "${CYAN}=======================================================${NC}"
    echo -e "          🧠 МОДЕЛЬ WHISPER                              "
    echo -e "${CYAN}=======================================================${NC}"
    echo -e "  ${GREEN}1)${NC} tiny              — надшвидка,    ~75 MB"
    echo -e "  ${GREEN}2)${NC} base              — швидка,      ~145 MB"
    echo -e "  ${GREEN}3)${NC} small             — точна,       ~487 MB"
    echo -e "  ${GREEN}4)${NC} medium            — висока,      ~1.5 GB  ${GREEN}★ рекомендовано${NC}"
    echo -e "  ${GREEN}5)${NC} large-v3          — максимальна, ~3.1 GB  ${YELLOW}⚠ тільки GPU${NC}"
    echo -e "  ${GREEN}6)${NC} large-v3-turbo    — макс+швидка, ~1.6 GB  ${YELLOW}⚠ тільки GPU${NC}"
    echo -e "${CYAN}=======================================================${NC}"
    read -p "Модель (1-6) [4]: " model_choice

    if [ "$model_choice" == "5" ] || [ "$model_choice" == "6" ]; then
        if [ "$bot_device" != "gpu" ]; then
            echo -e "${RED}[!] large-v3 та large-v3-turbo тільки на GPU!${NC}"
            echo -e "${YELLOW}Перемикаємо на small для CPU...${NC}"
            model_choice="3"
        fi
    fi

    case "$model_choice" in
        1) model_name="tiny"           ;;
        2) model_name="base"           ;;
        3) model_name="small"          ;;
        5) model_name="large-v3"       ;;
        6) model_name="large-v3-turbo" ;;
        *) model_name="medium"         ;;
    esac

    if [ "$bot_device" == "gpu" ]; then
        download_model "$model_name" "$PROJECT_DIR/whisper-cpp" || exit 1
    else
        if [ "$model_name" == "medium" ]; then
            echo -e "${YELLOW}[CPU]${NC} Модель 'medium' буде завантажена автоматично при першому запуску."
        fi
    fi
fi

# ─── ЗАПУСК ───────────────────────────────────────────────────────────────────
if [ "$mode" == "4" ]; then
    read -p "Мова голосу (uk): "  src_lang
    read -p "Мова перекладу (en): " dest_lang
    if [ "$bot_mode" == "push_to_talk" ]; then
        read -p "Час відображення (сек) [12]: " delay_display
    else
        delay_display="12.0"
        echo -e "${YELLOW}[Інфо]${NC} Час відображення не застосовується в режимі 'Реальний час' (темп керується автоматично)."
    fi
    read -p "Поріг шуму [800]: " silence_thr
    [ -z "$src_lang" ]      && src_lang="uk"
    [ -z "$dest_lang" ]     && dest_lang="en"
    [ -z "$delay_display" ] && delay_display="12.0"
    [ -z "$silence_thr" ]   && silence_thr="800"
    echo -e "\n${GREEN}[Старт]${NC} ${mode_print} | ${model_name} | ${device_print}"
    "$PY" translate_bot.py "$delay_display" "$src_lang" "$dest_lang" "$silence_thr" "$model_name" "$bot_mode" "$bot_device"
else
    echo -e "\n${GREEN}[Старт]${NC} ${mode_print} | ${model_name} | ${device_print}"
    "$PY" translate_bot.py 12.0 uk en 800 "$model_name" "$bot_mode" "$bot_device"
fi
