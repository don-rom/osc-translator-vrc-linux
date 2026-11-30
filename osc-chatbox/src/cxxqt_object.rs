#[cxx_qt::bridge]
pub mod qobject {
    unsafe extern "C++" {
        include!("cxx-qt-lib/qstring.h");
        type QString = cxx_qt_lib::QString;
    }

    extern "RustQt" {
        #[qobject]
        #[qml_element]
        #[qproperty(QString, osc_address)]
        #[qproperty(bool, status_enabled)]
        #[qproperty(QString, status_line1)]
        #[qproperty(QString, status_line2)]
        #[qproperty(QString, status_line3)]
        #[qproperty(QString, status_line4)]
        #[qproperty(QString, status_line5)]
        #[qproperty(QString, status_line6)]
        #[qproperty(bool, time_enabled)]
        #[qproperty(QString, time_format)]
        #[qproperty(bool, stats_enabled)]
        #[qproperty(bool, stats_show_cpu)]
        #[qproperty(bool, stats_show_ram)]
        #[qproperty(bool, stats_show_temps)]
        #[qproperty(bool, stats_show_specs)]
        #[qproperty(bool, stats_specs_auto)]
        #[qproperty(QString, stats_specs_manual)]
        #[qproperty(QString, stats_specs_detected)]
        #[qproperty(i32, stats_specs_interval_secs)]
        #[qproperty(i32, stats_specs_duration_secs)]
        #[qproperty(QString, stats_cpu_temp_hwmon)]
        #[qproperty(QString, stats_gpu_temp_hwmon)]
        #[qproperty(QString, stats_fan_hwmon)]
        #[qproperty(QString, stats_gpu_card)]
        #[qproperty(f64, stats_gpu_vram_total_gb)]
        #[qproperty(f64, stats_ram_total_gb)]
        #[qproperty(QString, stats_hwmon_list)]
        #[qproperty(QString, stats_gpu_card_list)]
        #[qproperty(bool, network_enabled)]
        #[qproperty(bool, media_enabled)]
        #[qproperty(bool, afk_enabled)]
        #[qproperty(i32, afk_timeout_secs)]
        #[qproperty(QString, afk_text)]
        #[qproperty(bool, system_details_enabled)]
        #[qproperty(bool, heartrate_enabled)]
        #[qproperty(QString, heartrate_token)]
        #[qproperty(bool, translator_enabled)]
        #[qproperty(QString, translator_project_dir)]
        #[qproperty(QString, translator_src_lang)]
        #[qproperty(QString, translator_dest_lang)]
        #[qproperty(QString, translator_device)]
        #[qproperty(QString, translator_model)]
        #[qproperty(QString, translator_mode)]
        #[qproperty(i32, translator_threshold)]
        #[qproperty(bool, translator_show_original)]
        #[qproperty(bool, translator_show_lang_tag)]
        #[qproperty(QString, translator_status)]
        #[qproperty(QString, translator_preview)]
        #[qproperty(QString, translator_log)]
        #[qproperty(QString, last_output)]
        #[qproperty(bool, running)]
        #[namespace = "osc_chatbox"]
        type ChatboxController = super::ChatboxControllerRust;

        #[qinvokable]
        fn start(self: Pin<&mut Self>);

        #[qinvokable]
        fn stop(self: Pin<&mut Self>);

        #[qinvokable]
        #[cxx_name = "sendMessage"]
        fn send_message(self: Pin<&mut Self>, text: &QString);

        #[qinvokable]
        #[cxx_name = "setTyping"]
        fn set_typing(self: Pin<&mut Self>, typing: bool);

        #[qinvokable]
        fn tick(self: Pin<&mut Self>);

        #[qinvokable]
        #[cxx_name = "pokeActivity"]
        fn poke_activity(self: Pin<&mut Self>);

        #[qinvokable]
        #[cxx_name = "applySettings"]
        fn apply_settings(self: Pin<&mut Self>);

        #[qinvokable]
        #[cxx_name = "refreshHwOptions"]
        fn refresh_hw_options(self: Pin<&mut Self>);

        #[qinvokable]
        #[cxx_name = "detectSpecs"]
        fn detect_specs(self: Pin<&mut Self>);

        /// Перевірити теку VRC-Translator, не запускаючи процес.
        #[qinvokable]
        #[cxx_name = "checkTranslatorDir"]
        fn check_translator_dir(self: Pin<&mut Self>);
    }
}

use core::pin::Pin;
use cxx_qt::CxxQtType;
use cxx_qt_lib::QString;

use crate::modules::translator::{TranslatorConfig, TranslatorModule};
use crate::modules::Module;
use crate::orchestrator::Orchestrator;

