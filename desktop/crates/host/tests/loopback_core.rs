use litchi_desktop_host::{poll_active, CoreClient, CoreConfig, QueueStore};
use litchi_desktop_model::{TaskStatus, DEFAULT_FORMAT};
use std::fs;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const TOKEN: &str = "desktop-test-token-0123456789abcdef0123456789abcdef";

struct TempDir(PathBuf);

impl Drop for TempDir {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

struct ChildGuard(Child);

impl Drop for ChildGuard {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

struct FixtureServer {
    port: u16,
    stop: Arc<AtomicBool>,
    handle: Option<thread::JoinHandle<()>>,
}

impl Drop for FixtureServer {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::SeqCst);
        let _ = TcpStream::connect(("127.0.0.1", self.port));
        if let Some(handle) = self.handle.take() {
            let _ = handle.join();
        }
    }
}

fn spawn_fixture_server(clip: Vec<u8>) -> FixtureServer {
    let listener = TcpListener::bind("127.0.0.1:0").expect("bind fixture server");
    let port = listener.local_addr().unwrap().port();
    listener.set_nonblocking(true).unwrap();
    let stop = Arc::new(AtomicBool::new(false));
    let stop_thread = Arc::clone(&stop);
    let handle = thread::spawn(move || {
        while !stop_thread.load(Ordering::SeqCst) {
            match listener.accept() {
                Ok((stream, _)) => {
                    let clip = clip.clone();
                    let stop_conn = Arc::clone(&stop_thread);
                    thread::spawn(move || handle_fixture_connection(stream, &clip, &stop_conn));
                }
                Err(err) if err.kind() == std::io::ErrorKind::WouldBlock => {
                    thread::sleep(Duration::from_millis(5));
                }
                Err(_) => break,
            }
        }
    });
    FixtureServer {
        port,
        stop,
        handle: Some(handle),
    }
}

fn handle_fixture_connection(mut stream: TcpStream, clip: &[u8], stop: &AtomicBool) {
    let _ = stream.set_read_timeout(Some(Duration::from_secs(2)));
    let mut raw = Vec::new();
    let mut buf = [0u8; 1024];
    while !raw.windows(4).any(|w| w == b"\r\n\r\n") {
        match stream.read(&mut buf) {
            Ok(0) | Err(_) => return,
            Ok(n) => raw.extend_from_slice(&buf[..n]),
        }
        if raw.len() > 16 * 1024 {
            return;
        }
    }
    let text = String::from_utf8_lossy(&raw);
    let mut parts = text.lines().next().unwrap_or_default().split_whitespace();
    let method = parts.next().unwrap_or_default();
    let path = parts
        .next()
        .unwrap_or_default()
        .split('?')
        .next()
        .unwrap_or("/");
    match (method, path) {
        ("HEAD", "/clip.mp4") => {
            let _ = write!(
                stream,
                "HTTP/1.1 200 OK\r\nContent-Type: video/mp4\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
                clip.len()
            );
        }
        ("GET", "/clip.mp4") => {
            let _ = write!(
                stream,
                "HTTP/1.1 200 OK\r\nContent-Type: video/mp4\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
                clip.len()
            );
            let _ = stream.write_all(clip);
        }
        ("HEAD", "/slow.mp4") => {
            let _ = write!(
                stream,
                "HTTP/1.1 200 OK\r\nContent-Type: video/mp4\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
                40 * 8192
            );
        }
        ("GET", "/slow.mp4") => {
            let _ = write!(
                stream,
                "HTTP/1.1 200 OK\r\nContent-Type: video/mp4\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
                40 * 8192
            );
            let chunk = vec![0u8; 8192];
            for _ in 0..40 {
                if stop.load(Ordering::SeqCst) {
                    return;
                }
                if stream.write_all(&chunk).is_err() {
                    return;
                }
                let _ = stream.flush();
                thread::sleep(Duration::from_millis(100));
            }
        }
        _ => {
            let _ = write!(
                stream,
                "HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
            );
        }
    }
}

