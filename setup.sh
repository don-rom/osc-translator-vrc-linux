#!/bin/bash
# Одноразове встановлення VRC-Translator:
#   1) Python venv із залежностями (requirements.txt);
#   2) whisper.cpp з Vulkan + наш parakeet-serve (тека parakeet-serve/).
# Моделі тут не качаються — start.sh завантажує потрібну при першому запуску.
#
#   ./setup.sh            — усе
#   ./setup.sh python     — лише venv
#   ./setup.sh native     — лише whisper.cpp / parakeet-serve
#   GGML_VULKAN=OFF ./setup.sh native   — зібрати без GPU (лише CPU)
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

# Перевірений коміт whisper.cpp (у ньому вже є Parakeet).
WHISPER_CPP_REPO="https://github.com/ggml-org/whisper.cpp.git"
WHISPER_CPP_COMMIT="6fc7c33b4c3a2cec83e4b65abd5e96a890480375"
# Python 3.12: системний, або той, що встановив uv (`uv python install 3.12`).
if [ -z "${PYTHON:-}" ]; then
    if command -v python3.12 >/dev/null; then
        PYTHON=python3.12
    elif command -v uv >/dev/null && uv python find 3.12 >/dev/null 2>&1; then
        PYTHON="$(uv python find 3.12)"
    else
        PYTHON=python3.12
    fi
fi
GGML_VULKAN="${GGML_VULKAN:-ON}"
JOBS="${JOBS:-$(nproc)}"

step() { echo -e "\033[0;36m==>\033[0m $*"; }
die()  { echo -e "\033[0;31m[Помилка]\033[0m $*" >&2; exit 1; }

setup_python() {
    command -v "$PYTHON" >/dev/null || die "Python 3.12 не знайдено. Найпростіше: встановити uv (https://docs.astral.sh/uv/) і виконати 'uv python install 3.12', потім знову ./setup.sh. Або вказати свій: PYTHON=/шлях/до/python3.12 ./setup.sh"
    if [ ! -x venv/bin/python ]; then
        step "Створюю venv ($PYTHON)"
        "$PYTHON" -m venv venv
    fi
    step "Встановлюю Python-залежності"
    venv/bin/python -m pip install --upgrade pip
    venv/bin/python -m pip install -r requirements.txt
}

setup_native() {
    for t in git cmake c++ make; do
        command -v "$t" >/dev/null || die "потрібен '$t'"
    done
    if [ "$GGML_VULKAN" = "ON" ] && ! command -v glslc >/dev/null; then
        die "для Vulkan потрібен glslc (Arch: shaderc vulkan-headers; Debian/Ubuntu: glslc libvulkan-dev). Або GGML_VULKAN=OFF."
    fi

    if [ ! -d whisper-cpp-src/.git ]; then
        step "Клоную whisper.cpp"
        git clone "$WHISPER_CPP_REPO" whisper-cpp-src
    fi
    step "whisper.cpp → ${WHISPER_CPP_COMMIT:0:8}"
    git -C whisper-cpp-src fetch --quiet origin "$WHISPER_CPP_COMMIT" || true
    git -C whisper-cpp-src checkout --quiet "$WHISPER_CPP_COMMIT"

    step "Додаю parakeet-serve"
    mkdir -p whisper-cpp-src/examples/parakeet-serve
    cp parakeet-serve/parakeet-serve.cpp parakeet-serve/CMakeLists.txt \
       whisper-cpp-src/examples/parakeet-serve/
    if ! grep -q 'add_subdirectory(parakeet-serve)' whisper-cpp-src/examples/CMakeLists.txt; then
        sed -i 's|^\( *\)add_subdirectory(parakeet-cli)|&\n\1add_subdirectory(parakeet-serve)|' \
            whisper-cpp-src/examples/CMakeLists.txt
        grep -q 'add_subdirectory(parakeet-serve)' whisper-cpp-src/examples/CMakeLists.txt \
            || die "не вдалось підключити parakeet-serve до examples/CMakeLists.txt"
    fi

    step "Збираю (Vulkan=$GGML_VULKAN, -j$JOBS) — це кілька хвилин"
    cmake -S whisper-cpp-src -B whisper-cpp-src/build \
        -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
        -DGGML_VULKAN="$GGML_VULKAN" -DWHISPER_SDL2=OFF
    cmake --build whisper-cpp-src/build -j"$JOBS" \
        --target whisper-cli whisper-server parakeet-cli parakeet-serve

    # Бот шукає whisper-cli / whisper-server у whisper-cpp/ (там же лежать
    # моделі whisper), а parakeet-serve — у whisper-cpp-src/build/bin/.
    mkdir -p whisper-cpp
    cp whisper-cpp-src/build/bin/whisper-cli whisper-cpp-src/build/bin/whisper-server whisper-cpp/
    step "Готово: $(ls whisper-cpp-src/build/bin/parakeet-serve)"
}

case "${1:-all}" in
    python) setup_python ;;
    native) setup_native ;;
    all)    setup_python; setup_native ;;
    *)      die "невідомий аргумент: $1 (python | native | all)" ;;
esac

step "Усе готово. Запуск: ./start.sh"
