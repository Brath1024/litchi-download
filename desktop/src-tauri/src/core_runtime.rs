//! Launch the Python core bundled inside the macOS app bundle, if present.

use litchi_desktop_host::{CoreClient, CoreConfig};
use litchi_desktop_model::BridgeError;
use serde::Deserialize;
use std::fs::File;
use std::io::{BufRead, BufReader, Read};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::mpsc;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

const READY_TIMEOUT: Duration = Duration::from_secs(15);
const MAX_STDERR_BYTES: usize = 2048;

pub struct CoreSupervisor {
    child: Mutex<Option<Child>>,
}

impl CoreSupervisor {
    pub fn none() -> Arc<Self> {
        Arc::new(Self {
            child: Mutex::new(None),
        })
    }

    fn with_child(child: Child) -> Arc<Self> {
        Arc::new(Self {
            child: Mutex::new(Some(child)),
        })
    }

    pub fn shutdown(&self) {
        if let Some(mut child) = self
            .child
            .lock()
            .unwrap_or_else(|err| err.into_inner())
            .take()
        {
            let _ = child.kill();
            let _ = child.wait();
        }
    }
}

impl Drop for CoreSupervisor {
    fn drop(&mut self) {
        self.shutdown();
    }
}

pub struct LaunchedCore {
    pub client: CoreClient,
    pub supervisor: Arc<CoreSupervisor>,
}

#[derive(Deserialize)]
struct ReadyPayload {
    event: Option<String>,
    service: Option<String>,
    host: Option<String>,
    port: Option<u16>,
}

/// Returns the Resources directory when `exe` is `<App>.app/Contents/MacOS/<bin>`
/// and the bundled runtime layout is present.
pub fn resources_for_exe(exe: &Path) -> Option<PathBuf> {
    let macos = exe.parent()?;
    if macos.file_name()? != "MacOS" {
        return None;
    }
    let resources = macos.parent()?.join("Resources");
    let layout_ok = resources
        .join("core/src/litchi_download/__main__.py")
        .is_file()
        && resources.join("site-packages/yt_dlp/__init__.py").is_file()
        && resources.join("python/bin/python3").is_file()
        && resources.join("contracts/openapi.json").is_file();
    layout_ok.then_some(resources)
}

pub fn bundled_resources() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    resources_for_exe(&exe)
}

fn generate_token() -> Result<String, BridgeError> {
    let mut bytes = [0u8; 32];
    File::open("/dev/urandom")
        .and_then(|mut file| file.read_exact(&mut bytes))
        .map_err(|_| BridgeError::new("core_start_failed", "could not generate core token"))?;
    let mut token = String::with_capacity(64);
    for byte in bytes {
        use std::fmt::Write;
        let _ = write!(&mut token, "{byte:02x}");
    }
    Ok(token)
}

fn parse_ready(line: &str) -> Option<u16> {
    let ready: ReadyPayload = serde_json::from_str(line).ok()?;
    if ready.event.as_deref() != Some("ready")
        || ready.service.as_deref() != Some("litchi-rest")
        || ready.host.as_deref() != Some("127.0.0.1")
    {
        return None;
    }
    ready.port.filter(|port| *port != 0)
}

fn drain_stderr<R: Read + Send + 'static>(stderr: R) -> Arc<Mutex<Vec<u8>>> {
    let tail = Arc::new(Mutex::new(Vec::new()));
    let sink = Arc::clone(&tail);
    thread::spawn(move || {
        let mut reader = BufReader::new(stderr);
        let mut buf = [0u8; 512];
        loop {
            match reader.read(&mut buf) {
                Ok(0) | Err(_) => break,
                Ok(read) => {
                    let mut guard = sink.lock().unwrap_or_else(|err| err.into_inner());
                    guard.extend_from_slice(&buf[..read]);
                    if guard.len() > MAX_STDERR_BYTES {
                        let excess = guard.len() - MAX_STDERR_BYTES;
                        guard.drain(..excess);
                    }
                }
            }
        }
    });
    tail
}

fn start_failure(detail: impl Into<String>) -> BridgeError {
    BridgeError::new("core_start_failed", detail.into())
}

