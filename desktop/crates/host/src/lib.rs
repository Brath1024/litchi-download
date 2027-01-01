//! Restricted loopback client and queue cache for the Tauri host.
//!
//! Only the core REST origin configured at process start (`http://127.0.0.1:<port>`)
//! is reachable; the bearer token stays in the host process and is never serialized.

use litchi_desktop_model::{
    task_query_offset, validate_cookie_source, validate_format, validate_job_id, validate_url,
    BridgeError, HealthSummary, JobPage, Task,
};
use serde::de::DeserializeOwned;
use std::collections::HashMap;
use std::fmt;
use std::io::Read;
use std::sync::Mutex;
use std::time::Duration;

pub const CORE_URL_ENV: &str = "LITCHI_DESKTOP_CORE_URL";
pub const TOKEN_ENV: &str = "LITCHI_REST_TOKEN";
pub const DEFAULT_CORE_URL: &str = "http://127.0.0.1:8765";
pub const MIN_TOKEN_LEN: usize = 32;
const MAX_RESPONSE_BYTES: u64 = 4 * 1024 * 1024;
const REQUEST_TIMEOUT_SECS: u64 = 20;

#[derive(Clone, PartialEq, Eq)]
pub struct CoreConfig {
    base_url: String,
    token: String,
}

impl fmt::Debug for CoreConfig {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("CoreConfig")
            .field("base_url", &self.base_url)
            .field("token", &"<redacted>")
            .finish()
    }
}

impl CoreConfig {
    pub fn from_env() -> Result<Self, BridgeError> {
        let base = std::env::var(CORE_URL_ENV).ok();
        let token = std::env::var(TOKEN_ENV).ok();
        Self::from_values(base.as_deref(), token.as_deref())
    }

    pub fn from_values(base: Option<&str>, token: Option<&str>) -> Result<Self, BridgeError> {
        let base = validate_loopback_base(base.unwrap_or(DEFAULT_CORE_URL))?;
        let token = token.unwrap_or_default();
        let token_ok = token.len() >= MIN_TOKEN_LEN
            && !token
                .chars()
                .any(|c| c.is_whitespace() || (c as u32) < 0x20 || c == '\u{7f}');
        if !token_ok {
            return Err(BridgeError::new(
                "core_not_configured",
                format!("{TOKEN_ENV} must be at least {MIN_TOKEN_LEN} non-whitespace characters"),
            ));
        }
        Ok(Self {
            base_url: base,
            token: token.to_string(),
        })
    }

    pub fn base_url(&self) -> &str {
        &self.base_url
    }
}

/// Accepts only `http://127.0.0.1:<explicit-port>` with no path, query, fragment or credentials.
pub fn validate_loopback_base(raw: &str) -> Result<String, BridgeError> {
    let invalid = || {
        BridgeError::new(
            "invalid_core_url",
            format!("{CORE_URL_ENV} must be http://127.0.0.1:<port>"),
        )
    };
    if raw.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return Err(invalid());
    }
    let candidate = raw.trim_end_matches('/');
    if candidate.is_empty()
        || candidate.len() > 64
        || candidate.contains('@')
        || candidate.contains('?')
        || candidate.contains('#')
    {
        return Err(invalid());
    }
    let rest = candidate.strip_prefix("http://").ok_or_else(invalid)?;
    if rest.contains('/') {
        return Err(invalid());
    }
    let (host, port) = rest.rsplit_once(':').ok_or_else(invalid)?;
    if host != "127.0.0.1" {
        return Err(BridgeError::new(
            "invalid_core_url",
            format!("{CORE_URL_ENV} must target the loopback host 127.0.0.1"),
        ));
    }
    if port.is_empty() || !port.chars().all(|c| c.is_ascii_digit()) {
        return Err(invalid());
    }
    let port: u32 = port.parse().map_err(|_| invalid())?;
    if port == 0 || port > 65535 {
        return Err(invalid());
    }
    Ok(format!("http://127.0.0.1:{port}"))
}

