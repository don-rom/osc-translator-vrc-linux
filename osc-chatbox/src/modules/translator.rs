use super::Module;
use std::io::{BufRead, BufReader};
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// Скільки тримати останній рядок, якщо дочірній процес замовк (наприклад
/// завис або його вбили). Штатно рядок прибирає команда "clear" від бота.
const LINE_TTL: Duration = Duration::from_secs(12);
/// Скільки рядків stderr тримати для показу помилки в UI.
const STDERR_KEEP: usize = 12;

#[derive(Clone, Default, PartialEq)]
pub struct TranslatorConfig {
    pub project_dir: String,
    pub src_lang: String,
    pub dest_lang: String,
    pub device: String,
    pub model: String,
    pub mode: String,
    pub threshold: i32,
}

#[derive(Default)]
struct Shared {
    /// (переклад, оригінал, коли отримано)
    line: Option<(String, String, Instant)>,
    backend: String,
    mic_live: bool,
    stderr_tail: Vec<String>,
    exited: Option<String>,
}

pub struct TranslatorModule {
    enabled: bool,
    show_original: bool,
    show_lang_tag: bool,
    cfg: TranslatorConfig,
    /// Конфіг, з яким реально запущено дитину. Якщо відрізняється — перезапуск.
    running_cfg: Option<TranslatorConfig>,
    child: Option<Child>,
    shared: Arc<Mutex<Shared>>,
    last_error: String,
}

impl TranslatorModule {
    pub fn new() -> Self {
        Self {
            enabled: false,
            show_original: true,
            show_lang_tag: true,
            cfg: TranslatorConfig::default(),
            running_cfg: None,
            child: None,
            shared: Arc::new(Mutex::new(Shared::default())),
            last_error: String::new(),
        }
    }

    pub fn set_config(&mut self, cfg: TranslatorConfig) {
        self.cfg = cfg;
    }

    pub fn set_show_original(&mut self, v: bool) {
        self.show_original = v;
    }

    pub fn set_show_lang_tag(&mut self, v: bool) {
        self.show_lang_tag = v;
    }

    fn python(dir: &str) -> PathBuf {
        Path::new(dir).join("venv/bin/python")
    }

    fn script(dir: &str) -> PathBuf {
        Path::new(dir).join("translate_bot.py")
    }

    /// Чи схожа тека на робочу копію VRC-Translator.
    pub fn check_project_dir(dir: &str) -> Result<(), String> {
        if dir.trim().is_empty() {
            return Err("не вказано теку VRC-Translator".to_string());
        }
        let py = Self::python(dir);
        let sc = Self::script(dir);
        if !sc.is_file() {
            return Err(format!("не знайдено {}", sc.display()));
        }
        if !py.is_file() {
            return Err(format!("не знайдено інтерпретатор {}", py.display()));
        }
        Ok(())
    }

    /// Рядок стану для UI.
    pub fn status_text(&self) -> String {
        if !self.enabled {
            return "вимкнено".to_string();
        }
        if !self.last_error.is_empty() {
            return self.last_error.clone();
        }
        let sh = match self.shared.lock() {
            Ok(sh) => sh,
            Err(_) => return "стан недоступний".to_string(),
        };
        if let Some(ref why) = sh.exited {
            return format!("процес завершився: {why}");
        }
        if self.child.is_none() {
            return "не запущено".to_string();
        }
        if sh.backend.is_empty() {
            return "завантаження моделі...".to_string();
        }
        let mic = if sh.mic_live {
            "мікрофон увімкнено"
        } else {
            "мікрофон вимкнено — перемкни в грі (V)"
        };
        format!("{} · {}", sh.backend, mic)
    }

    /// Останній розпізнаний рядок — для попереднього перегляду в UI.
    pub fn preview(&self) -> String {
        self.shared
            .lock()
            .ok()
            .and_then(|sh| sh.line.as_ref().map(|(tr, src, _)| format!("{tr}\n{src}")))
            .unwrap_or_default()
    }

    pub fn stderr_tail(&self) -> String {
        self.shared
            .lock()
            .map(|sh| sh.stderr_tail.join("\n"))
            .unwrap_or_default()
    }

    /// Запускає або перезапускає дочірній процес відповідно до конфігурації.
    /// Викликати з apply_settings — метод ідемпотентний і дешевий.
    pub fn sync_process(&mut self) {
        let want = self.enabled;
        let cfg_changed = self.running_cfg.as_ref() != Some(&self.cfg);

        if !want {
            self.stop_child();
            return;
        }
        if self.child.is_some() && !cfg_changed {
            return; // уже працює з тим самим конфігом
        }
        self.stop_child();
        if let Err(e) = self.spawn() {
            self.last_error = e;
        }
    }

