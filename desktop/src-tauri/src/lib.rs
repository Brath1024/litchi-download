//! Tauri 2 shell exposing a narrow typed command surface over the Python core REST API.

mod core_runtime;
pub mod export;

use litchi_desktop_host::{CoreClient, CoreConfig, QueueStore};
use litchi_desktop_model::{
    reveal_target, validate_cookie_source, validate_douyin_open_url, validate_job_id, BridgeError,
    HealthSummary, JobPage, Metadata, Task,
};
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::time::Duration;
use tauri::{Manager, State};

pub use core_runtime::CoreSupervisor;

pub struct AppState {
    core: Arc<Result<CoreClient, BridgeError>>,
    queue: Arc<QueueStore>,
    supervisor: Arc<CoreSupervisor>,
}

impl AppState {
    pub fn from_env() -> Self {
        let queue = Arc::new(QueueStore::new());
        let token_from_env = std::env::var_os("LITCHI_REST_TOKEN")
            .map(|value| !value.is_empty())
            .unwrap_or(false);
        let (core, supervisor) = if token_from_env {
            (
                CoreConfig::from_env().map(CoreClient::new),
                CoreSupervisor::none(),
            )
        } else {
            match core_runtime::launch_if_bundled() {
                Ok(Some(launched)) => (Ok(launched.client), launched.supervisor),
                Ok(None) => (
                    CoreConfig::from_env().map(CoreClient::new),
                    CoreSupervisor::none(),
                ),
                Err(err) => (Err(err), CoreSupervisor::none()),
            }
        };
        Self {
            core: Arc::new(core),
            queue,
            supervisor,
        }
    }

    pub fn queue_store(&self) -> Arc<QueueStore> {
        Arc::clone(&self.queue)
    }

    pub fn supervisor(&self) -> Arc<CoreSupervisor> {
        Arc::clone(&self.supervisor)
    }

    pub fn core_client(&self) -> Result<CoreClient, BridgeError> {
        self.core.as_ref().clone()
    }

    fn client(&self) -> Result<CoreClient, BridgeError> {
        self.core_client()
    }
}

/// Resolves a reveal target strictly from the cached core task for `job_id`.
pub fn reveal_target_from_queue(queue: &QueueStore, job_id: &str) -> Result<PathBuf, BridgeError> {
    let job_id = validate_job_id(job_id)?;
    let task = queue
        .task(&job_id)
        .ok_or_else(|| BridgeError::new("not_found", "未找到该下载任务，请刷新下载队列后重试。"))?;
    reveal_target(&task)
}

#[cfg(target_os = "macos")]
fn reveal_open_args(target: &Path) -> Vec<std::ffi::OsString> {
    use std::ffi::OsString;

    // Always reveal in Finder (never plain `open`), so a directory target
    // cannot be launched as an application bundle.
    vec![OsString::from("-R"), target.as_os_str().to_os_string()]
}

#[cfg(target_os = "macos")]
fn open_in_file_manager(target: &Path) -> Result<(), BridgeError> {
    use std::process::Command;

    let output = Command::new("/usr/bin/open")
        .args(reveal_open_args(target))
        .output()
        .map_err(|_| {
            BridgeError::new(
                "reveal_failed",
                "无法启动访达来显示保存位置，请手动打开下载目录。",
            )
        })?;
    if !output.status.success() {
        return Err(BridgeError::new(
            "reveal_failed",
            "无法在访达中显示保存位置，请手动打开下载目录。",
        ));
    }
    Ok(())
}

#[cfg(not(target_os = "macos"))]
fn open_in_file_manager(_target: &Path) -> Result<(), BridgeError> {
    Err(BridgeError::new(
        "reveal_unavailable",
        "当前平台暂不支持在文件管理器中显示保存位置。",
    ))
}