fn launch_bundled_core(resources: &Path) -> Result<LaunchedCore, BridgeError> {
    let token = generate_token()?;
    let python = resources.join("python/bin/python3");
    let pythonpath =
        std::env::join_paths([resources.join("core/src"), resources.join("site-packages")])
            .map_err(|_| start_failure("could not build bundled core PYTHONPATH"))?;

    let mut command = Command::new(&python);
    command
        .args([
            "-B",
            "-s",
            "-m",
            "litchi_download",
            "serve",
            "--enable",
            "--allow-network",
            "--port",
            "0",
        ])
        .current_dir(resources)
        .env("PYTHONPATH", pythonpath)
        .env("PYTHONNOUSERSITE", "1")
        .env("PYTHONDONTWRITEBYTECODE", "1")
        .env("LITCHI_REST_TOKEN", &token)
        .env_remove("LITCHI_DESKTOP_CORE_URL")
        .env_remove("LITCHI_AIHOT_BASE_URL")
        .env_remove("LITCHI_AIHOT_INGEST_TOKEN")
        .env_remove("LITCHI_CAPTURE_UPSTREAM")
        .env_remove("LITCHI_CAPTURE_TOKEN")
        .env_remove("PYTHONHOME")
        .env_remove("PYTHONSTARTUP")
        .env_remove("PYTHONUSERBASE")
        .env_remove("VIRTUAL_ENV")
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());

    let mut child = command
        .spawn()
        .map_err(|err| start_failure(format!("could not start bundled core: {err}")))?;
    let stdout = match child.stdout.take() {
        Some(stdout) => stdout,
        None => {
            let _ = child.kill();
            let _ = child.wait();
            return Err(start_failure("bundled core stdout unavailable"));
        }
    };
    let stderr_tail = child.stderr.take().map(drain_stderr);

    let (tx, rx) = mpsc::channel();
    thread::spawn(move || {
        let mut reader = BufReader::new(stdout);
        let mut line = String::new();
        let sent = reader
            .read_line(&mut line)
            .map(|read| read > 0)
            .unwrap_or(false);
        if sent {
            let _ = tx.send(Some(line));
        } else {
            let _ = tx.send(None);
        }
        let mut sink = String::new();
        while reader.read_line(&mut sink).unwrap_or(0) > 0 {
            sink.clear();
        }
    });

    let line = match rx.recv_timeout(READY_TIMEOUT) {
        Ok(Some(line)) => line,
        Ok(None) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err(start_failure("bundled core exited before ready"));
        }
        Err(_) => {
            let _ = child.kill();
            let _ = child.wait();
            return Err(start_failure("bundled core did not become ready in time"));
        }
    };
    let Some(port) = parse_ready(line.trim()) else {
        let _ = child.kill();
        let _ = child.wait();
        let _ = stderr_tail;
        return Err(start_failure(
            "bundled core returned an invalid ready message",
        ));
    };

    let base_url = format!("http://127.0.0.1:{port}");
    match CoreConfig::from_values(Some(&base_url), Some(&token)) {
        Ok(config) => Ok(LaunchedCore {
            client: CoreClient::new(config),
            supervisor: CoreSupervisor::with_child(child),
        }),
        Err(err) => {
            let _ = child.kill();
            let _ = child.wait();
            Err(err)
        }
    }
}

pub fn launch_if_bundled() -> Result<Option<LaunchedCore>, BridgeError> {
    let Some(resources) = bundled_resources() else {
        return Ok(None);
    };
    launch_bundled_core(&resources).map(Some)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn resources_require_app_bundle_layout() {
        let root = std::env::temp_dir().join(format!("litchi-runtime-test-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let app = root.join("litchi-download.app");
        let macos = app.join("Contents/MacOS");
        let resources = app.join("Contents/Resources");
        std::fs::create_dir_all(&macos).unwrap();
        std::fs::create_dir_all(resources.join("core/src/litchi_download")).unwrap();
        std::fs::create_dir_all(resources.join("site-packages/yt_dlp")).unwrap();
        std::fs::create_dir_all(resources.join("python/bin")).unwrap();
        std::fs::create_dir_all(resources.join("contracts")).unwrap();
        assert_eq!(resources_for_exe(&macos.join("litchi-desktop")), None);
        std::fs::write(resources.join("core/src/litchi_download/__main__.py"), "").unwrap();
        std::fs::write(resources.join("site-packages/yt_dlp/__init__.py"), "").unwrap();
        std::fs::write(resources.join("python/bin/python3"), "").unwrap();
        std::fs::write(resources.join("contracts/openapi.json"), "{}").unwrap();
        assert_eq!(
            resources_for_exe(&macos.join("litchi-desktop")),
            Some(resources)
        );
        assert_eq!(resources_for_exe(&root.join("litchi-desktop")), None);
        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn token_is_64_hex_and_ready_message_is_strict() {
        let token = generate_token().unwrap();
        assert_eq!(token.len(), 64);
        assert!(token.chars().all(|c| c.is_ascii_hexdigit()));
        assert_eq!(
            parse_ready(
                r#"{"event":"ready","service":"litchi-rest","host":"127.0.0.1","port":43210}"#
            ),
            Some(43210)
        );
        assert_eq!(
            parse_ready(
                r#"{"event":"ready","service":"litchi-rest","host":"0.0.0.0","port":43210}"#
            ),
            None
        );
        assert_eq!(
            parse_ready(r#"{"event":"ready","service":"other","host":"127.0.0.1","port":43210}"#),
            None
        );
        assert_eq!(
            parse_ready(r#"{"event":"ready","service":"litchi-rest","host":"127.0.0.1","port":0}"#),
            None
        );
        assert_eq!(parse_ready("not json"), None);
    }
}