    fn spawn(&mut self) -> Result<(), String> {
        Self::check_project_dir(&self.cfg.project_dir)?;
        self.last_error.clear();
        *self.shared.lock().map_err(|_| "стан заблоковано")? = Shared::default();

        let dir = self.cfg.project_dir.clone();
        let mut cmd = Command::new(Self::python(&dir));
        cmd.arg("-u") // без буферизації, інакше рядки приходять пачками
            .arg(Self::script(&dir))
            .arg("12.0")
            .arg(&self.cfg.src_lang)
            .arg(&self.cfg.dest_lang)
            .arg(self.cfg.threshold.to_string())
            .arg(&self.cfg.model)
            .arg(&self.cfg.mode)
            .arg(&self.cfg.device)
            .current_dir(&dir)
            .env("OSC_CHATBOX_PIPE", "1")
            // Бекенди parakeet/gpu тягнуть спільні бібліотеки з whisper-cpp —
            // без цього шляху дочірній процес мовчки відкотиться на CPU.
            .env(
                "LD_LIBRARY_PATH",
                format!(
                    "{}:{}",
                    Path::new(&dir).join("whisper-cpp").display(),
                    std::env::var("LD_LIBRARY_PATH").unwrap_or_default()
                ),
            )
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        unsafe {
            // Той самий урок, що й у самому боті: без PDEATHSIG дитина
            // переживає батька і далі тримає модель у відеопам'яті.
            cmd.pre_exec(|| {
                libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGTERM);
                Ok(())
            });
        }

        let mut child = cmd
            .spawn()
            .map_err(|e| format!("не вдалось запустити перекладач: {e}"))?;

        let stdout = child.stdout.take().ok_or("немає stdout у дочірнього процесу")?;
        let stderr = child.stderr.take().ok_or("немає stderr у дочірнього процесу")?;

        let shared = Arc::clone(&self.shared);
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                handle_message(&shared, &line);
            }
            if let Ok(mut sh) = shared.lock() {
                sh.exited.get_or_insert_with(|| "потік даних закрито".to_string());
            }
        });

        let shared = Arc::clone(&self.shared);
        std::thread::spawn(move || {
            // stderr читаємо обов'язково: якщо його не вичитувати, буфер
            // заповниться і дочірній процес зависне на власному print().
            for line in BufReader::new(stderr).lines().map_while(Result::ok) {
                if let Ok(mut sh) = shared.lock() {
                    if sh.stderr_tail.len() >= STDERR_KEEP {
                        sh.stderr_tail.remove(0);
                    }
                    sh.stderr_tail.push(strip_ansi(&line));
                }
            }
        });

        self.child = Some(child);
        self.running_cfg = Some(self.cfg.clone());
        Ok(())
    }

    fn stop_child(&mut self) {
        self.running_cfg = None;
        let Some(mut child) = self.child.take() else {
            return;
        };
        // SIGTERM, а не kill(): у бота є atexit-прибирання parakeet-serve.
        unsafe {
            libc::kill(child.id() as libc::pid_t, libc::SIGTERM);
        }
        let deadline = Instant::now() + Duration::from_secs(5);
        loop {
            match child.try_wait() {
                Ok(Some(_)) => break,
                Ok(None) if Instant::now() < deadline => {
                    std::thread::sleep(Duration::from_millis(50))
                }
                _ => {
                    let _ = child.kill();
                    let _ = child.wait();
                    break;
                }
            }
        }
        if let Ok(mut sh) = self.shared.lock() {
            sh.line = None;
            sh.backend.clear();
        }
    }
}

impl Drop for TranslatorModule {
    fn drop(&mut self) {
        self.stop_child();
    }
}

fn strip_ansi(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    let mut chars = s.chars();
    while let Some(c) = chars.next() {
        if c == '\u{1b}' {
            for c in chars.by_ref() {
                if c.is_ascii_alphabetic() {
                    break;
                }
            }
        } else {
            out.push(c);
        }
    }
    out
}

fn handle_message(shared: &Arc<Mutex<Shared>>, raw: &str) {
    let Ok(v) = serde_json::from_str::<serde_json::Value>(raw) else {
        return; // не наш рядок — просто ігноруємо
    };
    let Ok(mut sh) = shared.lock() else { return };
    match v.get("t").and_then(|t| t.as_str()) {
        Some("line") => {
            let tr = v.get("tr").and_then(|x| x.as_str()).unwrap_or("").to_string();
            let src = v.get("src").and_then(|x| x.as_str()).unwrap_or("").to_string();
            if !tr.is_empty() || !src.is_empty() {
                sh.line = Some((tr, src, Instant::now()));
            }
        }
        Some("clear") => sh.line = None,
        Some("status") => {
            let text = v.get("text").and_then(|x| x.as_str()).unwrap_or("");
            match v.get("state").and_then(|x| x.as_str()) {
                Some("ready") => sh.backend = text.to_string(),
                Some("mic") => sh.mic_live = text == "live",
                _ => {}
            }
        }
        _ => {}
    }
}

