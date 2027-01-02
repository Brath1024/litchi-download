//! Hidden-window native WebView verification host for the Tauri 2 shell.
//!
//! The window is created with `visible: false` and `focus: false`; the app runs
//! with activation policy Accessory and never calls show/focus. It drives the
//! real bundled Rust/WASM page through real Tauri IPC against the Python core.

use litchi_desktop_host::{CoreClient, QueueStore};
use litchi_desktop_model::{BridgeError, Task, TaskPayload, TaskStatus};
use litchi_desktop_shell::AppState;
use serde_json::{json, Value};
use std::process::Command;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tauri::{Manager, State};

#[derive(Clone)]
struct CancelIpcRecord {
    started: Instant,
    ended: Instant,
    status: Option<String>,
    progress: Option<f64>,
    error: Option<String>,
}

#[derive(Clone, Default)]
struct CancelTrace {
    inner: Arc<Mutex<Option<CancelIpcRecord>>>,
}

impl CancelTrace {
    fn clear(&self) {
        *self.inner.lock().unwrap_or_else(|err| err.into_inner()) = None;
    }

    fn take(&self) -> Option<CancelIpcRecord> {
        self.inner
            .lock()
            .unwrap_or_else(|err| err.into_inner())
            .take()
    }
}

#[derive(Clone, Default)]
struct RevealTrace {
    inner: Arc<Mutex<Option<String>>>,
}

impl RevealTrace {
    fn clear(&self) {
        *self.inner.lock().unwrap_or_else(|err| err.into_inner()) = None;
    }

    fn take(&self) -> Option<String> {
        self.inner
            .lock()
            .unwrap_or_else(|err| err.into_inner())
            .take()
    }
}

#[tauri::command]
fn reveal_download(
    state: State<'_, AppState>,
    trace: State<'_, RevealTrace>,
    job_id: String,
) -> Result<(), BridgeError> {
    let queue = state.queue_store();
    let target = litchi_desktop_shell::reveal_target_from_queue(&queue, &job_id)?;
    *trace.inner.lock().unwrap_or_else(|err| err.into_inner()) =
        Some(target.to_string_lossy().to_string());
    Ok(())
}

#[tauri::command]
fn open_douyin_video(url: String) -> Result<(), BridgeError> {
    litchi_desktop_model::validate_douyin_open_url(&url).map(|_| ())
}

#[tauri::command]
async fn cancel_job(
    state: State<'_, AppState>,
    trace: State<'_, CancelTrace>,
    job_id: String,
) -> Result<Task, BridgeError> {
    let started = Instant::now();
    let result = litchi_desktop_shell::commands::cancel_job_impl(&state, job_id).await;
    let ended = Instant::now();
    let (status, progress, error) = match &result {
        Ok(task) => (
            serde_json::to_value(&task.status)
                .ok()
                .and_then(|value| value.as_str().map(str::to_string)),
            Some(task.progress),
            None,
        ),
        Err(err) => (None, None, Some(format!("{}: {}", err.code, err.message))),
    };
    *trace.inner.lock().unwrap_or_else(|err| err.into_inner()) = Some(CancelIpcRecord {
        started,
        ended,
        status,
        progress,
        error,
    });
    result
}

fn rel_ms(instant: Instant, base: Instant) -> f64 {
    if instant >= base {
        instant.duration_since(base).as_secs_f64() * 1000.0
    } else {
        -(base.duration_since(instant).as_secs_f64() * 1000.0)
    }
}

#[tauri::command]
fn headless_seed_queue(state: State<'_, AppState>, count: usize) -> Result<usize, String> {
    let store = state.queue_store();
    let capped = count.min(10_000);
    for index in 0..capped {
        let status = match index % 3 {
            0 => TaskStatus::Succeeded,
            1 => TaskStatus::Canceled,
            _ => TaskStatus::Failed,
        };
        store.upsert(Task {
            id: format!("seed-{index:05}"),
            kind: "download".to_string(),
            status,
            progress: if status == TaskStatus::Succeeded {
                1.0
            } else {
                0.0
            },
            error: if status == TaskStatus::Failed {
                Some("seeded failure".to_string())
            } else {
                None
            },
            created_at: "2026-12-28T00:00:00+00:00".to_string(),
            updated_at: "2026-12-28T00:00:00+00:00".to_string(),
            payload: TaskPayload {
                url: format!("http://127.0.0.1:8000/seed-{index}.mp4"),
                output_dir: format!("/tmp/litchi/seed-{index}"),
                format_selector: "bestvideo*+bestaudio/best".to_string(),
                manifest: None,
            },
        });
    }
    Ok(store.total())
}

async fn js_timeout<T: Into<String>>(
    webview: &tauri::WebviewWindow,
    script: T,
    timeout: Duration,
) -> Result<Value, String> {
    let (tx, rx) = tokio::sync::oneshot::channel();
    let tx = std::sync::Arc::new(std::sync::Mutex::new(Some(tx)));
    let callback_tx = std::sync::Arc::clone(&tx);
    webview
        .eval_with_callback(script.into(), move |result| {
            if let Some(sender) = callback_tx
                .lock()
                .unwrap_or_else(|err| err.into_inner())
                .take()
            {
                let _ = sender.send(result);
            }
        })
        .map_err(|err| err.to_string())?;
    let raw = tokio::time::timeout(timeout, rx)
        .await
        .map_err(|_| "eval callback timed out".to_string())?
        .map_err(|_| "eval callback closed".to_string())?;
    serde_json::from_str::<Value>(&raw).or_else(|_| Ok(Value::String(raw)))
}

async fn js<T: Into<String>>(webview: &tauri::WebviewWindow, script: T) -> Result<Value, String> {
    js_timeout(webview, script, Duration::from_millis(800)).await
}

async fn wait_js<F>(
    webview: &tauri::WebviewWindow,
    script: &str,
    timeout: Duration,
    mut predicate: F,
) -> Result<Value, String>
where
    F: FnMut(&Value) -> bool,
{
    let deadline = Instant::now() + timeout;
    let mut last = Value::Null;
    while Instant::now() < deadline {
        match js(webview, script).await {
            Ok(value) => {
                if predicate(&value) {
                    return Ok(value);
                }
                last = value;
            }
            Err(err) => last = Value::String(err),
        }
        tokio::time::sleep(Duration::from_millis(20)).await;
    }
    Err(format!("timeout waiting for page condition; last={last}"))
}

fn js_string(value: &str) -> String {
    serde_json::to_string(value).unwrap_or_else(|_| "\"\"".to_string())
}

fn rss_kb() -> Option<u64> {
    let pid = std::process::id().to_string();
    let output = Command::new("ps")
        .args(["-o", "rss=", "-p", &pid])
        .output()
        .ok()?;
    if !output.status.success() {
        return None;
    }
    String::from_utf8_lossy(&output.stdout).trim().parse().ok()
}