fn which(binary: &str) -> Option<String> {
    if let Ok(output) = Command::new(binary).arg("-version").output() {
        if output.status.success() {
            return Some(binary.to_string());
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        let fallback = Path::new(&home).join(".local").join("bin").join(binary);
        if fallback.is_file() {
            return Some(fallback.to_string_lossy().into_owned());
        }
    }
    None
}

fn make_clip(ffmpeg: &str, path: &Path) {
    let status = Command::new(ffmpeg)
        .args([
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=160x120:rate=10:duration=0.5",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-an",
        ])
        .arg(path)
        .status()
        .expect("run ffmpeg");
    assert!(status.success(), "ffmpeg synthetic clip generation failed");
}

fn wait_for<F>(timeout: Duration, mut check: F) -> Option<litchi_desktop_model::Task>
where
    F: FnMut() -> Option<litchi_desktop_model::Task>,
{
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if let Some(task) = check() {
            return Some(task);
        }
        thread::sleep(Duration::from_millis(50));
    }
    None
}

#[test]
fn host_bridge_round_trip_with_loopback_core_and_synthetic_media() {
    let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let repo = manifest_dir
        .ancestors()
        .nth(3)
        .expect("repository root")
        .to_path_buf();
    let python_env = std::env::var("LITCHI_CORE_PYTHON").ok();
    let python = python_env
        .map(PathBuf::from)
        .unwrap_or_else(|| repo.join("core/.venv/bin/python"));
    if !python.is_file() {
        eprintln!(
            "skipping: core venv python not found at {}",
            python.display()
        );
        return;
    }
    let Some(ffmpeg) = which("ffmpeg") else {
        eprintln!("skipping: ffmpeg not found for synthetic media fixture");
        return;
    };

    let unique = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_nanos();
    let tmp = TempDir(std::env::temp_dir().join(format!(
        "litchi-desktop-host-it-{}-{unique}",
        std::process::id()
    )));
    let media_dir = tmp.0.join("media");
    let out_dir = tmp.0.join("downloads");
    let state_dir = tmp.0.join("state");
    fs::create_dir_all(&media_dir).unwrap();
    fs::create_dir_all(&out_dir).unwrap();
    fs::create_dir_all(&state_dir).unwrap();

    let clip_path = media_dir.join("clip.mp4");
    make_clip(&ffmpeg, &clip_path);
    let clip_bytes = fs::read(&clip_path).unwrap();
    assert!(!clip_bytes.is_empty());
    let fixture = spawn_fixture_server(clip_bytes.clone());
    let fixture_base = format!("http://127.0.0.1:{}", fixture.port);

    let mut command = Command::new(&python);
    command
        .current_dir(&repo)
        .env("PYTHONPATH", repo.join("core/src"))
        .env("LITCHI_REST_TOKEN", TOKEN)
        .env("LITCHI_DOWNLOAD_STATE_DIR", &state_dir)
        .env_remove("LITCHI_AIHOT_BASE_URL")
        .env_remove("LITCHI_AIHOT_INGEST_TOKEN")
        .args([
            "-m",
            "litchi_download",
            "serve",
            "--enable",
            "--allow-network",
            "--port",
            "0",
            "--output-dir",
        ])
        .arg(&out_dir)
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    let mut child = command.spawn().expect("spawn python core REST server");
    let stdout = child.stdout.take().expect("core stdout");
    let mut reader = BufReader::new(stdout);
    let mut ready_line = String::new();
    reader
        .read_line(&mut ready_line)
        .expect("read core ready line");
    let ready: serde_json::Value =
        serde_json::from_str(ready_line.trim()).expect("core ready JSON");
    assert_eq!(ready["event"], "ready");
    let port = ready["port"].as_u64().expect("core port") as u16;
    let _core_guard = ChildGuard(child);

    let config =
        CoreConfig::from_values(Some(&format!("http://127.0.0.1:{port}")), Some(TOKEN)).unwrap();
    let client = CoreClient::new(config.clone());
    let store = QueueStore::new();

    let health = client.health().expect("health");
    assert_eq!(health.status, "ok");
    assert_eq!(health.name, "litchi-download");
    assert_eq!(health.version, "0.5.4");

    // Wrong bearer token is rejected with a typed error and never echoed.
    let unauthorized = CoreClient::new(
        CoreConfig::from_values(
            Some(&format!("http://127.0.0.1:{port}")),
            Some("ffffffffffffffffffffffffffffffffffffffffffffffff"),
        )
        .unwrap(),
    )
    .health()
    .expect_err("wrong token must fail");
    assert_eq!(unauthorized.code, "unauthorized");
    assert!(!unauthorized.message.contains(TOKEN));

    let clip_url = format!("{fixture_base}/clip.mp4");
    let metadata = client.resolve(&clip_url).expect("resolve fixture");
    assert_eq!(metadata.title.as_deref(), Some("clip"));
    assert_eq!(metadata.platform, "generic");
    assert_eq!(metadata.original_url, clip_url);
    assert!(!metadata.formats.is_empty());
    assert_eq!(
        metadata.formats[0].media_url.as_deref(),
        Some(clip_url.as_str())
    );
    let selected_format = metadata
        .formats
        .iter()
        .find(|f| !f.format_id.is_empty())
        .map(|f| f.format_id.clone());
    assert!(selected_format.is_some());

    // Explicit local cookie file is forwarded, read-only, and absent from payloads.
    let cookie_file = tmp.0.join("cookies.txt");
    let cookie_bytes =
        b"# Netscape HTTP Cookie File\n.example.com\tTRUE\t/\tFALSE\t0\tname\tSECRET-VALUE\n";
    fs::write(&cookie_file, cookie_bytes).unwrap();
    let cookie_metadata = client
        .resolve_with_cookies(&clip_url, None, Some(cookie_file.to_str().unwrap()))
        .expect("resolve fixture with explicit cookie file");
    assert_eq!(cookie_metadata.title.as_deref(), Some("clip"));
    assert_eq!(fs::read(&cookie_file).unwrap(), cookie_bytes);
    let invalid_cookie = client
        .resolve_with_cookies(&clip_url, Some("not-a-browser"), None)
        .expect_err("invalid cookie browser must fail");
    assert_eq!(invalid_cookie.code, "invalid_cookie_source");

    let submitted = client
        .submit_download(&clip_url, selected_format.as_deref())
        .expect("submit download");
    assert!(submitted.is_active());
    assert_eq!(
        submitted.payload.format_selector,
        selected_format
            .clone()
            .unwrap_or_else(|| DEFAULT_FORMAT.to_string())
    );
    assert!(store.upsert(submitted.clone()));
    let job_id = submitted.id.clone();

    let done = wait_for(Duration::from_secs(30), || {
        poll_active(&client, &store);
        let page = store.page(0, 100).unwrap();
        page.items
            .into_iter()
            .find(|task| task.id == job_id && task.status.is_terminal())
    })
    .expect("download job should reach a terminal state");
    assert_eq!(done.status, TaskStatus::Succeeded, "task: {done:?}");
    assert_eq!(done.progress, 1.0);
    let manifest = done.payload.manifest.expect("manifest");
    assert_eq!(manifest.files.len(), 1);
    let output_file = PathBuf::from(&manifest.output_dir).join(&manifest.files[0].path);
    assert!(output_file.is_file(), "missing {}", output_file.display());
    assert_eq!(fs::read(&output_file).unwrap(), clip_bytes);
    assert_eq!(manifest.files[0].size_bytes as usize, clip_bytes.len());

    // Slow fixture: progress while running, cancellation, idempotency and not_found.
    let slow_url = format!("{fixture_base}/slow.mp4");
    let slow = client
        .submit_download(&slow_url, None)
        .expect("submit slow download");
    let slow_id = slow.id.clone();
    assert!(store.upsert(slow));
    let running = wait_for(Duration::from_secs(10), || {
        poll_active(&client, &store);
        store
            .page(0, 100)
            .unwrap()
            .items
            .into_iter()
            .find(|task| task.id == slow_id && task.status == TaskStatus::Running)
    });
    assert!(running.is_some(), "slow job should enter running state");
    let canceled = client.cancel_job(&slow_id).expect("cancel slow job");
    store.upsert(canceled);
    let canceled_final = wait_for(Duration::from_secs(10), || {
        poll_active(&client, &store);
        store
            .page(0, 100)
            .unwrap()
            .items
            .into_iter()
            .find(|task| task.id == slow_id && task.status == TaskStatus::Canceled)
    })
    .expect("slow job should end canceled");
    assert!(canceled_final.payload.manifest.is_none());
    let again = client.cancel_job(&slow_id).expect("idempotent cancel");
    assert_eq!(again.status, TaskStatus::Canceled);
    let missing = client
        .cancel_job("does-not-exist")
        .expect_err("missing job");
    assert_eq!(missing.code, "not_found");

    let page = store.page(0, 1).unwrap();
    assert_eq!(page.total, 2);
    assert_eq!(page.items.len(), 1);
    assert_eq!(page.items[0].id, slow_id);
    assert!(page.revision >= 3);
    assert_eq!(store.page(0, 0).unwrap_err().code, "invalid_page");
}