#[derive(Clone)]
pub struct CoreClient {
    config: CoreConfig,
    agent: ureq::Agent,
}

impl fmt::Debug for CoreClient {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.debug_struct("CoreClient")
            .field("config", &self.config)
            .finish()
    }
}

impl CoreClient {
    pub fn from_env() -> Result<Self, BridgeError> {
        Ok(Self::new(CoreConfig::from_env()?))
    }

    pub fn new(config: CoreConfig) -> Self {
        let agent = ureq::AgentBuilder::new()
            .redirects(0)
            .timeout(Duration::from_secs(REQUEST_TIMEOUT_SECS))
            .build();
        Self { config, agent }
    }

    pub fn base_url(&self) -> &str {
        self.config.base_url()
    }

    fn request<T: DeserializeOwned>(
        &self,
        method: &str,
        path: &str,
        body: Option<String>,
    ) -> Result<T, BridgeError> {
        let url = format!("{}{}", self.config.base_url, path);
        let request = self
            .agent
            .request(method, &url)
            .set("Accept", "application/json")
            .set("Authorization", &format!("Bearer {}", self.config.token));
        let result = match body {
            Some(body) => request
                .set("Content-Type", "application/json")
                .send_string(&body),
            None => request.call(),
        };
        match result {
            Ok(response) => {
                let mut raw = Vec::new();
                response
                    .into_reader()
                    .take(MAX_RESPONSE_BYTES)
                    .read_to_end(&mut raw)
                    .map_err(|_| {
                        BridgeError::new("invalid_response", "could not read core response")
                    })?;
                serde_json::from_slice::<T>(&raw).map_err(|_| {
                    BridgeError::new("invalid_response", "core returned unexpected JSON")
                })
            }
            Err(ureq::Error::Status(status, response)) => {
                let mut raw = Vec::new();
                let _ = response.into_reader().take(64 * 1024).read_to_end(&mut raw);
                let parsed = serde_json::from_slice::<ErrorEnvelope>(&raw).ok();
                if let Some(error) = parsed.and_then(|envelope| envelope.error) {
                    return Err(BridgeError::new(
                        &error.code,
                        sanitize_message(&error.message),
                    ));
                }
                Err(BridgeError::new(
                    "core_http_error",
                    format!("core returned HTTP {status}"),
                ))
            }
            Err(_) => Err(BridgeError::new(
                "core_unavailable",
                "could not reach the loopback core service",
            )),
        }
    }

    pub fn health(&self) -> Result<HealthSummary, BridgeError> {
        self.request("GET", "/health", None)
    }

    pub fn resolve(&self, url: &str) -> Result<litchi_desktop_model::Metadata, BridgeError> {
        self.resolve_with_cookies(url, None, None)
    }

    pub fn resolve_with_cookies(
        &self,
        url: &str,
        cookies_from_browser: Option<&str>,
        cookies_file: Option<&str>,
    ) -> Result<litchi_desktop_model::Metadata, BridgeError> {
        let url = validate_url(url)?;
        let (browser, file) = validate_cookie_source(cookies_from_browser, cookies_file)?;
        let mut payload = serde_json::Map::new();
        payload.insert("includeMediaUrls".into(), serde_json::Value::Bool(true));
        payload.insert("url".to_string(), serde_json::Value::String(url));
        if let Some(browser) = browser {
            payload.insert(
                "cookiesFromBrowser".to_string(),
                serde_json::Value::String(browser),
            );
        }
        if let Some(file) = file {
            payload.insert("cookiesFile".to_string(), serde_json::Value::String(file));
        }
        let body = serde_json::Value::Object(payload).to_string();
        self.request("POST", "/v1/resolve", Some(body))
    }

    pub fn submit_download(&self, url: &str, format: Option<&str>) -> Result<Task, BridgeError> {
        self.submit_download_with_cookies(url, format, None, None)
    }