fn percentile(sorted: &[f64], pct: f64) -> Option<f64> {
    if sorted.is_empty() {
        return None;
    }
    let idx = ((sorted.len() - 1) as f64 * pct).round() as usize;
    sorted.get(idx).copied()
}

fn stats(samples: &[f64]) -> Value {
    let mut sorted = samples.to_vec();
    sorted.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let mean = if samples.is_empty() {
        None
    } else {
        Some(samples.iter().sum::<f64>() / samples.len() as f64)
    };
    json!({
        "n": samples.len(),
        "samples": samples,
        "min_ms": sorted.first().copied(),
        "p50_ms": percentile(&sorted, 0.50),
        "p95_ms": percentile(&sorted, 0.95),
        "max_ms": sorted.last().copied(),
        "mean_ms": mean,
    })
}

async fn click_and_wait_error(
    webview: &tauri::WebviewWindow,
    input: &str,
    expected: &str,
    timeout: Duration,
) -> Result<String, String> {
    let script = format!(
        r##"(() => {{
          const input = document.getElementById("url-input");
          input.value = {input};
          document.getElementById("resolve-form").dispatchEvent(new Event("submit", {{ bubbles: true, cancelable: true }}));
          return true;
        }})()"##,
        input = js_string(input)
    );
    js(webview, script).await?;
    let wait = r##"(() => {
      const box = document.getElementById("resolve-error");
      return {
        hidden: box.hidden,
        text: box.textContent,
        metaHidden: document.getElementById("meta-card").hidden,
        resolveDisabled: document.getElementById("resolve-btn").disabled
      };
    })()"##;
    let expected_owned = expected.to_string();
    let result = wait_js(webview, wait, timeout, move |value| {
        !value["hidden"].as_bool().unwrap_or(true)
            && value["text"]
                .as_str()
                .map(|text| text.contains(&expected_owned))
                .unwrap_or(false)
    })
    .await?;
    let text = result["text"].as_str().unwrap_or_default().to_string();
    if !result["metaHidden"].as_bool().unwrap_or(false) {
        return Err(format!("meta card should be hidden on error: {result}"));
    }
    if result["resolveDisabled"].as_bool().unwrap_or(true) {
        return Err(format!(
            "resolve button stayed disabled after error: {result}"
        ));
    }
    Ok(text)
}

