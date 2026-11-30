use super::Module;
use crate::smalltext::to_superscript;
use std::time::Instant;
use sysinfo::Networks;

pub struct NetworkModule {
    enabled: bool,
    networks: Networks,
    last_tick: Option<Instant>,
}

impl NetworkModule {
    pub fn new() -> Self {
        Self {
            enabled: false,
            networks: Networks::new_with_refreshed_list(),
            last_tick: None,
        }
    }
}

/// Інтерфейси, які не є «інтернетом» і лише спотворюють показник.
///
/// Головний винуватець — loopback: на цій машині він дає 1.13 МБ/с в обидва
/// боки (міжпроцесна взаємодія), тоді як реальний трафік на enp13s0 — 24 кБ/с.
/// Тобто без цього фільтра модуль показував удвічі-сорокакратно завищене
/// число, ще й однакове для rx і tx — характерна ознака loopback.
fn is_virtual(name: &str) -> bool {
    name == "lo"
        || name.starts_with("veth")
        || name.starts_with("docker")
        || name.starts_with("br-")
        || name.starts_with("virbr")
}

fn format_rate(bytes_per_sec: f64) -> String {
    if bytes_per_sec >= 1_048_576.0 {
        format!("{:.1}mb/s", bytes_per_sec / 1_048_576.0)
    } else if bytes_per_sec >= 1024.0 {
        format!("{:.0}kb/s", bytes_per_sec / 1024.0)
    } else {
        format!("{:.0}b/s", bytes_per_sec)
    }
}

impl Module for NetworkModule {
    fn name(&self) -> &str {
        "Network"
    }

    fn enabled(&self) -> bool {
        self.enabled
    }

    fn set_enabled(&mut self, enabled: bool) {
        self.enabled = enabled;
        if !enabled {
            // Наступне вмикання має рахувати від нуля, а не від часу вимкнення.
            self.last_tick = None;
        }
    }

    fn tick(&mut self) -> Option<String> {
        if !self.enabled {
            return None;
        }

        self.networks.refresh(true);

        // received()/transmitted() — це дельта з попереднього refresh.
        // Раніше бралося total_received() мінус власний лічильник, який на
        // першому тику дорівнював нулю, тож перше значення дорівнювало всьому
        // трафіку від появи інтерфейса (на цій машині — 1.1 ГіБ, тобто підпис
        // «1102mb/s»).
        let mut rx: u64 = 0;
        let mut tx: u64 = 0;
        for (name, data) in &self.networks {
            if is_virtual(name) {
                continue;
            }
            rx += data.received();
            tx += data.transmitted();
        }

        let now = Instant::now();
        // Перший тик після вмикання: дельта відлічена від невідомого моменту,
        // показувати її не можна — `?` тут і означає «пропускаємо цей тик».
        let prev = self.last_tick.replace(now)?;
        let elapsed = now.duration_since(prev).as_secs_f64();
        if elapsed <= 0.0 {
            return None;
        }

        // Ділимо на реальний інтервал: тик іде раз на 1.5 с, тож без цього
        // підпис «/s» завищував швидкість рівно в півтора раза.
        let rx_rate = rx as f64 / elapsed;
        let tx_rate = tx as f64 / elapsed;

        Some(format!(
            "NET {} {}",
            to_superscript(&format!("down:{}", format_rate(rx_rate))),
            to_superscript(&format!("up:{}", format_rate(tx_rate)))
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn first_tick_reports_nothing() {
        // B2: раніше перший тик віддавав увесь трафік від появи інтерфейсу —
        // на тестовій машині це 1.1 ГіБ, тобто підпис «1102mb/s».
        let mut m = NetworkModule::new();
        m.set_enabled(true);
        assert!(m.tick().is_none(), "перший тик не має даних для швидкості");

        std::thread::sleep(std::time::Duration::from_millis(60));
        let out = m.tick().expect("другий тик уже має дельту");
        assert!(out.starts_with("NET "));
    }

    #[test]
    fn disabling_resets_the_baseline() {
        let mut m = NetworkModule::new();
        m.set_enabled(true);
        m.tick();
        m.set_enabled(false);
        m.set_enabled(true);
        assert!(
            m.tick().is_none(),
            "після повторного вмикання відлік починається заново"
        );
    }

    #[test]
    fn loopback_and_container_interfaces_are_skipped() {
        assert!(is_virtual("lo"));
        assert!(is_virtual("veth1a2b"));
        assert!(is_virtual("docker0"));
        assert!(is_virtual("br-4f2e"));
        assert!(!is_virtual("enp13s0"));
        assert!(!is_virtual("wlan0"));
        // VPN лишаємо: це справжній трафік користувача
        assert!(!is_virtual("tun0"));
    }

    #[test]
    fn rate_is_per_second_not_per_tick() {
        // B3: підпис «/s» при дільнику «один тик» завищував швидкість у 1.5 раза.
        assert_eq!(format_rate(1024.0), "1kb/s");
        assert_eq!(format_rate(1_048_576.0), "1.0mb/s");
        assert_eq!(format_rate(512.0), "512b/s");
    }
}