    pub fn submit_download_with_cookies(
        &self,
        url: &str,
        format: Option<&str>,
        cookies_from_browser: Option<&str>,
        cookies_file: Option<&str>,
    ) -> Result<Task, BridgeError> {
        let url = validate_url(url)?;
        let selector = validate_format(format)?;
        let (browser, file) = validate_cookie_source(cookies_from_browser, cookies_file)?;
        let mut payload = serde_json::Map::new();
        payload.insert("url".to_string(), serde_json::Value::String(url));
        if format.is_some() {
            payload.insert("format".to_string(), serde_json::Value::String(selector));
        }
        if let Some(browser) = browser {
            payload.insert(
                "cookiesFromBrowser".to_string(),
                serde_json::Value::String(browser),
            );
        }
        if let Some(file) = file {
            payload.insert("cookiesFile".to_string(), serde_json::Value::String(file));
        }
        let body = serde_json::Value::Object(payload).to_string();
        self.request("POST", "/v1/downloads", Some(body))
    }

    pub fn job_status(&self, job_id: &str) -> Result<Task, BridgeError> {
        let job_id = validate_job_id(job_id)?;
        self.request("GET", &format!("/v1/jobs/{job_id}"), None)
    }

    pub fn cancel_job(&self, job_id: &str) -> Result<Task, BridgeError> {
        let job_id = validate_job_id(job_id)?;
        self.request(
            "POST",
            &format!("/v1/jobs/{job_id}/cancel"),
            Some("{}".to_string()),
        )
    }
}

#[derive(serde::Deserialize)]
struct ErrorEnvelope {
    error: Option<BridgeError>,
}

fn sanitize_message(message: &str) -> String {
    let cleaned: String = message
        .chars()
        .filter(|c| !c.is_control())
        .collect::<String>()
        .trim()
        .chars()
        .take(500)
        .collect();
    if cleaned.is_empty() {
        "operation failed".to_string()
    } else {
        cleaned
    }
}

#[derive(Default)]
struct QueueInner {
    order: Vec<String>,
    jobs: HashMap<String, Task>,
    revision: u64,
}

/// Host-side view cache; Python core remains the source of truth via `poll_active`.
#[derive(Default)]
pub struct QueueStore {
    inner: Mutex<QueueInner>,
}

impl QueueStore {
    pub fn new() -> Self {
        Self::default()
    }

    pub fn upsert(&self, task: Task) -> bool {
        let mut inner = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let changed = inner
            .jobs
            .get(&task.id)
            .map(|existing| existing != &task)
            .unwrap_or(true);
        if !changed {
            return false;
        }
        if !inner.jobs.contains_key(&task.id) {
            inner.order.insert(0, task.id.clone());
        }
        inner.jobs.insert(task.id.clone(), task);
        inner.revision = inner.revision.wrapping_add(1);
        true
    }

    pub fn total(&self) -> usize {
        self.inner
            .lock()
            .unwrap_or_else(|e| e.into_inner())
            .order
            .len()
    }

    pub fn task(&self, job_id: &str) -> Option<Task> {
        let inner = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        inner.jobs.get(job_id).cloned()
    }

    pub fn page(&self, offset: usize, limit: usize) -> Result<JobPage, BridgeError> {
        let (offset, limit) = task_query_offset(offset, limit)?;
        let inner = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        let total = inner.order.len();
        let items = inner
            .order
            .iter()
            .skip(offset)
            .take(limit)
            .filter_map(|id| inner.jobs.get(id).cloned())
            .collect();
        Ok(JobPage {
            offset,
            limit,
            total,
            items,
            revision: inner.revision,
        })
    }

    pub fn active_ids(&self) -> Vec<String> {
        let inner = self.inner.lock().unwrap_or_else(|e| e.into_inner());
        inner
            .order
            .iter()
            .filter_map(|id| inner.jobs.get(id))
            .filter(|task| task.is_active())
            .map(|task| task.id.clone())
            .collect()
    }
}