async fn run_full(
    webview: &tauri::WebviewWindow,
    started: Instant,
    startup_ms: f64,
    rss_ready_kb: Option<u64>,
    ready_probe: &Value,
    core_client: Option<CoreClient>,
    queue_store: Arc<QueueStore>,
    cancel_trace: CancelTrace,
    reveal_trace: RevealTrace,
) -> Result<Value, String> {
    let fixture = std::env::var("LITCHI_HEADLESS_FIXTURE_URL")
        .map_err(|_| "LITCHI_HEADLESS_FIXTURE_URL is required in full mode".to_string())?;
    let clip_url = format!("{}/clip.mp4", fixture.trim_end_matches('/'));
    let slow_url = format!("{}/slow.mp4", fixture.trim_end_matches('/'));
    let missing_url = format!("{}/missing.mp4", fixture.trim_end_matches('/'));
    let flaky_url = format!(
        "{}/flaky-{}.mp4",
        fixture.trim_end_matches('/'),
        std::process::id()
    );

    let initial = js(
        webview,
        r##"(() => ({
          pill: document.getElementById("core-pill").textContent,
          detail: document.getElementById("core-detail").textContent,
          queueEmptyVisible: !document.getElementById("queue-empty").hidden,
          queueScrollHidden: document.getElementById("queue-scroll").hidden,
          resolveEmptyVisible: !document.getElementById("resolve-empty").hidden,
          collectionVisible: !document.getElementById("collection").hidden,
          noAssetsText: document.getElementById("no-assets").textContent,
          metaHidden: document.getElementById("meta-card").hidden,
          queueCount: document.getElementById("queue-count").textContent
        }))()"##,
    )
    .await?;
    if !initial["queueEmptyVisible"].as_bool().unwrap_or(false)
        || !initial["queueScrollHidden"].as_bool().unwrap_or(false)
        || !initial["resolveEmptyVisible"].as_bool().unwrap_or(false)
        || !initial["collectionVisible"].as_bool().unwrap_or(false)
        || !initial["noAssetsText"]
            .as_str()
            .map(|text| text.contains("暂无采集内容"))
            .unwrap_or(false)
        || !initial["metaHidden"].as_bool().unwrap_or(false)
    {
        return Err(format!("initial empty state mismatch: {initial}"));
    }

    // Error paths: local validation, then real core resolve failure.
    let empty_error =
        click_and_wait_error(webview, "   ", "链接格式无效", Duration::from_secs(3)).await?;
    let scheme_error = click_and_wait_error(
        webview,
        "ftp://example.com/a.mp4",
        "链接格式无效",
        Duration::from_secs(3),
    )
    .await?;
    let resolve_error =
        click_and_wait_error(webview, &missing_url, "内容不存在", Duration::from_secs(25)).await?;
    if resolve_error.contains("HTTP Error") || resolve_error.contains("download_failed") {
        return Err(format!(
            "resolve error still exposes raw upstream/code text: {resolve_error}"
        ));
    }
    let error_retry_state = js(
        webview,
        r##"(() => ({
          retryHidden: document.getElementById("resolve-retry-btn").hidden,
          retryText: document.getElementById("resolve-retry-btn").textContent
        }))()"##,
    )
    .await?;
    if error_retry_state["retryHidden"].as_bool().unwrap_or(true) {
        return Err(format!(
            "resolve retry button should be visible after failure: {error_retry_state}"
        ));
    }

    // Resolve success + format selection + real download via real core.
    let resolve_script = format!(
        r##"(() => {{
          const input = document.getElementById("url-input");
          input.value = {};
          document.getElementById("resolve-form").dispatchEvent(new Event("submit", {{ bubbles: true, cancelable: true }}));
          return {{
            progressVisible: !document.getElementById("resolve-progress").hidden,
            emptyHidden: document.getElementById("resolve-empty").hidden,
            resolveDisabled: document.getElementById("resolve-btn").disabled,
            buttonText: document.getElementById("resolve-btn").textContent
          }};
        }})()"##,
        js_string(&clip_url)
    );
    let resolve_progress_probe = js(webview, resolve_script).await?;
    if !resolve_progress_probe["progressVisible"]
        .as_bool()
        .unwrap_or(false)
        || !resolve_progress_probe["emptyHidden"]
            .as_bool()
            .unwrap_or(false)
        || !resolve_progress_probe["resolveDisabled"]
            .as_bool()
            .unwrap_or(false)
        || !resolve_progress_probe["buttonText"]
            .as_str()
            .map(|text| text.contains("解析中"))
            .unwrap_or(false)
    {
        return Err(format!(
            "resolve in-progress state not visible: {resolve_progress_probe}"
        ));
    }
    let meta_wait = r##"(() => {
      const card = document.getElementById("meta-card");
      const select = document.getElementById("format-select");
      return {
        hidden: card.hidden,
        mediaUrl: document.querySelector("#resources .media input")?.value,
        title: document.getElementById("meta-title").textContent,
        meta: document.getElementById("meta-meta").textContent,
        options: Array.from(select.options).map((o) => ({ value: o.value, text: o.textContent })),
        errorHidden: document.getElementById("resolve-error").hidden,
        resolveEmptyHidden: document.getElementById("resolve-empty").hidden
      };
    })()"##;
    let resolved = wait_js(webview, meta_wait, Duration::from_secs(25), |value| {
        !value["hidden"].as_bool().unwrap_or(true)
            && value["title"]
                .as_str()
                .map(|t| !t.is_empty())
                .unwrap_or(false)
    })
    .await?;
    if resolved["mediaUrl"].as_str() != Some(&clip_url) {
        return Err("collected media URL does not match the fixture".to_string());
    }
    if resolved["title"].as_str() != Some("clip") {
        return Err(format!("unexpected resolve title: {resolved}"));
    }
    let options = resolved["options"].as_array().cloned().unwrap_or_default();
    if options.len() < 2 {
        return Err(format!(
            "expected default + at least one format: {resolved}"
        ));
    }
    let chosen_format = options
        .iter()
        .skip(1)
        .find_map(|option| option["value"].as_str().filter(|v| !v.is_empty()))
        .ok_or_else(|| format!("no selectable format in {resolved}"))?
        .to_string();
    let submit_script = format!(
        r##"(() => {{
          const select = document.getElementById("format-select");
          select.value = {};
          window.__downloadStart = performance.now();
          document.getElementById("download-btn").click();
          return true;
        }})()"##,
        js_string(&chosen_format)
    );
    js(webview, submit_script).await?;
    let row_wait = r##"(() => {
      const rows = Array.from(document.querySelectorAll("#queue-rows .queue-row[data-job-id]"));
      const row = rows[0];
      if (!row) return { ready: false };
      const badge = row.querySelector(".badge");
      return {
        ready: true,
        queueCount: document.getElementById("queue-count").textContent,
        badge: badge ? badge.textContent : null,
        text: row.textContent,
        error: row.querySelector(".row-sub.error-text")?.textContent || null,
        elapsedMs: performance.now() - window.__downloadStart,
        cancelButtons: document.querySelectorAll(".cancel-btn").length,
        revealButtons: document.querySelectorAll(".reveal-btn").length,
        revealText: row.querySelector(".reveal-btn")?.textContent || null,
        statusLine: document.getElementById("download-status").textContent,
        statusHidden: document.getElementById("download-status").hidden
      };
    })()"##;
    let downloaded = wait_js(webview, row_wait, Duration::from_secs(35), |value| {
        value["badge"].as_str() == Some("已完成") || value["badge"].as_str() == Some("失败")
    })
    .await?;
    if downloaded["badge"].as_str() != Some("已完成") {
        return Err(format!("download job did not succeed: {downloaded}"));
    }
    if !downloaded["text"]
        .as_str()
        .map(|text| text.contains("已保存 1 个文件"))
        .unwrap_or(false)
    {
        return Err(format!(
            "succeeded row missing manifest summary: {downloaded}"
        ));
    }
    if downloaded["revealText"].as_str() != Some("在访达中显示") {
        return Err(format!(
            "succeeded row missing Finder reveal button: {downloaded}"
        ));
    }
    reveal_trace.clear();
    js(
        webview,
        r##"(() => {
          const button = document.querySelector(".reveal-btn");
          if (!button) return false;
          button.click();
          return true;
        })()"##,
    )
    .await?;
    let reveal_state = wait_js(
        webview,
        r##"(() => ({
          notice: document.getElementById("download-status").textContent,
          queueErrorHidden: document.getElementById("queue-error").hidden,
          queueError: document.getElementById("queue-error").textContent
        }))()"##,
        Duration::from_secs(5),
        |value| {
            value["notice"]
                .as_str()
                .map(|text| text.contains("已在访达中显示保存位置"))
                .unwrap_or(false)
        },
    )
    .await?;
    let reveal_target = reveal_trace.take();
    let Some(reveal_target) = reveal_target else {
        return Err(format!(
            "reveal_download IPC was not recorded: {reveal_state}"
        ));
    };
    if !std::path::Path::new(&reveal_target).is_file() {
        return Err(format!(
            "reveal target should be an existing saved file: {reveal_target}"
        ));
    }
    if reveal_target.ends_with("manifest.json") || !reveal_target.ends_with(".mp4") {
        return Err(format!("unexpected reveal target: {reveal_target}"));
    }

    // Failed download shows actionable Chinese error, then retries without re-resolving.
    let flaky_resolve = format!(
        r##"(() => {{
          const input = document.getElementById("url-input");
          input.value = {};
          document.getElementById("resolve-form").dispatchEvent(new Event("submit", {{ bubbles: true, cancelable: true }}));
          return true;
        }})()"##,
        js_string(&flaky_url)
    );
    js(webview, flaky_resolve).await?;
    let flaky_meta = wait_js(webview, meta_wait, Duration::from_secs(25), |value| {
        !value["hidden"].as_bool().unwrap_or(true)
            && value["title"]
                .as_str()
                .map(|title| title.starts_with("flaky-"))
                .unwrap_or(false)
    })
    .await?;
    if flaky_meta["errorHidden"].as_bool().unwrap_or(false) != true {
        return Err(format!("flaky resolve should hide error: {flaky_meta}"));
    }
    js(
        webview,
        r##"(() => {
          document.getElementById("format-select").value = "";
          document.getElementById("download-btn").click();
          return true;
        })()"##,
    )
    .await?;
    let flaky_failed = wait_js(
        webview,
        r##"(() => {
          const rows = Array.from(document.querySelectorAll("#queue-rows .queue-row[data-job-id]"));
          const row = rows.find((r) => r.querySelector(".badge")?.textContent === "失败");
          if (!row) return { ready: false };
          const retry = row.querySelector(".retry-btn");
          return {
            ready: true,
            title: row.querySelector(".row-title")?.textContent || null,
            error: row.querySelector(".row-sub.error-text")?.textContent || null,
            rowText: row.textContent,
            retryText: retry ? retry.textContent : null,
            retryUrl: retry ? retry.getAttribute("data-url") : null,
            retryFormat: retry ? retry.getAttribute("data-format") : null
          };
        })()"##,
        Duration::from_secs(35),
        |value| value["ready"].as_bool().unwrap_or(false),
    )
    .await?;
    if flaky_failed["retryText"].as_str() != Some("重试下载") {
        return Err(format!("failed row missing retry button: {flaky_failed}"));
    }
    if flaky_failed["retryUrl"].as_str() != Some(flaky_url.as_str()) {
        return Err(format!(
            "retry button should keep original URL: {flaky_failed}"
        ));
    }
    let flaky_error = flaky_failed["error"]
        .as_str()
        .unwrap_or_default()
        .to_string();
    if !flaky_error.contains("内容不存在") || flaky_error.contains("HTTP Error") {
        return Err(format!(
            "failed row error is not actionable Chinese: {flaky_failed}"
        ));
    }
    js(
        webview,
        r##"(() => {
          const row = Array.from(document.querySelectorAll("#queue-rows .queue-row[data-job-id]")).find(
            (r) => r.querySelector(".badge")?.textContent === "失败"
          );
          const button = row && row.querySelector(".retry-btn");
          if (!button) return false;
          button.click();
          return true;
        })()"##,
    )
    .await?;
    let flaky_retried = wait_js(
        webview,
        r##"(() => {
          const rows = Array.from(document.querySelectorAll("#queue-rows .queue-row[data-job-id]"));
          const failed = rows.find((r) => r.querySelector(".badge")?.textContent === "失败");
          const succeeded = rows.find(
            (r) =>
              r.querySelector(".badge")?.textContent === "已完成" &&
              (r.querySelector(".row-title")?.textContent || "").startsWith("flaky-")
          );
          return {
            ready: !!succeeded,
            failedStillVisible: !!failed,
            failedHasRetry: !!(failed && failed.querySelector(".retry-btn")),
            succeededText: succeeded ? succeeded.textContent : null,
            queueCount: document.getElementById("queue-count").textContent,
            notice: document.getElementById("download-status").textContent
          };
        })()"##,
        Duration::from_secs(35),
        |value| value["ready"].as_bool().unwrap_or(false),
    )
    .await?;
    if !flaky_retried["succeededText"]
        .as_str()
        .map(|text| text.contains("已保存 1 个文件"))
        .unwrap_or(false)
        || !flaky_retried["failedHasRetry"].as_bool().unwrap_or(false)
    {
        return Err(format!(
            "retry did not succeed as expected: {flaky_retried}"
        ));
    }

    // Progress observer for the slow job.
    js(
        webview,
        r##"(() => {
          window.__perf = { progress: [], startedAt: performance.now() };
          const root = document.getElementById("queue-rows");
          window.__obs = new MutationObserver(() => {
            const rows = Array.from(root.querySelectorAll(".queue-row[data-job-id]"));
            const running = rows.find((row) => row.querySelector(".badge")?.textContent === "下载中");
            const pct = running?.querySelector(".row-percent")?.textContent;
            if (!pct) return;
            const last = window.__perf.progress[window.__perf.progress.length - 1];
            if (!last || last.pct !== pct) {
              window.__perf.progress.push({ t: performance.now(), pct });
            }
          });
          window.__obs.observe(root, { subtree: true, childList: true, characterData: true, attributes: true });
          return true;
        })()"##,
    )
    .await?;

    // Slow job: resolve, submit default format, observe progress, cancel.
    let slow_resolve_script = format!(
        r##"(() => {{
          const input = document.getElementById("url-input");
          input.value = {};
          document.getElementById("resolve-form").dispatchEvent(new Event("submit", {{ bubbles: true, cancelable: true }}));
          return true;
        }})()"##,
        js_string(&slow_url)
    );
    js(webview, slow_resolve_script).await?;
    let slow_meta = wait_js(webview, meta_wait, Duration::from_secs(25), |value| {
        !value["hidden"].as_bool().unwrap_or(true) && value["title"].as_str() == Some("slow")
    })
    .await?;
    let slow_submit = r##"(() => {
      document.getElementById("format-select").value = "";
      document.getElementById("download-btn").click();
      return true;
    })()"##;
    js(webview, slow_submit).await?;
    let running_wait = r##"(() => {
      const rows = Array.from(document.querySelectorAll("#queue-rows .queue-row[data-job-id]"));
      const running = rows.find((row) => row.querySelector(".badge")?.textContent === "下载中");
      return {
        running: !!running,
        progressSamples: window.__perf ? window.__perf.progress.length : 0,
        cancelButtons: document.querySelectorAll(".cancel-btn").length,
        queueCount: document.getElementById("queue-count").textContent
      };
    })()"##;
    wait_js(webview, running_wait, Duration::from_secs(25), |value| {
        value["running"].as_bool().unwrap_or(false)
    })
    .await?;
    let progress_wait = r##"(() => ({
      count: window.__perf ? window.__perf.progress.length : 0,
      samples: window.__perf ? window.__perf.progress : []
    }))()"##;
    let progress_observed = match wait_js(
        webview,
        progress_wait,
        Duration::from_millis(2500),
        |value| value["count"].as_u64().unwrap_or(0) >= 4,
    )
    .await
    {
        Ok(value) => value,
        Err(_) => js(webview, progress_wait).await?,
    };
    let progress_samples = progress_observed["samples"]
        .as_array()
        .cloned()
        .unwrap_or_default();
    if progress_samples.len() < 2 {
        return Err(format!(
            "slow job did not produce enough progress samples: {progress_observed}"
        ));
    }
    let mut progress_intervals = Vec::new();
    let mut progress_snapshot = Vec::new();
    let mut previous: Option<f64> = None;
    for sample in &progress_samples {
        let t = sample["t"].as_f64();
        if let (Some(t), Some(prev)) = (t, previous) {
            progress_intervals.push(t - prev);
        }
        if let Some(t) = t {
            previous = Some(t);
        }
        progress_snapshot.push(sample.clone());
    }

    let cancel_target = js(
        webview,
        r##"(() => {
          const row = Array.from(document.querySelectorAll("#queue-rows .queue-row[data-job-id]")).find(
            (r) => r.querySelector(".badge")?.textContent === "下载中"
          );
          return { id: row ? row.dataset.jobId : null };
        })()"##,
    )
    .await?;
    let slow_job_id = cancel_target["id"]
        .as_str()
        .ok_or_else(|| format!("could not find running job id: {cancel_target}"))?
        .to_string();
    cancel_trace.clear();
    let core_terminal: Arc<Mutex<Option<Instant>>> = Arc::new(Mutex::new(None));
    let host_terminal: Arc<Mutex<Option<Instant>>> = Arc::new(Mutex::new(None));
    let stop_polling = Arc::new(AtomicBool::new(false));
    let poll_thread =
        {
            let client = core_client;
            let store = Arc::clone(&queue_store);
            let job_id = slow_job_id.clone();
            let core_slot = Arc::clone(&core_terminal);
            let host_slot = Arc::clone(&host_terminal);
            let stop = Arc::clone(&stop_polling);
            std::thread::spawn(move || {
                let mut core_done = client.is_none();
                let mut host_done = false;
                while !stop.load(Ordering::Relaxed) && !(core_done && host_done) {
                    if !core_done {
                        if let Some(client) = &client {
                            if let Ok(task) = client.job_status(&job_id) {
                                if task.status == TaskStatus::Canceled {
                                    *core_slot.lock().unwrap_or_else(|err| err.into_inner()) =
                                        Some(Instant::now());
                                    core_done = true;
                                }
                            }
                        }
                    }
                    if !host_done {
                        if let Ok(page) = store.page(0, 20) {
                            if page.items.iter().any(|task| {
                                task.id == job_id && task.status == TaskStatus::Canceled
                            }) {
                                *host_slot.lock().unwrap_or_else(|err| err.into_inner()) =
                                    Some(Instant::now());
                                host_done = true;
                            }
                        }
                    }
                    std::thread::sleep(Duration::from_millis(2));
                }
            })
        };
    let cancel_script = r##"(() => {
      const t0 = performance.now();
      const btn = document.querySelector(".cancel-btn");
      if (!btn) { window.__perf.cancel = { clicked: false, done: true, ms: null }; return { clicked: false, clickAt: t0 }; }
      btn.click();
      window.__perf.cancel = { clicked: true, done: false, ms: null };
      const root = document.getElementById("queue-rows");
      let timeoutId = null;
      const finish = () => {
        if (window.__perf.cancel.done) return true;
        const badges = Array.from(root.querySelectorAll(".badge")).map((b) => b.textContent);
        if (badges.includes("已取消") && root.querySelectorAll(".cancel-btn").length === 0) {
          window.__perf.cancel.done = true;
          window.__perf.cancel.ms = performance.now() - t0;
          observer.disconnect();
          if (timeoutId !== null) clearTimeout(timeoutId);
          return true;
        }
        return false;
      };
      const observer = new MutationObserver(finish);
      observer.observe(root, { subtree: true, childList: true, characterData: true, attributes: true });
      timeoutId = setTimeout(() => {
        if (!window.__perf.cancel.done) {
          window.__perf.cancel.done = true;
          window.__perf.cancel.timeout = true;
          observer.disconnect();
        }
      }, 6000);
      finish();
      return { clicked: true, clickAt: t0 };
    })()"##;
    let click_anchor = Instant::now();
    let cancel_click = js(webview, cancel_script).await?;
    let click_eval_return = Instant::now();
    if !cancel_click["clicked"].as_bool().unwrap_or(false) {
        stop_polling.store(true, Ordering::SeqCst);
        let _ = poll_thread.join();
        return Err(format!("no cancel button to click: {cancel_click}"));
    }
    let cancel_wait = r##"(() => ({
      done: window.__perf?.cancel?.done || false,
      ms: window.__perf?.cancel?.ms ?? null,
      timeout: window.__perf?.cancel?.timeout || false,
      badges: Array.from(document.querySelectorAll(".queue-row .badge")).map((b) => b.textContent),
      cancelButtons: document.querySelectorAll(".cancel-btn").length,
      rows: Array.from(document.querySelectorAll("#queue-rows .queue-row[data-job-id]")).map((r) => r.textContent)
    }))()"##;
    let canceled = wait_js(webview, cancel_wait, Duration::from_secs(8), |value| {
        value["done"].as_bool().unwrap_or(false)
    })
    .await?;
    stop_polling.store(true, Ordering::SeqCst);
    let _ = poll_thread.join();
    if canceled["timeout"].as_bool().unwrap_or(false)
        || canceled["ms"].as_f64().is_none()
        || !canceled["badges"]
            .as_array()
            .map(|b| b.iter().any(|v| v.as_str() == Some("已取消")))
            .unwrap_or(false)
    {
        return Err(format!("cancel did not settle to canceled: {canceled}"));
    }
    let cancel_ms = canceled["ms"].as_f64();
    let click_est = click_anchor + (click_eval_return - click_anchor) / 2;
    let core_instant = *core_terminal.lock().unwrap_or_else(|err| err.into_inner());
    let host_instant = *host_terminal.lock().unwrap_or_else(|err| err.into_inner());
    let ipc_record = cancel_trace.take();
    let cancel_ipc = match ipc_record {
        Some(record) => json!({
            "started_ms": rel_ms(record.started, click_est),
            "ended_ms": rel_ms(record.ended, click_est),
            "duration_ms": record.ended.duration_since(record.started).as_secs_f64() * 1000.0,
            "result_status": record.status,
            "result_progress": record.progress,
            "error": record.error,
        }),
        None => Value::Null,
    };
    let core_ms = core_instant.map(|instant| rel_ms(instant, click_est));
    let host_ms = host_instant.map(|instant| rel_ms(instant, click_est));
    if let (Some(dom_ms), Some(core_ms)) = (cancel_ms, core_ms) {
        if dom_ms + 10.0 < core_ms {
            return Err(format!(
                "DOM showed canceled before core terminal state: dom={dom_ms:.1}ms core={core_ms:.1}ms"
            ));
        }
    }
    let cancel_breakdown = json!({
        "click_to_dom_ms": cancel_ms,
        "click_eval_return_ms": (click_eval_return.duration_since(click_anchor)).as_secs_f64() * 1000.0,
        "ipc": cancel_ipc,
        "click_to_core_terminal_ms": core_ms,
        "click_to_host_cache_terminal_ms": host_ms,
        "core_terminal_to_host_cache_ms": core_instant.zip(host_instant).map(|(core, host)| rel_ms(host, core)),
        "host_cache_to_dom_ms": host_ms.zip(cancel_ms).map(|(host, dom)| dom - host),
        "method_note": "core/host relative to click-eval midpoint (uncertainty ~eval/2); DOM from page performance.now clickAt; core polled directly via REST every ~2-5ms, host cache polled every 2ms; cancel_job IPC timestamped by test-host wrapper calling the same shared impl as production",
    });
    let duplicate_script = format!(
        r##"(() => {{
          window.__dupDone = false;
          window.__dupResult = null;
          window.__dupError = null;
          (async () => {{
            try {{
              const task = await window.__TAURI_INTERNALS__.invoke("cancel_job", {{ jobId: {} }});
              window.__dupResult = {{ id: task.id, status: task.status, progress: task.progress }};
            }} catch (error) {{
              window.__dupError = String(error);
            }}
            window.__dupDone = true;
          }})();
          return true;
        }})()"##,
        js_string(&slow_job_id)
    );
    js(webview, duplicate_script).await?;
    let duplicate_cancel = wait_js(
        webview,
        r##"(() => ({ done: window.__dupDone || false, result: window.__dupResult || null, error: window.__dupError || null }))()"##,
        Duration::from_secs(5),
        |value| value["done"].as_bool().unwrap_or(false),
    )
    .await?;
    if duplicate_cancel["error"].is_string()
        || duplicate_cancel["result"]["status"].as_str() != Some("canceled")
    {
        return Err(format!("duplicate cancel failed: {duplicate_cancel}"));
    }
    let progress_done = js(
        webview,
        r##"(() => {
          if (window.__obs) { window.__obs.disconnect(); window.__obs = null; }
          return { count: window.__perf.progress.length };
        })()"##,
    )
    .await?;
    let progress_samples_after = progress_done["count"].as_u64().unwrap_or(0);

    // Real IPC + core roundtrip latency (20 sequential core_health invokes from the page).
    js(
        webview,
        r##"(() => {
          window.__perf.ipcDone = false;
          window.__perf.ipc = [];
          (async () => {
            const samples = [];
            for (let i = 0; i < 20; i += 1) {
              const t0 = performance.now();
              await window.__TAURI_INTERNALS__.invoke("core_health");
              samples.push(performance.now() - t0);
            }
            window.__perf.ipc = samples;
            window.__perf.ipcDone = true;
          })();
          return true;
        })()"##,
    )
    .await?;
    let ipc_value = wait_js(
        webview,
        r##"(() => ({ done: window.__perf?.ipcDone || false, samples: window.__perf?.ipc || [] }))()"##,
        Duration::from_secs(15),
        |value| value["done"].as_bool().unwrap_or(false),
    )
    .await?;
    let ipc_samples: Vec<f64> = ipc_value["samples"]
        .as_array()
        .map(|items| items.iter().filter_map(|item| item.as_f64()).collect())
        .unwrap_or_default();

    // Seed 10k tasks through a test-only command into the real host QueueStore.
    js(
        webview,
        r##"(() => {
          window.__seedDone = false;
          (async () => {
            try {
              window.__seeded = await window.__TAURI_INTERNALS__.invoke("headless_seed_queue", { count: 10000 });
            } catch (error) {
              window.__seedError = String(error);
            }
            window.__seedDone = true;
          })();
          return true;
        })()"##,
    )
    .await?;
    let seeded = wait_js(
        webview,
        r##"(() => ({ done: window.__seedDone || false, seeded: window.__seeded ?? null, error: window.__seedError ?? null }))()"##,
        Duration::from_secs(15),
        |value| value["done"].as_bool().unwrap_or(false),
    )
    .await?;
    if seeded["error"].is_string() {
        return Err(format!("seeding 10k queue failed: {seeded}"));
    }
    let expected_total = seeded["seeded"].as_u64().unwrap_or(0);
    if expected_total < 10_000 {
        return Err(format!("unexpected seeded total: {seeded}"));
    }
    let total_text = expected_total.to_string();
    let total_condition = format!(
        r##"(() => {{
          const rows = Array.from(document.querySelectorAll("#queue-rows .queue-row"));
          return {{
            count: document.getElementById("queue-count").textContent,
            rows: rows.length,
            loaded: rows.length > 0 && rows.every((r) => !r.classList.contains("placeholder")),
            spacerHeight: document.getElementById("queue-spacer").style.height,
            firstIndex: rows[0] ? Number(rows[0].dataset.index) : null
          }};
        }})()"##
    );
    let top = wait_js(
        webview,
        &total_condition,
        Duration::from_secs(15),
        |value| {
            value["count"].as_str() == Some(total_text.as_str())
                && value["loaded"].as_bool().unwrap_or(false)
        },
    )
    .await?;
    if top["rows"].as_u64().unwrap_or(99) > 17 {
        return Err(format!("too many DOM rows at top for 10k queue: {top}"));
    }
    let rss_after_10k_kb = rss_kb();

    // Real paging load timings + rAF frame intervals inside hidden WKWebView.
    js(
        webview,
        r##"(() => {
          window.__pagingDone = false;
          window.__paging = [];
          window.__rafProbe = { done: false, timedOut: false, frames: 0 };
          requestAnimationFrame(() => { window.__rafProbe.done = true; });
          setTimeout(() => { if (!window.__rafProbe.done) window.__rafProbe.timedOut = true; }, 500);
          (async () => {
            const scroll = document.getElementById("queue-scroll");
            const rowsRoot = document.getElementById("queue-rows");
            const timerProbe = async () => {
              const start = performance.now();
              await new Promise((resolve) => setTimeout(resolve, 0));
              return performance.now() - start;
            };
            const timerDelayStart = await timerProbe();
            const targets = [500, 2500, 5000, 7500, 9800];
            for (const target of targets) {
              const t0 = performance.now();
              const loaded = await new Promise((resolve) => {
                let done = false;
                const check = () => {
                  if (done) return;
                  const rows = Array.from(rowsRoot.querySelectorAll(".queue-row"));
                  const placeholders = rows.filter((r) => r.classList.contains("placeholder")).length;
                  const first = rows[0];
                  const firstIndex = first && first.dataset.index !== undefined ? Number(first.dataset.index) : -1;
                  if (rows.length > 0 && placeholders === 0 && firstIndex >= target - 10 && firstIndex <= target) {
                    done = true;
                    observer.disconnect();
                    resolve(true);
                  }
                };
                const observer = new MutationObserver(check);
                observer.observe(rowsRoot, { subtree: true, childList: true, characterData: true, attributes: true });
                scroll.scrollTop = target * 64;
                scroll.dispatchEvent(new Event("scroll"));
                check();
                setTimeout(() => {
                  if (!done) {
                    done = true;
                    observer.disconnect();
                    resolve(false);
                  }
                }, 4000);
              });
              const rows = Array.from(rowsRoot.querySelectorAll(".queue-row"));
              window.__paging.push({
                target,
                loaded,
                elapsed_ms: performance.now() - t0,
                dom_rows: rows.length,
                first_index: rows[0] && rows[0].dataset.index !== undefined ? Number(rows[0].dataset.index) : null,
                last_index: rows.length ? Number(rows[rows.length - 1].dataset.index) : null,
                placeholders: rows.filter((r) => r.classList.contains("placeholder")).length
              });
            }
            const timerDelayEnd = await timerProbe();
            window.__pagingTimers = { start_ms: timerDelayStart, end_ms: timerDelayEnd };
            // Synchronous scroll-handler + DOM render cost on already-loaded pages (no rAF needed).
            const sync = [];
            for (let index = 0; index < 10; index += 1) {
              const t0 = performance.now();
              scroll.scrollTop = (5000 + (index % 4)) * 64;
              scroll.dispatchEvent(new Event("scroll"));
              sync.push(performance.now() - t0);
            }
            window.__pagingSync = sync;
            // 24 rAF frames while scrolling; measure frame intervals if rAF is not suspended.
            const stamps = [];
            await new Promise((resolve) => {
              let count = 0;
              let finished = false;
              const finish = () => { if (!finished) { finished = true; resolve(); } };
              const step = (ts) => {
                stamps.push(ts);
                count += 1;
                scroll.scrollTop = (2000 + count * 60) * 64;
                scroll.dispatchEvent(new Event("scroll"));
                if (count < 24) requestAnimationFrame(step);
                else finish();
              };
              requestAnimationFrame(step);
              setTimeout(finish, 1500);
            });
            const intervals = [];
            for (let i = 1; i < stamps.length; i += 1) intervals.push(stamps[i] - stamps[i - 1]);
            window.__pagingRaf = {
              frames: stamps.length,
              intervals_ms: intervals,
              raf_probe: window.__rafProbe
            };
            window.__pagingDone = true;
          })();
          return true;
        })()"##,
    )
    .await?;
    let paging_result = wait_js(
        webview,
        r##"(() => ({
          done: window.__pagingDone || false,
          paging: window.__paging || [],
          sync: window.__pagingSync || [],
          timers: window.__pagingTimers || null,
          raf: window.__pagingRaf || null
        }))()"##,
        Duration::from_secs(30),
        |value| value["done"].as_bool().unwrap_or(false),
    )
    .await?;
    let paging = paging_result["paging"]
        .as_array()
        .cloned()
        .unwrap_or_default();
    if paging.len() != 5
        || paging
            .iter()
            .any(|item| !item["loaded"].as_bool().unwrap_or(false))
    {
        return Err(format!("paging load check failed: {paging_result}"));
    }
    let sync_samples: Vec<f64> = paging_result["sync"]
        .as_array()
        .map(|items| items.iter().filter_map(|item| item.as_f64()).collect())
        .unwrap_or_default();
    let raf = paging_result["raf"].clone();
    let rss_end_kb = rss_kb();

    let batch_input = format!("{clip_url}\n{clip_url}\n{missing_url}");
    js(
        webview,
        &format!(
            r#"document.getElementById("url-input").value = {};
               document.getElementById("resolve-btn").click(); true"#,
            js_string(&batch_input)
        ),
    )
    .await?;
    let batch = wait_js(
        webview,
        r##"({
            done: !document.getElementById("resolve-btn").disabled,
            summary: document.getElementById("batch-summary").textContent,
            pending: document.getElementById("url-input").value,
            media: document.querySelector("#resources .media input")?.value
        })"##,
        Duration::from_secs(45),
        |value| value["done"] == true,
    )
    .await?;
    if batch["pending"] != missing_url
        || batch["media"] != clip_url
        || !batch["summary"]
            .as_str()
            .is_some_and(|text| text.contains("成功 1 · 失败 1"))
    {
        return Err(format!("batch did not preserve partial results: {batch}"));
    }

    let annotated = js(
        webview,
        r##"(() => {
      document.querySelector("#asset-rows .annotate").click();
      document.getElementById("tags").value = "待剪辑，素材";
      document.getElementById("note").value = "核对首帧";
      document.querySelector("#annotation-form [type=submit]").click();
      document.getElementById("board-tab").click();
      return document.querySelectorAll("#board article p").length === 2;
    })()"##,
    )
    .await?;
    if annotated != true {
        return Err("annotation board did not group the source".into());
    }
    for extension in ["json", "csv"] {
        js(
            webview,
            format!(r#"document.getElementById("export-{extension}").click(); true"#),
        )
        .await?;
        let message = wait_js(
            webview,
            r#"({ done: !document.getElementById("export-json").disabled, text: document.getElementById("export-state").textContent })"#,
            Duration::from_secs(5),
            |value| value["done"] == true,
        ).await?;
        if !message["text"]
            .as_str()
            .is_some_and(|text| text.ends_with(&format!(".{extension}")))
        {
            return Err(format!("resource export failed: {message}"));
        }
    }

    let history_ready = js(
        webview,
        r#"(() => {
      if (!window.__collectorTestKey) return false;
      document.getElementById("keep-history").click();
      if (!localStorage.getItem(window.__collectorTestKey)) return false;
      setTimeout(() => location.reload(), 50);
      return true;
    })()"#,
    )
    .await?;
    if history_ready != true {
        return Err("isolated history could not be saved".into());
    }
    let restored = wait_js(
        webview,
        r##"(() => {
      if (!document.getElementById("history-state")?.textContent.includes("已恢复")) return false;
      if (!document.querySelector("#asset-rows .annotation-preview")?.textContent.includes("核对首帧")) return false;
      const link = document.querySelector("#resources .media input")?.value;
      document.getElementById("keep-history").click();
      return localStorage.getItem(window.__collectorTestKey) === null && link;
    })()"##,
        Duration::from_secs(10),
        |value| value.is_string(),
    )
    .await?;
    if restored != clip_url {
        return Err("history did not restore original media".into());
    }

    js(
        webview,
        r#"window.__openProbe = "pending";
           window.__TAURI_INTERNALS__.invoke("open_douyin_video", { url: "https://www.douyin.com/video/7723604881277629297" })
             .then(() => { window.__openProbe = "ok"; }, () => { window.__openProbe = "error"; });
           true"#,
    )
    .await?;
    let open_probe = wait_js(
        webview,
        r#"window.__openProbe"#,
        Duration::from_secs(5),
        |value| value.as_str().is_some_and(|state| state != "pending"),
    )
    .await?;
    if open_probe != "ok" {
        return Err(format!("open_douyin_video IPC failed: {open_probe}"));
    }
    js(
        webview,
        r#"window.__openProbe = "pending";
           window.__TAURI_INTERNALS__.invoke("open_douyin_video", { url: "https://example.com/video/1" })
             .then(() => { window.__openProbe = "accepted"; }, error => { window.__openProbe = error.code || "rejected"; });
           true"#,
    )
    .await?;
    let rejected_probe = wait_js(
        webview,
        r#"window.__openProbe"#,
        Duration::from_secs(5),
        |value| value.as_str().is_some_and(|state| state != "pending"),
    )
    .await?;
    if rejected_probe != "invalid_douyin_url" {
        return Err(format!("non-Douyin URL was not rejected: {rejected_probe}"));
    }

    Ok(json!({
        "ok": true,
        "library_verified": true,
        "open_douyin_verified": true,
        "batch": batch,
        "mode": "full",
        "elapsed_total_ms": started.elapsed().as_secs_f64() * 1000.0,
        "startup_ms": startup_ms,
        "rss_kb": {
            "ready": rss_ready_kb,
            "after_10k": rss_after_10k_kb,
            "end": rss_end_kb,
            "scope": "main app process only via ps rss; WebKit XPC content process not included"
        },
        "ready_probe": ready_probe,
        "initial": initial,
        "errors": {
            "empty": empty_error,
            "invalid_scheme": scheme_error,
            "resolve_failed": resolve_error,
            "resolve_retry": error_retry_state,
            "resolve_progress": resolve_progress_probe
        },
        "resolve": resolved,
        "chosen_format": chosen_format,
        "download": downloaded,
        "reveal": {
            "target": reveal_target,
            "state": reveal_state
        },
        "retry": {
            "failed": flaky_failed,
            "succeeded": flaky_retried
        },
        "slow_meta": slow_meta,
        "progress": {
            "samples_after_cancel": progress_samples_after,
            "samples": progress_snapshot,
            "intervals": stats(&progress_intervals)
        },
        "cancel": {
            "click_to_canceled_dom_ms": cancel_ms,
            "state": canceled,
            "breakdown": cancel_breakdown,
            "duplicate": duplicate_cancel,
        },
        "ipc_health_roundtrip": stats(&ipc_samples),
        "virtual_top": top,
        "paging": paging,
        "sync_scroll_render": stats(&sync_samples),
        "paging_hidden_timer_delay": paging_result["timers"].clone(),
        "paging_raf": raf,
    }))
}