#[cfg(target_os = "macos")]
fn open_external_url(url: &str) -> Result<(), BridgeError> {
    use std::process::Command;

    let output = Command::new("/usr/bin/open")
        .arg(url)
        .output()
        .map_err(|_| {
            BridgeError::new(
                "open_failed",
                "无法启动默认浏览器打开抖音原视频，请复制链接手动打开。",
            )
        })?;
    if !output.status.success() {
        return Err(BridgeError::new(
            "open_failed",
            "无法在默认浏览器打开抖音原视频，请复制链接手动打开。",
        ));
    }
    Ok(())
}

#[cfg(not(target_os = "macos"))]
fn open_external_url(_url: &str) -> Result<(), BridgeError> {
    Err(BridgeError::new(
        "open_unavailable",
        "当前平台暂不支持直接打开抖音原视频，请复制链接手动打开。",
    ))
}

async fn blocking<T, F>(work: F) -> Result<T, BridgeError>
where
    T: Send + 'static,
    F: FnOnce() -> Result<T, BridgeError> + Send + 'static,
{
    tauri::async_runtime::spawn_blocking(work)
        .await
        .map_err(|_| BridgeError::new("internal_error", "host task failed"))?
}

pub mod commands {
    use super::*;

    #[tauri::command]
    pub async fn export_resources(
        app: tauri::AppHandle,
        rows: Vec<export::Resource>,
        format: export::ExportFormat,
    ) -> Result<String, BridgeError> {
        let dir = app
            .path()
            .download_dir()
            .map_err(|_| BridgeError::new("export_failed", "无法定位系统下载目录。"))?;
        blocking(move || export::save(&dir, &rows, format)).await
    }

    #[tauri::command]
    pub async fn core_health(state: State<'_, AppState>) -> Result<HealthSummary, BridgeError> {
        let client = state.client()?;
        blocking(move || client.health()).await
    }

    #[tauri::command]
    pub async fn resolve_link(
        state: State<'_, AppState>,
        url: String,
        cookies_from_browser: Option<String>,
        cookies_file: Option<String>,
    ) -> Result<Metadata, BridgeError> {
        let client = state.client()?;
        blocking(move || {
            client.resolve_with_cookies(
                &url,
                cookies_from_browser.as_deref(),
                cookies_file.as_deref(),
            )
        })
        .await
    }

    #[tauri::command]
    pub async fn submit_download(
        state: State<'_, AppState>,
        url: String,
        format: Option<String>,
        cookies_from_browser: Option<String>,
        cookies_file: Option<String>,
    ) -> Result<Task, BridgeError> {
        let client = state.client()?;
        let queue = Arc::clone(&state.queue);
        blocking(move || {
            let task = client.submit_download_with_cookies(
                &url,
                format.as_deref(),
                cookies_from_browser.as_deref(),
                cookies_file.as_deref(),
            )?;
            queue.upsert(task.clone());
            Ok(task)
        })
        .await
    }

    #[tauri::command]
    pub async fn pick_cookie_file() -> Result<Option<String>, BridgeError> {
        blocking(pick_cookie_file_impl).await
    }

    pub async fn cancel_job_impl(state: &AppState, job_id: String) -> Result<Task, BridgeError> {
        let client = state.client()?;
        let queue = Arc::clone(&state.queue);
        blocking(move || {
            let task = client.cancel_job(&job_id)?;
            queue.upsert(task.clone());
            Ok(task)
        })
        .await
    }

    #[tauri::command]
    pub async fn cancel_job(
        state: State<'_, AppState>,
        job_id: String,
    ) -> Result<Task, BridgeError> {
        cancel_job_impl(&state, job_id).await
    }

    #[tauri::command]
    pub fn queue_page(
        state: State<'_, AppState>,
        offset: usize,
        limit: usize,
    ) -> Result<JobPage, BridgeError> {
        state.queue.page(offset, limit)
    }

