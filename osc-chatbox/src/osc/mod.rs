use rosc::encoder;
use rosc::{OscMessage, OscPacket, OscType};
use std::io;
use std::net::{SocketAddr, ToSocketAddrs, UdpSocket};

/// Ліміт чатбоксу VRChat. Два останні символи резервуємо під службовий
/// суфікс, тому корисного тексту — 142.
pub const CHATBOX_LIMIT: usize = 144;
const TEXT_LIMIT: usize = CHATBOX_LIMIT - 2;

pub struct OscClient {
    socket: UdpSocket,
    target: SocketAddr,
}

impl OscClient {
    /// Адреса резолвиться ОДИН раз, тут. Раніше рядок передавався у send_to на
    /// кожен пакет: помилковий адрес не заважав "успішному" старту, кнопка
    /// показувала «Connected», а кожна відправка мовчки падала.
    pub fn new(target_addr: &str) -> Result<Self, io::Error> {
        let target = target_addr
            .to_socket_addrs()
            .map_err(|e| {
                io::Error::new(
                    e.kind(),
                    format!("не вдалось розібрати адресу '{target_addr}': {e}"),
                )
            })?
            .next()
            .ok_or_else(|| {
                io::Error::new(
                    io::ErrorKind::InvalidInput,
                    format!("адреса '{target_addr}' не має жодного endpoint"),
                )
            })?;

        let socket = UdpSocket::bind("0.0.0.0:0")?;
        Ok(Self { socket, target })
    }

    pub fn target(&self) -> SocketAddr {
        self.target
    }

    pub fn send_chatbox_message(
        &self,
        text: &str,
        send_immediately: bool,
        play_sound: bool,
    ) -> Result<(), Box<dyn std::error::Error>> {
        let mut truncated: String = text.chars().take(TEXT_LIMIT).collect();
        truncated.push_str("\u{0003}\u{001F}");
        self.send(OscMessage {
            addr: "/chatbox/input".to_string(),
            args: vec![
                OscType::String(truncated),
                OscType::Bool(send_immediately),
                OscType::Bool(play_sound),
            ],
        })
    }

    /// Порожній рядок прибирає чатбокс із-над аватара.
    pub fn clear_chatbox(&self) -> Result<(), Box<dyn std::error::Error>> {
        self.send(OscMessage {
            addr: "/chatbox/input".to_string(),
            args: vec![
                OscType::String(String::new()),
                OscType::Bool(true),
                OscType::Bool(false),
            ],
        })
    }

    pub fn send_typing_indicator(&self, is_typing: bool) -> Result<(), Box<dyn std::error::Error>> {
        self.send(OscMessage {
            addr: "/chatbox/typing".to_string(),
            args: vec![OscType::Bool(is_typing)],
        })
    }

    fn send(&self, msg: OscMessage) -> Result<(), Box<dyn std::error::Error>> {
        let buf = encoder::encode(&OscPacket::Message(msg))?;
        self.socket.send_to(&buf, self.target)?;
        Ok(())
    }
}