async fn run_verification(
    app: tauri::AppHandle,
    webview: tauri::WebviewWindow,
    started: Instant,
    mode: String,
    core_client: Option<CoreClient>,
    queue_store: Arc<QueueStore>,
    cancel_trace: CancelTrace,
    reveal_trace: RevealTrace,
) {
    let probe = r##"(() => {
      const pill = document.getElementById("core-pill");
      const detail = document.getElementById("core-detail");
      return {
        ready: document.readyState,
        pill: pill ? pill.textContent : null,
        detail: detail ? detail.textContent : null,
        hasTauri: !!window.__TAURI_INTERNALS__,
        href: location.href
      };
    })()"##;
    let mut last = Value::Null;
    let mut ready: Option<(f64, Option<u64>, Value)> = None;
    for _ in 0..300 {
        match js_timeout(&webview, probe, Duration::from_millis(150)).await {
            Ok(value)
                if value["pill"]
                    .as_str()
                    .map(|pill| pill.contains("核心已连接 · v0.5.4"))
                    .unwrap_or(false) =>
            {
                ready = Some((started.elapsed().as_secs_f64() * 1000.0, rss_kb(), value));
                break;
            }
            Ok(value) => last = value,
            Err(err) => last = Value::String(err),
        }
        tokio::time::sleep(Duration::from_millis(50)).await;
    }
    let (code, result) = match ready {
        Some((startup_ms, rss_ready_kb, probe_value)) => {
            if mode == "startup" {
                (
                    0,
                    json!({
                        "ok": true,
                        "mode": "startup",
                        "startup_ms": startup_ms,
                        "rss_ready_kb": rss_ready_kb,
                        "probe": probe_value,
                    }),
                )
            } else {
                match run_full(
                    &webview,
                    started,
                    startup_ms,
                    rss_ready_kb,
                    &probe_value,
                    core_client,
                    queue_store,
                    cancel_trace,
                    reveal_trace,
                )
                .await
                {
                    Ok(result) => (0, result),
                    Err(err) => (1, json!({"ok": false, "mode": "full", "error": err})),
                }
            }
        }
        None => (
            1,
            json!({
                "ok": false,
                "mode": mode,
                "error": "health pill never became ready",
                "last_probe": last,
                "elapsed_ms": started.elapsed().as_secs_f64() * 1000.0,
            }),
        ),
    };
    println!("LITCHI_WEBVIEW_RESULT {}", result);
    let _ = std::io::Write::flush(&mut std::io::stdout());
    app.exit(code);
}