    #[tauri::command]
    pub async fn reveal_download(
        state: State<'_, AppState>,
        job_id: String,
    ) -> Result<(), BridgeError> {
        let queue = state.queue_store();
        blocking(move || {
            let target = reveal_target_from_queue(&queue, &job_id)?;
            open_in_file_manager(&target)
        })
        .await
    }

    #[tauri::command]
    pub async fn open_douyin_video(url: String) -> Result<(), BridgeError> {
        blocking(move || {
            let url = validate_douyin_open_url(&url)?;
            open_external_url(&url)
        })
        .await
    }
}

#[cfg(target_os = "macos")]
fn pick_cookie_file_impl() -> Result<Option<String>, BridgeError> {
    use std::process::Command;

    let output = Command::new("/usr/bin/osascript")
        .args([
            "-e",
            r#"POSIX path of (choose file with prompt "选择 Netscape cookies.txt 文件")"#,
        ])
        .output()
        .map_err(|_| {
            BridgeError::new(
                "file_picker_unavailable",
                "无法打开系统文件选择器，请稍后重试。",
            )
        })?;
    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        if stderr.contains("User canceled") || stderr.contains("-128") {
            return Ok(None);
        }
        return Err(BridgeError::new(
            "file_picker_unavailable",
            "系统文件选择器未返回文件；请重试或检查当前会话是否允许显示窗口。",
        ));
    }
    let raw = String::from_utf8_lossy(&output.stdout).trim().to_string();
    if raw.is_empty() {
        return Ok(None);
    }
    let (_, file) = validate_cookie_source(None, Some(&raw))?;
    Ok(file)
}

#[cfg(not(target_os = "macos"))]
fn pick_cookie_file_impl() -> Result<Option<String>, BridgeError> {
    Err(BridgeError::new(
        "file_picker_unavailable",
        "当前平台暂不支持系统 cookie 文件选择器，请在 CLI 中使用 --cookies-file 显式指定。",
    ))
}

pub fn spawn_poller<R: tauri::Runtime>(app: &tauri::App<R>) {
    let state = app.state::<AppState>();
    let core = Arc::clone(&state.core);
    let queue = Arc::clone(&state.queue);
    if let Ok(client) = core.as_ref().clone() {
        tauri::async_runtime::spawn(async move {
            loop {
                tokio::time::sleep(Duration::from_millis(100)).await;
                let client = client.clone();
                let queue = Arc::clone(&queue);
                let _ = tauri::async_runtime::spawn_blocking(move || {
                    litchi_desktop_host::poll_active(&client, &queue);
                })
                .await;
            }
        });
    }
}

pub fn run(context: tauri::Context<tauri::Wry>) {
    let state = AppState::from_env();
    let supervisor = state.supervisor();
    let app = tauri::Builder::default()
        .manage(state)
        .setup(|app| {
            spawn_poller(app);
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.set_focus();
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            commands::core_health,
            commands::resolve_link,
            commands::submit_download,
            commands::cancel_job,
            commands::queue_page,
            commands::pick_cookie_file,
            commands::export_resources,
            commands::reveal_download,
            commands::open_douyin_video
        ])
        .build(context);
    let cleanup = Arc::clone(&supervisor);
    let result = app.map(|app| {
        app.run_return(move |_, event| {
            if matches!(
                event,
                tauri::RunEvent::Exit | tauri::RunEvent::ExitRequested { .. }
            ) {
                cleanup.shutdown();
            }
        });
    });
    supervisor.shutdown();
    result.expect("error while running litchi-download desktop");
}

#[cfg(all(test, target_os = "macos"))]
mod tests {
    use super::*;
    use std::ffi::OsString;

    #[test]
    fn reveal_open_args_always_use_reveal_flag_for_files_and_directories() {
        for target in ["/tmp/litchi/job/clip.mp4", "/tmp/litchi/job-dir"] {
            assert_eq!(
                reveal_open_args(Path::new(target)),
                vec![OsString::from("-R"), OsString::from(target)]
            );
        }
    }
}