/// One bounded polling pass; only non-terminal jobs are queried.
pub fn poll_active(client: &CoreClient, store: &QueueStore) -> usize {
    let mut updated = 0;
    for job_id in store.active_ids() {
        if let Ok(task) = client.job_status(&job_id) {
            if store.upsert(task) {
                updated += 1;
            }
        }
    }
    updated
}

#[cfg(test)]
mod tests {
    use super::*;
    use litchi_desktop_model::{TaskPayload, TaskStatus};

    const TOKEN: &str = "0123456789abcdef0123456789abcdef0123456789abcdef";

    fn task(id: &str, status: TaskStatus, progress: f64) -> Task {
        Task {
            id: id.to_string(),
            kind: "download".to_string(),
            status,
            progress,
            error: None,
            created_at: "2026-12-28T00:00:00+00:00".to_string(),
            updated_at: "2026-12-28T00:00:00+00:00".to_string(),
            payload: TaskPayload {
                url: "http://127.0.0.1:8000/clip.mp4".to_string(),
                output_dir: "/tmp/litchi/x".to_string(),
                format_selector: "best".to_string(),
                manifest: None,
            },
        }
    }

    #[test]
    fn config_requires_loopback_and_never_prints_token() {
        let config = CoreConfig::from_values(Some("http://127.0.0.1:8765/"), Some(TOKEN)).unwrap();
        assert_eq!(config.base_url(), "http://127.0.0.1:8765");
        let debug = format!("{config:?}");
        assert!(!debug.contains(TOKEN));
        let client = CoreClient::new(config);
        assert!(!format!("{client:?}").contains(TOKEN));

        for bad_base in [
            "https://127.0.0.1:8765",
            "http://localhost:8765",
            "http://127.0.0.1",
            "http://127.0.0.1:8765/v1",
            "http://127.0.0.1:8765?x=1",
            "http://127.0.0.1:0",
            "http://user@127.0.0.1:8765",
            "http://127.0.0.1:8765\n",
        ] {
            let err = CoreConfig::from_values(Some(bad_base), Some(TOKEN)).expect_err(bad_base);
            assert!(!err.message.contains(TOKEN));
        }
        for bad_token in [
            None,
            Some(""),
            Some("short"),
            Some("0123456789abcdef0123456789abcdef "),
        ] {
            let err = CoreConfig::from_values(Some("http://127.0.0.1:8765"), bad_token)
                .expect_err("token must be rejected");
            assert_eq!(err.code, "core_not_configured");
        }
        assert_eq!(
            CoreConfig::from_values(None, Some(TOKEN))
                .unwrap()
                .base_url(),
            "http://127.0.0.1:8765"
        );
    }

    #[test]
    fn queue_store_orders_pages_and_tracks_revision() {
        let store = QueueStore::new();
        assert!(store.upsert(task("a", TaskStatus::Queued, 0.0)));
        assert!(!store.upsert(task("a", TaskStatus::Queued, 0.0)));
        assert!(store.upsert(task("b", TaskStatus::Running, 0.25)));
        let page = store.page(0, 10).unwrap();
        assert_eq!(page.total, 2);
        assert_eq!(page.revision, 2);
        assert_eq!(
            page.items.iter().map(|t| t.id.as_str()).collect::<Vec<_>>(),
            vec!["b", "a"]
        );
        assert_eq!(store.active_ids(), vec!["b", "a"]);
        assert!(store.upsert(task("a", TaskStatus::Succeeded, 1.0)));
        assert_eq!(store.active_ids(), vec!["b"]);
        assert_eq!(store.page(1, 1).unwrap().items[0].id, "a");
        assert_eq!(store.page(10, 1).unwrap().items.len(), 0);
        assert_eq!(store.page(0, 0).unwrap_err().code, "invalid_page");
        assert_eq!(store.page(0, 201).unwrap_err().code, "invalid_page");
    }
}