/// Типове розташування VRC-Translator поруч із цим проєктом.
fn default_translator_dir() -> String {
    if let Ok(exe) = std::env::current_exe() {
        // .../<щось>/VRC-Translator поруч із текою проєкту osc-chatbox
        for base in exe.ancestors().skip(1) {
            let candidate = base.join("VRC-Translator");
            if candidate.join("translate_bot.py").is_file() {
                return candidate.display().to_string();
            }
        }
    }
    // Інакше — типове місце клону репозиторію (див. README).
    let home = std::env::var("HOME").unwrap_or_default();
    format!("{home}/osc-translator-vrc-linux/VRC-Translator")
}

pub struct ChatboxControllerRust {
    osc_address: QString,
    status_enabled: bool,
    status_line1: QString,
    status_line2: QString,
    status_line3: QString,
    status_line4: QString,
    status_line5: QString,
    status_line6: QString,
    time_enabled: bool,
    time_format: QString,
    stats_enabled: bool,
    stats_show_cpu: bool,
    stats_show_ram: bool,
    stats_show_temps: bool,
    stats_show_specs: bool,
    stats_specs_auto: bool,
    stats_specs_manual: QString,
    stats_specs_detected: QString,
    stats_specs_interval_secs: i32,
    stats_specs_duration_secs: i32,
    stats_cpu_temp_hwmon: QString,
    stats_gpu_temp_hwmon: QString,
    stats_fan_hwmon: QString,
    stats_gpu_card: QString,
    stats_gpu_vram_total_gb: f64,
    stats_ram_total_gb: f64,
    stats_hwmon_list: QString,
    stats_gpu_card_list: QString,
    network_enabled: bool,
    media_enabled: bool,
    afk_enabled: bool,
    afk_timeout_secs: i32,
    afk_text: QString,
    system_details_enabled: bool,
    heartrate_enabled: bool,
    heartrate_token: QString,
    translator_enabled: bool,
    translator_project_dir: QString,
    translator_src_lang: QString,
    translator_dest_lang: QString,
    translator_device: QString,
    translator_model: QString,
    translator_mode: QString,
    translator_threshold: i32,
    translator_show_original: bool,
    translator_show_lang_tag: bool,
    translator_status: QString,
    translator_preview: QString,
    translator_log: QString,
    last_output: QString,
    running: bool,
    orchestrator: Option<Orchestrator>,
}

impl Default for ChatboxControllerRust {
    fn default() -> Self {
        Self {
            osc_address: QString::from("127.0.0.1:9000"),
            status_enabled: false,
            status_line1: QString::from(""),
            status_line2: QString::from(""),
            status_line3: QString::from(""),
            status_line4: QString::from(""),
            status_line5: QString::from(""),
            status_line6: QString::from(""),
            time_enabled: false,
            time_format: QString::from("%H:%M"),
            stats_enabled: false,
            stats_show_cpu: true,
            stats_show_ram: true,
            stats_show_temps: true,
            stats_show_specs: false,
            stats_specs_auto: true,
            stats_specs_manual: QString::from(""),
            stats_specs_detected: QString::from(""),
            stats_specs_interval_secs: 60,
            stats_specs_duration_secs: 5,
            stats_cpu_temp_hwmon: QString::from(""),
            stats_gpu_temp_hwmon: QString::from(""),
            stats_fan_hwmon: QString::from(""),
            stats_gpu_card: QString::from(""),
            stats_gpu_vram_total_gb: 0.0,
            stats_ram_total_gb: 0.0,
            stats_hwmon_list: QString::from(""),
            stats_gpu_card_list: QString::from(""),
            network_enabled: false,
            media_enabled: false,
            afk_enabled: false,
            afk_timeout_secs: 300,
            afk_text: QString::from("AFK"),
            system_details_enabled: false,
            heartrate_enabled: false,
            heartrate_token: QString::from(""),
            translator_enabled: false,
            translator_project_dir: QString::from(&default_translator_dir()),
            translator_src_lang: QString::from("uk"),
            translator_dest_lang: QString::from("en"),
            translator_device: QString::from("parakeet"),
            translator_model: QString::from("parakeet-tdt-0.6b-v3-q8_0"),
            translator_mode: QString::from("realtime"),
            translator_threshold: 800,
            translator_show_original: true,
            translator_show_lang_tag: true,
            translator_status: QString::from(""),
            translator_preview: QString::from(""),
            translator_log: QString::from(""),
            last_output: QString::from(""),
            running: false,
            orchestrator: None,
        }
    }
}

fn get_inner(pin: Pin<&mut ChatboxControllerRust>) -> &mut ChatboxControllerRust {
    unsafe { pin.get_unchecked_mut() }
}

