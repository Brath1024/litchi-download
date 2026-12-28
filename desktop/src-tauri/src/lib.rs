//! Tauri 2 shell exposing a narrow typed command surface over the Python core REST API.

use litchi_desktop_host::{CoreClient, CoreConfig, QueueStore};
use litchi_desktop_model::{BridgeError, HealthSummary, JobPage, Metadata, Task};
use std::sync::Arc;
use std::time::Duration;
use tauri::{Manager, State};

pub struct AppState {
    core: Arc<Result<CoreClient, BridgeError>>,
    queue: Arc<QueueStore>,
}

impl AppState {
    pub fn from_env() -> Self {
        let core = CoreConfig::from_env().map(CoreClient::new);
        Self {
            core: Arc::new(core),
            queue: Arc::new(QueueStore::new()),
        }
    }

    pub fn queue_store(&self) -> Arc<QueueStore> {
        Arc::clone(&self.queue)
    }

    fn client(&self) -> Result<CoreClient, BridgeError> {
        self.core.as_ref().clone()
    }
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
    pub async fn core_health(state: State<'_, AppState>) -> Result<HealthSummary, BridgeError> {
        let client = state.client()?;
        blocking(move || client.health()).await
    }

    #[tauri::command]
    pub async fn resolve_link(
        state: State<'_, AppState>,
        url: String,
    ) -> Result<Metadata, BridgeError> {
        let client = state.client()?;
        blocking(move || client.resolve(&url)).await
    }

    #[tauri::command]
    pub async fn submit_download(
        state: State<'_, AppState>,
        url: String,
        format: Option<String>,
    ) -> Result<Task, BridgeError> {
        let client = state.client()?;
        let queue = Arc::clone(&state.queue);
        blocking(move || {
            let task = client.submit_download(&url, format.as_deref())?;
            queue.upsert(task.clone());
            Ok(task)
        })
        .await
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
    tauri::Builder::default()
        .manage(AppState::from_env())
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
            commands::queue_page
        ])
        .run(context)
        .expect("error while running litchi-download desktop");
}
