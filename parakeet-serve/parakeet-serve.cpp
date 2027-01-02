// parakeet-serve: довгоживучий процес — модель завантажується ОДИН РАЗ,
// потім у циклі читає шляхи до WAV-файлів зі stdin (по одному на рядок)
// і друкує розпізнаний текст у stdout, завершуючи кожну відповідь
// службовим маркером "###END###" на окремому рядку.
//
// Протокол:
//   stdin  -> шлях до WAV-файлу (один рядок)
//   stdout -> розпізнаний текст (може містити кілька рядків), потім "###END###"
//   Порожній шлях або "###QUIT###" -> завершити процес.

#include "parakeet.h"
#include "common-whisper.h"

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>
#include <iostream>

static void cb_log_disable(enum ggml_log_level, const char *, void *) {}

static bool has_text(struct parakeet_context * pctx) {
    for (int i = 0; i < parakeet_full_n_segments(pctx); ++i) {
        const char * text = parakeet_full_get_segment_text(pctx, i);
        if (text != nullptr && text[strspn(text, " .,!?")] != '\0') {
            return true;
        }
    }
    return false;
}

int main(int argc, char ** argv) {
    ggml_backend_load_all();

    std::string model_path = "models/ggml-parakeet-tdt-0.6b-v3.bin";
    int32_t n_threads = std::min(4, (int32_t) std::thread::hardware_concurrency());
    bool use_gpu = true;
    int32_t gpu_device = 0;

    for (int i = 1; i < argc; i++) {
        std::string arg = argv[i];
        if ((arg == "-m" || arg == "--model") && i + 1 < argc) {
            model_path = argv[++i];
        } else if ((arg == "-t" || arg == "--threads") && i + 1 < argc) {
            n_threads = std::stoi(argv[++i]);
        } else if (arg == "-ng" || arg == "--no-gpu") {
            use_gpu = false;
        } else if ((arg == "-dev" || arg == "--device") && i + 1 < argc) {
            gpu_device = std::stoi(argv[++i]);
        }
    }

    // Прибираємо весь "шумний" лог у stderr, щоб не заважав парсингу в Python
    parakeet_log_set(cb_log_disable, NULL);

    struct parakeet_context_params ctx_params = parakeet_context_default_params();
    ctx_params.use_gpu    = use_gpu;
    ctx_params.gpu_device = gpu_device;

    fprintf(stderr, "[parakeet-serve] Loading model from: %s\n", model_path.c_str());

    struct parakeet_context * pctx = parakeet_init_from_file_with_params(model_path.c_str(), ctx_params);
    if (pctx == nullptr) {
        fprintf(stderr, "[parakeet-serve] error: failed to load model from '%s'\n", model_path.c_str());
        return 1;
    }

    fprintf(stderr, "[parakeet-serve] Model loaded. Ready.\n");
    fflush(stderr);
    printf("READY\n");
    fflush(stdout);

    std::string line;
    while (std::getline(std::cin, line)) {
        if (line.empty() || line == "###QUIT###") {
            break;
        }

        std::vector<float> pcmf32;
        std::vector<std::vector<float>> pcmf32s;

        if (!read_audio_data(line.c_str(), pcmf32, pcmf32s, false) || pcmf32.empty()) {
            fprintf(stderr, "[parakeet-serve] error: failed to read '%s'\n", line.c_str());
            printf("###END###\n");
            fflush(stdout);
            continue;
        }

        struct parakeet_full_params full_params = parakeet_full_default_params(PARAKEET_SAMPLING_GREEDY);
        full_params.n_threads = n_threads;
        // Без token_callback — забираємо готовий текст із сегментів після parakeet_full,
        // так простіше і надійніше парсити в Python, ніж стрім токенів у stdout.

        int ret = parakeet_full(pctx, full_params, pcmf32.data(), pcmf32.size());
        // Зі зсувом проти латиниці (latin-bias.patch) коротка англійська фраза
        // інколи зникає зовсім. Тоді краще те, що модель чує без зсуву.
        const char * bias = getenv("PARAKEET_LATIN_BIAS");
        if (ret == 0 && bias != nullptr && !has_text(pctx)) {
            const std::string saved = bias;
            unsetenv("PARAKEET_LATIN_BIAS");
            ret = parakeet_full(pctx, full_params, pcmf32.data(), pcmf32.size());
            setenv("PARAKEET_LATIN_BIAS", saved.c_str(), 1);
        }
        if (ret != 0) {
            fprintf(stderr, "[parakeet-serve] error: failed to process '%s'\n", line.c_str());
            printf("###END###\n");
            fflush(stdout);
            continue;
        }

        const int n_segments = parakeet_full_n_segments(pctx);
        for (int i = 0; i < n_segments; ++i) {
            const char * text = parakeet_full_get_segment_text(pctx, i);
            if (text != nullptr) {
                printf("%s\n", text);
            }
        }
        printf("###END###\n");
        fflush(stdout);
    }

    parakeet_free(pctx);
    fprintf(stderr, "[parakeet-serve] Shutting down.\n");
    return 0;
}