impl qobject::ChatboxController {
    pub fn start(mut self: Pin<&mut Self>) {
        let addr = self.osc_address().to_string();
        match Orchestrator::new(&addr) {
            Ok(orch) => {
                let target = orch.target();
                let inner = get_inner(self.as_mut().rust_mut());
                inner.orchestrator = Some(orch);
                self.as_mut().set_running(true);
                self.as_mut()
                    .set_last_output(QString::from(&format!("Sending to {target}")));
                self.apply_settings();
            }
            Err(e) => {
                // Адреса тепер резолвиться в Orchestrator::new, тож сюди
                // потрапляє реальна помилка, а не мовчазний «успіх».
                self.as_mut().set_running(false);
                self.as_mut()
                    .set_last_output(QString::from(&format!("Error: {e}")));
            }
        }
    }

    pub fn stop(mut self: Pin<&mut Self>) {
        let inner = get_inner(self.as_mut().rust_mut());
        let mut msg = String::from("Stopped");
        if let Some(ref mut orch) = inner.orchestrator {
            // Прибираємо чатбокс, інакше над аватаром назавжди лишається
            // останній надісланий рядок.
            if let Err(e) = orch.shutdown() {
                msg = format!("Stopped (cleanup failed: {e})");
            }
        }
        let inner = get_inner(self.as_mut().rust_mut());
        inner.orchestrator = None;
        self.as_mut().set_running(false);
        self.as_mut().set_last_output(QString::from(&msg));
    }

    pub fn send_message(self: Pin<&mut Self>, text: &QString) {
        let text_str = text.to_string();
        let inner = get_inner(self.rust_mut());
        if let Some(ref mut orch) = inner.orchestrator {
            orch.set_chat_message(text_str);
        }
    }

    pub fn set_typing(self: Pin<&mut Self>, typing: bool) {
        let inner = get_inner(self.rust_mut());
        if let Some(ref mut orch) = inner.orchestrator {
            let _ = orch.send_typing(typing);
        }
    }

    pub fn tick(mut self: Pin<&mut Self>) {
        let inner = get_inner(self.as_mut().rust_mut());
        let result = match inner.orchestrator {
            Some(ref mut orch) => orch.tick(),
            None => return,
        };
        // Стан перекладача віддаємо в UI — інакше про смерть дочірнього
        // процесу чи не ту теку користувач не дізнається ніяк.
        if inner.translator_enabled {
            let (status, preview, log) = match inner.orchestrator {
                Some(ref orch) => (
                    orch.translator.status_text(),
                    orch.translator.preview(),
                    orch.translator.stderr_tail(),
                ),
                None => Default::default(),
            };
            if self.as_ref().translator_status().to_string() != status {
                self.as_mut().set_translator_status(QString::from(&status));
            }
            if self.as_ref().translator_preview().to_string() != preview {
                self.as_mut().set_translator_preview(QString::from(&preview));
            }
            if self.as_ref().translator_log().to_string() != log {
                self.as_mut().set_translator_log(QString::from(&log));
            }
        }
        // Раніше було `let _ = orch.tick()`: якщо відправка падала, користувач
        // цього ніде не бачив — індикатор і далі світився зеленим.
        if let Err(e) = result {
            let text = format!("Send failed: {e}");
            if self.as_ref().last_output().to_string() != text {
                self.as_mut().set_last_output(QString::from(&text));
            }
        }
    }

    /// «Я тут» — ручне скидання таймера AFK.
    pub fn poke_activity(self: Pin<&mut Self>) {
        let inner = get_inner(self.rust_mut());
        if let Some(ref mut orch) = inner.orchestrator {
            orch.afk.poke();
        }
    }

    pub fn refresh_hw_options(mut self: Pin<&mut Self>) {
        use crate::modules::stats::StatsModule;
        let hwmons = StatsModule::list_hwmons();
        let hwmon_str = hwmons.iter()
            .map(|(id, name)| format!("{}:{}", id, name))
            .collect::<Vec<_>>()
            .join(";");
        self.as_mut().set_stats_hwmon_list(QString::from(&hwmon_str));

        let cards = StatsModule::list_gpu_cards();
        self.as_mut().set_stats_gpu_card_list(QString::from(&cards.join(";")));
    }

    pub fn detect_specs(mut self: Pin<&mut Self>) {
        use crate::modules::stats::StatsModule;
        let detected = StatsModule::detect_specs();
        self.as_mut().set_stats_specs_detected(QString::from(&detected));
    }

    pub fn check_translator_dir(mut self: Pin<&mut Self>) {
        let dir = self.translator_project_dir().to_string();
        let msg = match TranslatorModule::check_project_dir(&dir) {
            Ok(()) => "тека виглядає правильно".to_string(),
            Err(e) => format!("Error: {e}"),
        };
        self.as_mut().set_translator_status(QString::from(&msg));
    }

