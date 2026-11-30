use super::Module;
use std::time::{Duration, Instant};

pub struct AfkModule {
    enabled: bool,
    timeout: Duration,
    last_activity: Instant,
    afk_text: String,
    is_afk: bool,
}

impl AfkModule {
    pub fn new() -> Self {
        Self {
            enabled: false,
            timeout: Duration::from_secs(300),
            last_activity: Instant::now(),
            afk_text: "AFK".to_string(),
            is_afk: false,
        }
    }

    pub fn set_timeout_secs(&mut self, secs: u64) {
        self.timeout = Duration::from_secs(secs);
    }

    pub fn set_afk_text(&mut self, text: String) {
        self.afk_text = text;
    }

    /// Відмітка активності. Раніше цей метод не викликався ніде (компілятор
    /// прямо казав `method poke is never used`), тому лічильник стартував
    /// один раз у new() і через timeout секунд AFK вмикався НАЗАВЖДИ —
    /// зняти його було нічим.
    pub fn poke(&mut self) {
        self.last_activity = Instant::now();
        self.is_afk = false;
    }

    #[allow(dead_code)]
    pub fn is_afk(&self) -> bool {
        self.is_afk
    }

    /// Скільки секунд лишилось до AFK (0 — уже AFK). Для індикатора в UI.
    #[allow(dead_code)]
    pub fn seconds_until_afk(&self) -> u64 {
        self.timeout
            .checked_sub(self.last_activity.elapsed())
            .map(|d| d.as_secs())
            .unwrap_or(0)
    }
}

impl Module for AfkModule {
    fn name(&self) -> &str {
        "AFK"
    }

    fn enabled(&self) -> bool {
        self.enabled
    }

    fn set_enabled(&mut self, enabled: bool) {
        // Вмикання модуля — не привід одразу вважати людину відсутньою:
        // відлік має початися з цієї миті.
        if enabled && !self.enabled {
            self.poke();
        }
        self.enabled = enabled;
    }

    fn tick(&mut self) -> Option<String> {
        if !self.enabled {
            return None;
        }

        if self.last_activity.elapsed() >= self.timeout {
            self.is_afk = true;
            Some(self.afk_text.clone())
        } else {
            self.is_afk = false;
            None
        }
    }
}
