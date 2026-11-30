pub mod afk;
pub mod heartrate;
pub mod media;
pub mod network;
pub mod stats;
pub mod status;
pub mod system_details;
pub mod time;
pub mod translator;

/// Фізичної пам'яті ОС бачить трохи менше, ніж написано на планках
/// (32 ГБ -> ~30.9 ГіБ). Округлюємо вгору до кратного 2 (для малих обсягів)
/// або 4 — це покриває і 24, і 48, і 96 ГБ, на відміну від округлення до
/// степеня двійки, яке тут було раніше.
pub fn marketing_ram_gb(raw_gb: f64) -> u64 {
    if raw_gb <= 0.0 {
        return 0;
    }
    let step = if raw_gb < 8.0 { 2.0 } else { 4.0 };
    ((raw_gb / step).ceil() * step) as u64
}

/// Приводить назву відеокарти з lspci/nvidia до людського вигляду.
///
/// lspci віддає щось на кшталт
/// «Advanced Micro Devices, Inc. [AMD/ATI] Navi 44 [Radeon RX 9060 XT]».
/// Попередня версія прибирала «AMD» окремо від «[AMD/ATI]», через що в рядку
/// лишався осиротілий «/ATI» на початку.
pub fn clean_gpu_name(name: &str) -> String {
    let mut out = name.to_string();
    // Порядок важливий: складені варіанти прибираємо до коротких.
    for junk in [
        "Advanced Micro Devices, Inc.",
        "Advanced Micro Devices",
        "NVIDIA Corporation",
        "Intel Corporation",
        "[AMD/ATI]",
        "NVIDIA",
        "GeForce",
        "AMD",
        "ATI",
    ] {
        out = out.replace(junk, " ");
    }
    out = out.replace(['[', ']'], " ");
    out.trim_matches(|c: char| c == '/' || c == ',' || c.is_whitespace())
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
}

pub trait Module: Send {
    /// Використовується UI-шаром для діагностики; поки не викликається з Rust.
    #[allow(dead_code)]
    fn name(&self) -> &str;
    #[allow(dead_code)]
    fn enabled(&self) -> bool;
    fn set_enabled(&mut self, enabled: bool);
    fn tick(&mut self) -> Option<String>;
}

#[cfg(test)]
mod tests {
    use super::marketing_ram_gb;

    #[test]
    fn gpu_name_loses_vendor_noise() {
        assert_eq!(
            super::clean_gpu_name(
                "Advanced Micro Devices, Inc. [AMD/ATI] Navi 44 [Radeon RX 9060 XT]"
            ),
            "Navi 44 Radeon RX 9060 XT"
        );
        assert_eq!(
            super::clean_gpu_name("NVIDIA Corporation GeForce RTX 4070"),
            "RTX 4070"
        );
        assert_eq!(super::clean_gpu_name("Intel Corporation UHD Graphics 770"), "UHD Graphics 770");
    }

    #[test]
    fn ram_rounds_to_real_module_sizes() {
        // ліворуч — що бачить ОС, праворуч — що написано на планках
        assert_eq!(marketing_ram_gb(30.89), 32);
        assert_eq!(marketing_ram_gb(23.4), 24);
        assert_eq!(marketing_ram_gb(15.5), 16);
        assert_eq!(marketing_ram_gb(11.6), 12);
        assert_eq!(marketing_ram_gb(7.7), 8);
        assert_eq!(marketing_ram_gb(5.8), 6);
        assert_eq!(marketing_ram_gb(47.0), 48);
        assert_eq!(marketing_ram_gb(94.0), 96);
        assert_eq!(marketing_ram_gb(0.0), 0);
    }
}
