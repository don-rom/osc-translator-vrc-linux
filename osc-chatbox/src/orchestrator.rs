use std::time::{Duration, Instant};

use crate::modules::afk::AfkModule;
use crate::modules::heartrate::HeartrateModule;
use crate::modules::media::MediaModule;
use crate::modules::network::NetworkModule;
use crate::modules::stats::StatsModule;
use crate::modules::status::StatusModule;
use crate::modules::system_details::SystemDetailsModule;
use crate::modules::time::TimeModule;
use crate::modules::translator::TranslatorModule;
use crate::modules::Module;
use crate::osc::OscClient;

const CHAT_MESSAGE_DURATION: Duration = Duration::from_secs(20);

/// Одне повідомлення від користувача: текст, коли надіслане і чи вже
/// програвався звук сповіщення.
struct PendingChat {
    text: String,
    sent_at: Instant,
    sound_played: bool,
}

pub struct Orchestrator {
    osc: OscClient,
    pub status: StatusModule,
    pub time: TimeModule,
    pub stats: StatsModule,
    pub network: NetworkModule,
    pub media: MediaModule,
    pub afk: AfkModule,
    pub heartrate: HeartrateModule,
    pub system_details: SystemDetailsModule,
    pub translator: TranslatorModule,
    pending_chat_message: Option<PendingChat>,
    /// Чи стоїть зараз у чатбоксі порожньо. Треба, щоб не слати "" щотика,
    /// коли всі модулі вимкнені.
    chatbox_cleared: bool,
}

impl Orchestrator {
    pub fn new(osc_target: &str) -> Result<Self, Box<dyn std::error::Error>> {
        Ok(Self {
            osc: OscClient::new(osc_target)?,
            status: StatusModule::new(),
            time: TimeModule::new(),
            stats: StatsModule::new(),
            network: NetworkModule::new(),
            media: MediaModule::new(),
            afk: AfkModule::new(),
            heartrate: HeartrateModule::new(),
            system_details: SystemDetailsModule::new(),
            translator: TranslatorModule::new(),
            pending_chat_message: None,
            chatbox_cleared: true,
        })
    }

    pub fn target(&self) -> String {
        self.osc.target().to_string()
    }

    pub fn set_chat_message(&mut self, text: String) {
        self.pending_chat_message = Some(PendingChat {
            text,
            sent_at: Instant::now(),
            sound_played: false,
        });
        // Ручне повідомлення — однозначний доказ, що людина за клавіатурою.
        self.afk.poke();
    }

    pub fn send_typing(&mut self, typing: bool) -> Result<(), Box<dyn std::error::Error>> {
        if typing {
            self.afk.poke();
        }
        self.osc.send_typing_indicator(typing)
    }

    /// Прибрати чатбокс і зняти індикатор набору — при зупинці.
    pub fn shutdown(&mut self) -> Result<(), Box<dyn std::error::Error>> {
        // Дочірній процес перекладача тримає модель у VRAM — гасимо явно.
        self.translator.set_enabled(false);
        self.translator.sync_process();
        let _ = self.osc.send_typing_indicator(false);
        self.pending_chat_message = None;
        self.chatbox_cleared = true;
        self.osc.clear_chatbox()
    }