#[tauri::command]
fn export_resources(
    rows: Vec<litchi_desktop_shell::export::Resource>,
    format: litchi_desktop_shell::export::ExportFormat,
) -> Result<String, litchi_desktop_model::BridgeError> {
    let dir = std::env::temp_dir();
    let name = litchi_desktop_shell::export::save(&dir, &rows, format)?;
    let path = dir.join(&name);
    let contents = std::fs::read_to_string(&path);
    std::fs::remove_file(path)
        .map_err(|_| litchi_desktop_model::BridgeError::new("cleanup", "cleanup failed"))?;
    let contents =
        contents.map_err(|_| litchi_desktop_model::BridgeError::new("read", "read failed"))?;
    let valid = if name.ends_with(".json") {
        serde_json::from_str::<serde_json::Value>(&contents).ok() == Some(serde_json::json!(rows))
    } else {
        contents.starts_with('\u{feff}')
            && contents.contains("/clip.mp4")
            && contents.contains("待剪辑，素材")
            && contents.contains("核对首帧")
    };
    if !valid {
        return Err(litchi_desktop_model::BridgeError::new(
            "mismatch",
            "export mismatch",
        ));
    }
    Ok(name)
}

fn main() {
    let started = Instant::now();
    let mode = std::env::var("LITCHI_HEADLESS_MODE").unwrap_or_else(|_| "full".to_string());
    let state = AppState::from_env();
    let supervisor = state.supervisor();
    let core_client = state.core_client().ok();
    let mut app = tauri::Builder::default()
        .append_invoke_initialization_script(format!(
            "window.__collectorTestKey = 'litchi.test.{}';",
            std::process::id()
        ))
        .manage(state)
        .manage(CancelTrace::default())
        .manage(RevealTrace::default())
        .setup(move |app| {
            litchi_desktop_shell::spawn_poller(app);
            let handle = app.handle().clone();
            let webview = app
                .get_webview_window("main")
                .ok_or("main webview window was not created")?;
            let queue_store = app.state::<AppState>().queue_store();
            let cancel_trace = app.state::<CancelTrace>().inner().clone();
            let reveal_trace = app.state::<RevealTrace>().inner().clone();
            let core_client = core_client.clone();
            tauri::async_runtime::spawn(async move {
                run_verification(
                    handle,
                    webview,
                    started,
                    mode,
                    core_client,
                    queue_store,
                    cancel_trace,
                    reveal_trace,
                )
                .await;
            });
            // Safety watchdog: never leave a hidden process hanging.
            let watchdog_handle = app.handle().clone();
            tauri::async_runtime::spawn(async move {
                tokio::time::sleep(Duration::from_secs(90)).await;
                eprintln!("LITCHI_WEBVIEW_RESULT {{\"ok\":false,\"error\":\"watchdog timeout\"}}");
                watchdog_handle.exit(3);
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            litchi_desktop_shell::commands::core_health,
            litchi_desktop_shell::commands::resolve_link,
            litchi_desktop_shell::commands::submit_download,
            litchi_desktop_shell::commands::pick_cookie_file,
            export_resources,
            cancel_job,
            reveal_download,
            open_douyin_video,
            litchi_desktop_shell::commands::queue_page,
            headless_seed_queue
        ])
        .build(tauri::generate_context!());
    if let Ok(ref mut app) = app {
        #[cfg(target_os = "macos")]
        app.set_activation_policy(tauri::ActivationPolicy::Accessory);
    }
    match app {
        Ok(app) => {
            let code = app.run_return(|_, _| {});
            supervisor.shutdown();
            std::process::exit(code);
        }
        Err(err) => {
            supervisor.shutdown();
            eprintln!("failed to build headless webview app: {err}");
            std::process::exit(2);
        }
    }
}