    pub fn apply_settings(self: Pin<&mut Self>) {
        let inner = get_inner(self.rust_mut());
        let status_enabled = inner.status_enabled;
        let status_lines: [String; 6] = [
            inner.status_line1.to_string(),
            inner.status_line2.to_string(),
            inner.status_line3.to_string(),
            inner.status_line4.to_string(),
            inner.status_line5.to_string(),
            inner.status_line6.to_string(),
        ];
        let time_enabled = inner.time_enabled;
        let time_format = inner.time_format.to_string();
        let stats_enabled = inner.stats_enabled;
        let stats_show_cpu = inner.stats_show_cpu;
        let stats_show_ram = inner.stats_show_ram;
        let stats_show_temps = inner.stats_show_temps;
        let stats_show_specs = inner.stats_show_specs;
        let stats_specs_auto = inner.stats_specs_auto;
        let stats_specs_manual = inner.stats_specs_manual.to_string();
        let stats_specs_detected = inner.stats_specs_detected.to_string();
        let stats_specs_interval = inner.stats_specs_interval_secs;
        let stats_specs_duration = inner.stats_specs_duration_secs;
        let stats_cpu_temp_hwmon = inner.stats_cpu_temp_hwmon.to_string();
        let stats_gpu_temp_hwmon = inner.stats_gpu_temp_hwmon.to_string();
        let stats_fan_hwmon = inner.stats_fan_hwmon.to_string();
        let stats_gpu_card = inner.stats_gpu_card.to_string();
        let stats_gpu_vram_total_gb = inner.stats_gpu_vram_total_gb as f32;
        let stats_ram_total_gb = inner.stats_ram_total_gb as f32;
        let network_enabled = inner.network_enabled;
        let media_enabled = inner.media_enabled;
        let afk_enabled = inner.afk_enabled;
        let afk_timeout = inner.afk_timeout_secs;
        let afk_text = inner.afk_text.to_string();
        let system_details_enabled = inner.system_details_enabled;
        let heartrate_enabled = inner.heartrate_enabled;
        let heartrate_token = inner.heartrate_token.to_string();
        let tr_cfg = TranslatorConfig {
            project_dir: inner.translator_project_dir.to_string(),
            src_lang: inner.translator_src_lang.to_string(),
            dest_lang: inner.translator_dest_lang.to_string(),
            device: inner.translator_device.to_string(),
            model: inner.translator_model.to_string(),
            mode: inner.translator_mode.to_string(),
            threshold: inner.translator_threshold,
        };
        let tr_enabled = inner.translator_enabled;
        let tr_show_original = inner.translator_show_original;
        let tr_show_lang_tag = inner.translator_show_lang_tag;

        if let Some(ref mut orch) = inner.orchestrator {
            orch.status.set_enabled(status_enabled);
            for (i, line) in status_lines.iter().enumerate() {
                orch.status.set_line(i, line.clone());
            }
            orch.time.set_enabled(time_enabled);
            orch.time.set_format(time_format);
            orch.stats.set_enabled(stats_enabled);
            orch.stats.set_show_cpu(stats_show_cpu);
            orch.stats.set_show_ram(stats_show_ram);
            orch.stats.set_show_temps(stats_show_temps);
            orch.stats.set_show_specs(stats_show_specs);
            let specs_text = if stats_specs_auto { stats_specs_detected } else { stats_specs_manual };
            orch.stats.set_specs_text(specs_text);
            orch.stats.set_specs_interval_secs(stats_specs_interval.max(1) as u32);
            orch.stats.set_specs_duration_secs(stats_specs_duration.max(1) as u32);
            orch.stats.set_cpu_temp_hwmon(stats_cpu_temp_hwmon);
            orch.stats.set_gpu_temp_hwmon(stats_gpu_temp_hwmon);
            orch.stats.set_fan_hwmon(stats_fan_hwmon);
            orch.stats.set_gpu_card(stats_gpu_card);
            orch.stats.set_gpu_vram_total_gb(stats_gpu_vram_total_gb);
            orch.stats.set_ram_total_gb(stats_ram_total_gb);
            orch.network.set_enabled(network_enabled);
            orch.media.set_enabled(media_enabled);
            orch.afk.set_enabled(afk_enabled);
            orch.afk.set_timeout_secs(afk_timeout as u64);
            orch.afk.set_afk_text(afk_text);
            orch.system_details.set_enabled(system_details_enabled);
            orch.heartrate.set_enabled(heartrate_enabled);
            orch.heartrate.set_token(heartrate_token);

            orch.translator.set_enabled(tr_enabled);
            orch.translator.set_config(tr_cfg);
            orch.translator.set_show_original(tr_show_original);
            orch.translator.set_show_lang_tag(tr_show_lang_tag);
            // Запуск/зупинка/перезапуск дочірнього процесу — тут, бо саме сюди
            // стікаються всі зміни налаштувань. Метод ідемпотентний.
            orch.translator.sync_process();
        }
    }
}