impl Module for TranslatorModule {
    fn name(&self) -> &str {
        "Translator"
    }

    fn enabled(&self) -> bool {
        self.enabled
    }

    fn set_enabled(&mut self, enabled: bool) {
        self.enabled = enabled;
    }

    fn tick(&mut self) -> Option<String> {
        if !self.enabled {
            return None;
        }
        // Помітити смерть дитини, щоб UI не показував «працює».
        if let Some(child) = self.child.as_mut() {
            if let Ok(Some(st)) = child.try_wait() {
                let why = format!("код {}", st.code().unwrap_or(-1));
                if let Ok(mut sh) = self.shared.lock() {
                    sh.exited.get_or_insert(why);
                    sh.line = None;
                }
                self.child = None;
                self.running_cfg = None;
            }
        }

        let sh = self.shared.lock().ok()?;
        let (tr, src, at) = sh.line.as_ref()?;
        if at.elapsed() > LINE_TTL {
            return None;
        }

        let mut out = String::new();
        if self.show_lang_tag {
            out.push_str(&format!(
                "🌐 [{}➔{}] ",
                self.cfg.src_lang.to_uppercase(),
                self.cfg.dest_lang.to_uppercase()
            ));
        }
        out.push_str(tr);
        if self.show_original && !src.is_empty() {
            out.push_str("\n↳ (");
            out.push_str(src);
            out.push(')');
        }
        Some(out)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn shared() -> Arc<Mutex<Shared>> {
        Arc::new(Mutex::new(Shared::default()))
    }

    #[test]
    fn parses_line_and_clear() {
        let sh = shared();
        handle_message(
            &sh,
            r#"{"t":"line","tr":"Hello","src":"Привіт","i":1,"n":1,"final":true}"#,
        );
        {
            let g = sh.lock().unwrap();
            let (tr, src, _) = g.line.as_ref().expect("рядок мав з'явитись");
            assert_eq!(tr, "Hello");
            assert_eq!(src, "Привіт");
        }
        handle_message(&sh, r#"{"t":"clear"}"#);
        assert!(sh.lock().unwrap().line.is_none(), "clear має прибрати рядок");
    }

    #[test]
    fn parses_status() {
        let sh = shared();
        handle_message(&sh, r#"{"t":"status","state":"ready","text":"Parakeet (GPU)"}"#);
        handle_message(&sh, r#"{"t":"status","state":"mic","text":"live"}"#);
        let g = sh.lock().unwrap();
        assert_eq!(g.backend, "Parakeet (GPU)");
        assert!(g.mic_live);
    }

    #[test]
    fn survives_garbage_and_quotes() {
        let sh = shared();
        // не JSON — має просто ігноруватись, а не панікувати
        handle_message(&sh, "Traceback (most recent call last):");
        handle_message(&sh, "");
        assert!(sh.lock().unwrap().line.is_none());

        // лапки й скіски всередині тексту — саме через це тут serde_json,
        // а не саморобний розбір
        handle_message(
            &sh,
            r#"{"t":"line","tr":"say \"hi\" \\ ok","src":"скажи «привіт»"}"#,
        );
        let g = sh.lock().unwrap();
        assert_eq!(g.line.as_ref().unwrap().0, r#"say "hi" \ ok"#);
    }

    #[test]
    fn formats_chatbox_line() {
        let mut m = TranslatorModule::new();
        m.set_enabled(true);
        m.set_config(TranslatorConfig {
            src_lang: "uk".into(),
            dest_lang: "en".into(),
            ..Default::default()
        });
        m.shared.lock().unwrap().line =
            Some(("Hello".into(), "Привіт".into(), Instant::now()));

        m.set_show_original(true);
        m.set_show_lang_tag(true);
        assert_eq!(m.tick().unwrap(), "🌐 [UK➔EN] Hello\n↳ (Привіт)");

        m.set_show_original(false);
        assert_eq!(m.tick().unwrap(), "🌐 [UK➔EN] Hello");

        m.set_show_lang_tag(false);
        assert_eq!(m.tick().unwrap(), "Hello");
    }

    #[test]
    fn stale_line_is_dropped() {
        let mut m = TranslatorModule::new();
        m.set_enabled(true);
        m.shared.lock().unwrap().line = Some((
            "стара".into(),
            "стара".into(),
            Instant::now() - LINE_TTL - Duration::from_secs(1),
        ));
        assert!(m.tick().is_none(), "простроченим рядком не світимо");
    }

    #[test]
    fn rejects_bad_project_dir() {
        assert!(TranslatorModule::check_project_dir("").is_err());
        assert!(TranslatorModule::check_project_dir("/nope/nothing").is_err());
    }

    #[test]
    fn strips_terminal_colors_from_log() {
        assert_eq!(strip_ansi("\u{1b}[0;32m[Parakeet]\u{1b}[0m готовий"), "[Parakeet] готовий");
    }
}