    pub fn tick(&mut self) -> Result<(), Box<dyn std::error::Error>> {
        if let Some(pending) = &self.pending_chat_message {
            if pending.sent_at.elapsed() >= CHAT_MESSAGE_DURATION {
                self.pending_chat_message = None;
            }
        }

        // Перекладач працює ЕКСКЛЮЗИВНО: у чатбоксі 144 символи, і мішати
        // живий переклад зі статистикою означає різати і те, й інше. Решта
        // модулів при цьому не втрачає налаштувань — просто мовчить.
        let module_line = if self.translator.enabled() {
            self.translator.tick().unwrap_or_default()
        } else {
            let modules: Vec<&mut dyn Module> = vec![
                &mut self.status,
                &mut self.time,
                &mut self.stats,
                &mut self.network,
                &mut self.media,
                &mut self.heartrate,
                &mut self.system_details,
                &mut self.afk,
            ];
            let parts: Vec<String> = modules.into_iter().filter_map(|m| m.tick()).collect();
            parts.join("\n")
        };

        // Звук сповіщення програємо РІВНО один раз на повідомлення. Раніше тут
        // стояло `pending.is_some()`, а тик іде щополтори секунди протягом
        // двадцяти — тобто на одне повідомлення VRChat дзвенів разів тринадцять.
        let mut play_sound = false;
        let combined = match &mut self.pending_chat_message {
            Some(pending) => {
                play_sound = !pending.sound_played;
                pending.sound_played = true;
                if module_line.is_empty() {
                    pending.text.clone()
                } else {
                    format!("{}\n{}", pending.text, module_line)
                }
            }
            None if !module_line.is_empty() => module_line,
            None => {
                // Нічого показувати. Один раз прибираємо чатбокс, інакше над
                // аватаром назавжди зависає останній рядок.
                if !self.chatbox_cleared {
                    self.chatbox_cleared = true;
                    return self.osc.clear_chatbox();
                }
                return Ok(());
            }
        };

        self.chatbox_cleared = false;
        self.osc.send_chatbox_message(&combined, true, play_sound)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::modules::Module;
    use rosc::{OscPacket, OscType};
    use std::net::UdpSocket;

    /// Приймач на випадковому порту + оркестратор, що шле саме туди.
    fn rig() -> (UdpSocket, Orchestrator) {
        let sock = UdpSocket::bind("127.0.0.1:0").unwrap();
        sock.set_read_timeout(Some(Duration::from_millis(400)))
            .unwrap();
        let addr = sock.local_addr().unwrap().to_string();
        let orch = Orchestrator::new(&addr).unwrap();
        (sock, orch)
    }

    /// Наступний /chatbox/input: (текст, play_sound). None — нічого не прийшло.
    fn recv_chatbox(sock: &UdpSocket) -> Option<(String, bool)> {
        let mut buf = [0u8; 4096];
        let (n, _) = sock.recv_from(&mut buf).ok()?;
        match rosc::decoder::decode_udp(&buf[..n]).ok()?.1 {
            OscPacket::Message(m) if m.addr == "/chatbox/input" => {
                let text = match &m.args[0] {
                    OscType::String(s) => s.clone(),
                    _ => return None,
                };
                let sound = matches!(m.args[2], OscType::Bool(true));
                Some((text, sound))
            }
            _ => None,
        }
    }

    #[test]
    fn bad_address_is_rejected_at_start() {
        // B7: раніше помилкова адреса давала «успішний» старт і мовчазні збої.
        assert!(Orchestrator::new("не-адреса").is_err());
        assert!(Orchestrator::new("127.0.0.1:9000").is_ok());
    }

    #[test]
    fn notification_sound_plays_exactly_once() {
        // B1: тик іде щополтори секунди, повідомлення живе двадцять — раніше
        // звук програвався на кожному тику.
        let (sock, mut orch) = rig();
        orch.set_chat_message("привіт".to_string());

        let mut sounds = Vec::new();
        for _ in 0..3 {
            orch.tick().unwrap();
            let (text, sound) = recv_chatbox(&sock).expect("пакет мав прийти");
            assert!(text.starts_with("привіт"));
            sounds.push(sound);
        }
        assert_eq!(sounds, vec![true, false, false]);
    }

    #[test]
    fn chatbox_is_cleared_once_when_nothing_to_show() {
        // B8: раніше при вимкненні всіх модулів над аватаром назавжди
        // лишався останній рядок.
        let (sock, mut orch) = rig();
        orch.status.set_enabled(true);
        orch.status.set_line(0, "рядок".to_string());
        orch.tick().unwrap();
        assert_eq!(recv_chatbox(&sock).unwrap().0.trim_end_matches(|c: char| c.is_control()), "рядок");

        orch.status.set_enabled(false);
        orch.tick().unwrap();
        assert_eq!(recv_chatbox(&sock).unwrap().0, "", "має прийти порожній рядок");

        // а далі — тиша, а не порожній пакет щотика
        orch.tick().unwrap();
        assert!(recv_chatbox(&sock).is_none(), "чистити двічі не треба");
    }

    #[test]
    fn shutdown_clears_chatbox() {
        // B8: кнопка Stop також має прибирати текст.
        let (sock, mut orch) = rig();
        orch.status.set_enabled(true);
        orch.status.set_line(0, "рядок".to_string());
        orch.tick().unwrap();
        recv_chatbox(&sock).unwrap();

        orch.shutdown().unwrap();
        // перший пакет — /chatbox/typing(false), другий — порожній чатбокс
        let mut cleared = false;
        for _ in 0..2 {
            if let Some((text, _)) = recv_chatbox(&sock) {
                if text.is_empty() {
                    cleared = true;
                }
            }
        }
        assert!(cleared, "shutdown має надіслати порожній чатбокс");
    }

    #[test]
    fn typing_and_messages_reset_afk_timer() {
        // B4: раніше poke() не викликався ніде, тож AFK не знімався ніколи.
        let (_sock, mut orch) = rig();
        orch.afk.set_enabled(true);
        orch.afk.set_timeout_secs(0);
        assert!(orch.afk.tick().is_some(), "з нульовим таймаутом одразу AFK");

        orch.afk.set_timeout_secs(600);
        orch.set_chat_message("я тут".to_string());
        assert!(orch.afk.tick().is_none(), "повідомлення мало зняти AFK");
    }
}
