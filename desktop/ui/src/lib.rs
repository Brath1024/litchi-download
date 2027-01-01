use litchi_desktop_model::{
    collection_inputs, format_option_label, validate_cookie_source, validate_format,
    validate_job_id, validate_url, virtual_window, BridgeError, HealthSummary, JobPage, Metadata,
    QueueCache, Task, TaskStatus, QUEUE_OVERSCAN, QUEUE_PAGE_SIZE, QUEUE_ROW_HEIGHT,
    QUEUE_VIEWPORT_HEIGHT, SOURCE_LIMIT,
};
use std::cell::RefCell;
use std::collections::BTreeSet;
use std::rc::Rc;
use wasm_bindgen::closure::Closure;
use wasm_bindgen::prelude::*;
use wasm_bindgen_futures::{spawn_local, JsFuture};
use web_sys::{Event, HtmlButtonElement, HtmlElement, HtmlInputElement, HtmlSelectElement};

#[wasm_bindgen]
extern "C" {
    #[wasm_bindgen(js_name = copyCollectedLinks)]
    fn copy_collected_links(links: &js_sys::Array);
    #[wasm_bindgen(js_name = loadCollection)]
    fn load_collection() -> String;
    #[wasm_bindgen(js_name = invalidHistory)]
    fn invalid_history();
    #[wasm_bindgen(js_name = updateCollection, catch)]
    fn update_collection(json: &str, restoring: bool) -> Result<(), JsValue>;
}

struct Dom {
    core_pill: HtmlElement,
    core_detail: HtmlElement,
    resolve_form: HtmlElement,
    url_input: web_sys::HtmlTextAreaElement,
    stop_batch: HtmlButtonElement,
    batch_meter: HtmlElement,
    batch_summary: HtmlElement,
    resolve_btn: HtmlButtonElement,
    cookie_browser_select: HtmlSelectElement,
    cookie_file_btn: HtmlButtonElement,
    cookie_file_clear_btn: HtmlButtonElement,
    cookie_file_label: HtmlElement,
    resolve_error: HtmlElement,
    resolve_progress: HtmlElement,
    resolve_retry_btn: HtmlButtonElement,
    resolve_empty: HtmlElement,
    sources: HtmlSelectElement,
    resources: HtmlElement,
    source_count: HtmlElement,
    clear_sources: HtmlButtonElement,
    copy_media: HtmlButtonElement,
    copy_session: HtmlButtonElement,
    copy_clean: HtmlButtonElement,
    copy_status: HtmlElement,
    copy_manual: web_sys::HtmlTextAreaElement,
    meta_card: HtmlElement,
    meta_title: HtmlElement,
    meta_meta: HtmlElement,
    format_select: HtmlSelectElement,
    download_btn: HtmlButtonElement,
    download_status: HtmlElement,
    queue_count: HtmlElement,
    queue_error: HtmlElement,
    queue_empty: HtmlElement,
    queue_scroll: HtmlElement,
    queue_spacer: HtmlElement,
    queue_rows: HtmlElement,
}

struct State {
    health: Option<HealthSummary>,
    core_error: Option<BridgeError>,
    metadata: Option<Metadata>,
    sources: Vec<(String, Metadata)>,
    resolving: bool,
    stop_batch: bool,
    submitting: bool,
    retrying: bool,
    revealing: BTreeSet<String>,
    cookie_file: Option<String>,
    cookie_file_picking: bool,
    resolve_error: Option<BridgeError>,
    queue_error: Option<BridgeError>,
    queue_action_error: Option<BridgeError>,
    queue: QueueCache,
    queue_fetching: bool,
    queue_fetch_pending: bool,
    scroll_top: f64,
    canceling: BTreeSet<String>,
    queue_pointer_down_at: f64,
}

struct Ui {
    dom: Dom,
    state: RefCell<State>,
}

fn by_id_el(doc: &web_sys::Document, id: &str) -> Result<HtmlElement, JsValue> {
    doc.get_element_by_id(id)
        .ok_or_else(|| JsValue::from_str(&format!("missing element #{id}")))?
        .dyn_into::<HtmlElement>()
        .map_err(|_| JsValue::from_str(&format!("element #{id} has wrong type")))
}

fn by_id_select(doc: &web_sys::Document, id: &str) -> Result<HtmlSelectElement, JsValue> {
    doc.get_element_by_id(id)
        .ok_or_else(|| JsValue::from_str(&format!("missing element #{id}")))?
        .dyn_into::<HtmlSelectElement>()
        .map_err(|_| JsValue::from_str(&format!("element #{id} has wrong type")))
}

fn by_id_button(doc: &web_sys::Document, id: &str) -> Result<HtmlButtonElement, JsValue> {
    doc.get_element_by_id(id)
        .ok_or_else(|| JsValue::from_str(&format!("missing element #{id}")))?
        .dyn_into::<HtmlButtonElement>()
        .map_err(|_| JsValue::from_str(&format!("element #{id} has wrong type")))
}

fn args_obj(pairs: &[(&str, JsValue)]) -> Result<JsValue, BridgeError> {
    let obj = js_sys::Object::new();
    for (key, value) in pairs {
        js_sys::Reflect::set(obj.as_ref(), &JsValue::from_str(key), value)
            .map_err(|_| BridgeError::new("bridge_error", "could not build bridge arguments"))?;
    }
    Ok(obj.into())
}

fn parse_bridge_error(value: JsValue) -> BridgeError {
    if let Ok(err) = serde_wasm_bindgen::from_value::<BridgeError>(value.clone()) {
        if !err.code.is_empty() || !err.message.is_empty() {
            return err;
        }
    }
    if let Some(text) = value.as_string() {
        if let Ok(parsed) = serde_json::from_str::<BridgeError>(&text) {
            if !parsed.code.is_empty() {
                return parsed;
            }
        }
        return BridgeError::new("bridge_error", text);
    }
    if let Ok(message) = js_sys::Reflect::get(&value, &JsValue::from_str("message")) {
        if let Some(text) = message.as_string() {
            return BridgeError::new("bridge_error", text);
        }
    }
    BridgeError::new("bridge_error", "bridge call failed")
}

async fn invoke(cmd: &str, args: JsValue) -> Result<JsValue, BridgeError> {
    let window = web_sys::window()
        .ok_or_else(|| BridgeError::new("bridge_unavailable", "no browser window"))?;
    let tauri = js_sys::Reflect::get(window.as_ref(), &JsValue::from_str("__TAURI__"))
        .map_err(|_| BridgeError::new("bridge_unavailable", "Tauri global is unavailable"))?;
    let (this, function): (JsValue, js_sys::Function) = if !tauri.is_undefined() && !tauri.is_null()
    {
        let core = js_sys::Reflect::get(&tauri, &JsValue::from_str("core"))
            .map_err(|_| BridgeError::new("bridge_unavailable", "Tauri core is unavailable"))?;
        let function = js_sys::Reflect::get(&core, &JsValue::from_str("invoke"))
            .map_err(|_| BridgeError::new("bridge_unavailable", "Tauri invoke is unavailable"))?
            .dyn_into::<js_sys::Function>()
            .map_err(|_| BridgeError::new("bridge_unavailable", "Tauri invoke is unavailable"))?;
        (core, function)
    } else {
        let internals =
            js_sys::Reflect::get(window.as_ref(), &JsValue::from_str("__TAURI_INTERNALS__"))
                .map_err(|_| {
                    BridgeError::new("bridge_unavailable", "Tauri bridge is not injected")
                })?;
        let function = js_sys::Reflect::get(&internals, &JsValue::from_str("invoke"))
            .map_err(|_| BridgeError::new("bridge_unavailable", "Tauri invoke is unavailable"))?
            .dyn_into::<js_sys::Function>()
            .map_err(|_| BridgeError::new("bridge_unavailable", "Tauri invoke is unavailable"))?;
        (internals, function)
    };
    let promise = function
        .call2(&this, &JsValue::from_str(cmd), &args)
        .map_err(parse_bridge_error)?;
    let promise: js_sys::Promise = promise
        .dyn_into::<js_sys::Promise>()
        .map_err(|_| BridgeError::new("bridge_error", "bridge did not return a promise"))?;
    JsFuture::from(promise).await.map_err(parse_bridge_error)
}

fn decode<T: serde::de::DeserializeOwned>(value: JsValue) -> Result<T, BridgeError> {
    serde_wasm_bindgen::from_value::<T>(value).map_err(|err| {
        BridgeError::new(
            "invalid_response",
            format!("unexpected bridge payload: {err}"),
        )
    })
}

async fn sleep_ms(ms: i32) {
    let promise = js_sys::Promise::new(&mut |resolve, _reject| {
        if let Some(window) = web_sys::window() {
            let _ = window.set_timeout_with_callback_and_timeout_and_arguments_0(&resolve, ms);
        }
    });
    let _ = JsFuture::from(promise).await;
}

fn error_label(code: &str) -> &'static str {
    match code {
        "invalid_url" => "链接格式无效",
        "invalid_format" => "所选格式无效",
        "invalid_job_id" => "任务编号无效",
        "invalid_page" => "分页参数无效",
        "core_not_configured" => "核心未配置",
        "core_unavailable" => "核心不可用",
        "invalid_core_url" => "核心地址无效",
        "invalid_response" => "响应异常",
        "not_found" => "任务不存在",
        "resolve_failed" => "解析失败",
        "download_failed" => "下载失败",
        "network_error" => "网络连接失败",
        "network_timeout" => "网络请求超时",
        "server_error" => "目标站点暂时不可用",
        "rate_limited" => "请求过于频繁",
        "media_unavailable" => "内容不存在或不可访问",
        "access_denied" => "访问被拒绝",
        "unsupported_url" => "无法识别的链接",
        "unsupported_content" => "暂不支持的内容类型",
        "format_unavailable" => "所选格式不可用",
        "ffmpeg_unavailable" => "缺少 ffmpeg 或合并失败",
        "network_disabled" => "核心未开启网络访问",
        "invalid_cookie_source" => "Cookie 来源无效",
        "cookies_required" => "需要本机浏览器 Cookie",
        "cookies_permission_denied" => "本机 Cookie 权限被拒绝",
        "cookies_unavailable" => "本机 Cookie 不可用",
        "file_picker_unavailable" => "无法打开文件选择器",
        "task_not_ready" => "任务尚未完成",
        "output_missing" => "保存位置不存在",
        "invalid_manifest" => "任务清单路径不可信",
        "unsafe_target" => "保存位置不可打开",
        "reveal_failed" => "无法打开访达",
        "reveal_unavailable" => "当前平台不支持在访达中显示",
        "invalid_arguments" => "参数无效",
        "internal_error" => "内部错误",
        "core_http_error" => "核心返回错误",
        "bridge_unavailable" => "桌面桥接不可用",
        "bridge_error" => "桌面桥接调用失败",
        _ => "操作失败",
    }
}

fn has_cjk(text: &str) -> bool {
    text.chars()
        .any(|ch| ('\u{4e00}'..='\u{9fff}').contains(&ch))
}

fn friendly_error(err: &BridgeError) -> String {
    let message = err.message.trim();
    if !message.is_empty() && has_cjk(message) {
        return message.to_string();
    }
    match err.code.as_str() {
        "invalid_url" => {
            "链接格式无效：请输入以 http:// 或 https:// 开头的完整公开链接，且不要包含账号密码。"
                .to_string()
        }
        "invalid_format" => "所选格式无效，请重新解析后选择列表中的格式。".to_string(),
        "invalid_job_id" => "任务编号无效，请刷新下载队列后重试。".to_string(),
        "network_disabled" => {
            "核心服务未开启网络访问：请用 --allow-network 启动本机核心后重试。".to_string()
        }
        "core_not_configured" => {
            "核心未配置：请用 LITCHI_REST_TOKEN（≥32 字符）启动本机核心 REST，再重启应用。"
                .to_string()
        }
        "core_unavailable" => {
            "无法连接到本机核心服务：请确认应用已随包启动核心，或重启应用后重试。".to_string()
        }
        "bridge_unavailable" | "bridge_error" => {
            "页面与桌面宿主通信失败：请关闭并重新打开应用后再试。".to_string()
        }
        "invalid_response" => {
            "核心返回了无法识别的响应：请重试，若持续出现请重启应用。".to_string()
        }
        "not_found" => "任务不存在：它可能已被清理，请刷新下载队列。".to_string(),
        "resolve_failed" => {
            "解析失败：未能获取该链接的媒体信息。请确认链接公开可访问后重试；若站点要求登录，请在「Cookie 来源」中显式选择本机浏览器或 cookie 文件。".to_string()
        }
        "download_failed" => {
            "下载失败：未能完成该媒体下载。请点击「重试下载」再次尝试；若站点要求登录，请在「Cookie 来源」中显式选择本机浏览器或 cookie 文件。".to_string()
        }
        "network_error" => "网络连接失败：无法连接到目标站点。请检查网络或代理后重试。".to_string(),
        "network_timeout" => "网络请求超时：目标站点响应过慢。请检查网络后重试。".to_string(),
        "server_error" => "目标站点暂时不可用（HTTP 5xx）。请稍后点击「重试下载」再次尝试。".to_string(),
        "rate_limited" => {
            "目标站点限制了请求频率（HTTP 429）。请稍等几分钟后重试，不要连续重复点击。".to_string()
        }
        "media_unavailable" => {
            "目标内容不存在、已删除或当前不可访问（HTTP 404）。请检查链接是否仍能在浏览器打开。".to_string()
        }
        "access_denied" => {
            "目标站点拒绝了访问（HTTP 401/403）：所选 Cookie 可能已过期或没有权限查看该内容。请先在浏览器确认可访问，再重新选择 Cookie 来源后重试。".to_string()
        }
        "unsupported_url" => {
            "无法识别该链接：当前解析器不支持该站点或链接。请确认粘贴的是公开视频页面链接。".to_string()
        }
        "unsupported_content" => {
            "该链接是图文/笔记作品，当前仅支持公开视频作品；请改用视频分享链接。".to_string()
        }
        "format_unavailable" => "所选格式不可用，请重新解析并选择列表中的其他格式。".to_string(),
        "ffmpeg_unavailable" => {
            "未找到 ffmpeg 或音视频合并失败。请选择单文件（含音频）格式，或安装 ffmpeg 后重试。".to_string()
        }
        "task_not_ready" => "该任务尚未成功完成，无法在访达中显示保存位置。".to_string(),
        "output_missing" => "下载文件或保存位置已不存在，可能已被移动或删除。".to_string(),
        "invalid_manifest" => "任务清单路径不可信，已拒绝在访达中显示。".to_string(),
        "unsafe_target" => "保存位置指向不可打开的目标，已拒绝在访达中显示。".to_string(),
        "reveal_failed" => "无法在访达中显示保存位置，请手动打开下载目录。".to_string(),
        "reveal_unavailable" => "当前平台暂不支持在文件管理器中显示保存位置。".to_string(),
        _ => {
            let label = error_label(&err.code);
            if message.is_empty() {
                format!("{label}（{}）：请稍后重试。", err.code)
            } else {
                format!("{label}（{}）：{message}", err.code)
            }
        }
    }
}

fn task_error_text(raw: &str) -> String {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return "下载失败：请点击「重试下载」再次尝试。".to_string();
    }
    if let Some((code, message)) = trimmed.split_once(": ") {
        let looks_like_code =
            !code.is_empty() && code.chars().all(|ch| ch.is_ascii_lowercase() || ch == '_');
        if looks_like_code {
            return friendly_error(&BridgeError::new(code, message));
        }
    }
    trimmed.to_string()
}

fn format_duration(seconds: Option<f64>) -> Option<String> {
    let seconds = seconds?;
    if !seconds.is_finite() || seconds < 0.0 {
        return None;
    }
    let total = seconds.round() as u64;
    let h = total / 3600;
    let m = (total % 3600) / 60;
    let s = total % 60;
    if h > 0 {
        Some(format!("{h}:{m:02}:{s:02}"))
    } else {
        Some(format!("{m}:{s:02}"))
    }
}

impl Ui {
    fn new() -> Result<Self, JsValue> {
        let window = web_sys::window().ok_or_else(|| JsValue::from_str("no window"))?;
        let doc = window
            .document()
            .ok_or_else(|| JsValue::from_str("no document"))?;
        let dom = Dom {
            core_pill: by_id_el(&doc, "core-pill")?,
            core_detail: by_id_el(&doc, "core-detail")?,
            resolve_form: by_id_el(&doc, "resolve-form")?,
            url_input: by_id_el(&doc, "url-input")?.dyn_into()?,
            stop_batch: by_id_button(&doc, "stop-batch")?,
            batch_meter: by_id_el(&doc, "batch-meter")?,
            batch_summary: by_id_el(&doc, "batch-summary")?,
            resolve_btn: by_id_button(&doc, "resolve-btn")?,
            cookie_browser_select: by_id_select(&doc, "cookie-browser-select")?,
            cookie_file_btn: by_id_button(&doc, "cookie-file-btn")?,
            cookie_file_clear_btn: by_id_button(&doc, "cookie-file-clear-btn")?,
            cookie_file_label: by_id_el(&doc, "cookie-file-label")?,
            resolve_error: by_id_el(&doc, "resolve-error")?,
            resolve_progress: by_id_el(&doc, "resolve-progress")?,
            resolve_retry_btn: by_id_button(&doc, "resolve-retry-btn")?,
            resolve_empty: by_id_el(&doc, "resolve-empty")?,
            sources: by_id_select(&doc, "sources")?,
            resources: by_id_el(&doc, "resources")?,
            source_count: by_id_el(&doc, "source-count")?,
            clear_sources: by_id_button(&doc, "clear-sources")?,
            copy_media: by_id_button(&doc, "copy-media")?,
            copy_session: by_id_button(&doc, "copy-session")?,
            copy_clean: by_id_button(&doc, "copy-clean")?,
            copy_status: by_id_el(&doc, "copy-status")?,
            copy_manual: by_id_el(&doc, "copy-manual")?.dyn_into()?,
            meta_card: by_id_el(&doc, "meta-card")?,
            meta_title: by_id_el(&doc, "meta-title")?,
            meta_meta: by_id_el(&doc, "meta-meta")?,
            format_select: by_id_select(&doc, "format-select")?,
            download_btn: by_id_button(&doc, "download-btn")?,
            download_status: by_id_el(&doc, "download-status")?,
            queue_count: by_id_el(&doc, "queue-count")?,
            queue_error: by_id_el(&doc, "queue-error")?,
            queue_empty: by_id_el(&doc, "queue-empty")?,
            queue_scroll: by_id_el(&doc, "queue-scroll")?,
            queue_spacer: by_id_el(&doc, "queue-spacer")?,
            queue_rows: by_id_el(&doc, "queue-rows")?,
        };
        Ok(Self {
            dom,
            state: RefCell::new(State {
                health: None,
                core_error: None,
                metadata: None,
                sources: Vec::new(),
                resolving: false,
                stop_batch: false,
                submitting: false,
                retrying: false,
                revealing: BTreeSet::new(),
                cookie_file: None,
                cookie_file_picking: false,
                resolve_error: None,
                queue_error: None,
                queue_action_error: None,
                queue: QueueCache::new(QUEUE_PAGE_SIZE, 16),
                queue_fetching: false,
                queue_fetch_pending: false,
                scroll_top: 0.0,
                canceling: BTreeSet::new(),
                queue_pointer_down_at: 0.0,
            }),
        })
    }

    fn set_disabled(element: &web_sys::Element, disabled: bool) {
        if disabled {
            let _ = element.set_attribute("disabled", "");
        } else {
            let _ = element.remove_attribute("disabled");
        }
    }

    fn render_health(&self) {
        let (health, error) = {
            let state = self.state.borrow();
            (state.health.clone(), state.core_error.clone())
        };
        if let Some(health) = health {
            self.dom.core_pill.set_class_name("pill ok");
            self.dom
                .core_pill
                .set_text_content(Some(&format!("核心已连接 · v{}", health.version)));
            self.dom
                .core_detail
                .set_text_content(Some(&format!("{} · 回环核心", health.stage)));
        } else if let Some(error) = error {
            self.dom.core_pill.set_class_name("pill error");
            self.dom.core_pill.set_text_content(Some("核心未连接"));
            self.dom
                .core_detail
                .set_text_content(Some(&friendly_error(&error)));
        } else {
            self.dom.core_pill.set_class_name("pill checking");
            self.dom.core_pill.set_text_content(Some("核心检查中…"));
            self.dom.core_detail.set_text_content(Some(""));
        }
    }

    fn render_resolve_error(&self) {
        let error = self.state.borrow().resolve_error.clone();
        if let Some(error) = error {
            self.dom
                .resolve_error
                .set_text_content(Some(&friendly_error(&error)));
            self.dom.resolve_error.set_hidden(false);
        } else {
            self.dom.resolve_error.set_text_content(Some(""));
            self.dom.resolve_error.set_hidden(true);
        }
    }

    fn render_cookie_controls(&self) {
        let (file, picking) = {
            let state = self.state.borrow();
            (state.cookie_file.clone(), state.cookie_file_picking)
        };
        Self::set_disabled(&self.dom.cookie_file_btn, picking);
        self.dom.cookie_file_btn.set_text_content(Some(if picking {
            "选择中…"
        } else {
            "选择 cookie 文件…"
        }));
        if let Some(path) = file.as_deref() {
            let name = path
                .rsplit(|c| c == '/' || c == '\\')
                .next()
                .unwrap_or(path);
            self.dom
                .cookie_file_label
                .set_text_content(Some(&format!("已选文件：{name}")));
            self.dom.cookie_file_clear_btn.set_hidden(false);
        } else {
            self.dom
                .cookie_file_label
                .set_text_content(Some("未选择文件"));
            self.dom.cookie_file_clear_btn.set_hidden(true);
        }
    }

    fn current_cookie_source(&self) -> Result<(Option<String>, Option<String>), BridgeError> {
        let raw = self.dom.cookie_browser_select.value();
        let browser = if raw.trim().is_empty() {
            None
        } else {
            Some(raw)
        };
        let file = self.state.borrow().cookie_file.clone();
        validate_cookie_source(browser.as_deref(), file.as_deref())
    }

    fn clear_cookie_file(&self) {
        self.state.borrow_mut().cookie_file = None;
        self.render_cookie_controls();
    }

    fn pick_cookie_file(self: &Rc<Self>) {
        if self.state.borrow().cookie_file_picking {
            return;
        }
        self.state.borrow_mut().cookie_file_picking = true;
        self.render_cookie_controls();
        let ui = Rc::clone(self);
        spawn_local(async move {
            let result = match args_obj(&[]) {
                Ok(args) => invoke("pick_cookie_file", args)
                    .await
                    .and_then(decode::<Option<String>>),
                Err(err) => Err(err),
            };
            match result {
                Ok(Some(path)) => {
                    ui.dom.cookie_browser_select.set_value("");
                    {
                        let mut state = ui.state.borrow_mut();
                        state.cookie_file = Some(path);
                        state.cookie_file_picking = false;
                        state.resolve_error = None;
                    }
                    ui.render_cookie_controls();
                    ui.render_resolve_error();
                    ui.render_resolve_controls();
                }
                Ok(None) => {
                    ui.state.borrow_mut().cookie_file_picking = false;
                    ui.render_cookie_controls();
                }
                Err(error) => {
                    {
                        let mut state = ui.state.borrow_mut();
                        state.cookie_file_picking = false;
                        state.resolve_error = Some(error);
                    }
                    ui.render_cookie_controls();
                    ui.render_resolve_error();
                    ui.render_resolve_controls();
                }
            }
        });
    }

    fn render_resolve_controls(&self) {
        let (resolving, submitting, retrying, has_metadata, resolve_error) = {
            let state = self.state.borrow();
            (
                state.resolving,
                state.submitting,
                state.retrying,
                state.metadata.is_some(),
                state.resolve_error.clone(),
            )
        };
        Self::set_disabled(&self.dom.resolve_btn, resolving);
        self.dom.url_input.set_read_only(resolving);
        self.dom.cookie_browser_select.set_disabled(resolving);
        self.dom
            .cookie_file_btn
            .set_disabled(resolving || self.state.borrow().cookie_file_picking);
        self.dom.cookie_file_clear_btn.set_disabled(resolving);
        self.dom.clear_sources.set_disabled(resolving);
        self.dom.resolve_btn.set_text_content(Some(if resolving {
            "解析中…"
        } else {
            "开始采集"
        }));
        self.dom.resolve_progress.set_hidden(!resolving);
        let retry_visible = resolve_error
            .as_ref()
            .map(|error| {
                !matches!(
                    error.code.as_str(),
                    "invalid_url" | "invalid_format" | "invalid_cookie_source"
                )
            })
            .unwrap_or(false);
        self.dom
            .resolve_retry_btn
            .set_hidden(!retry_visible || resolving);
        Self::set_disabled(&self.dom.resolve_retry_btn, resolving);
        Self::set_disabled(
            &self.dom.download_btn,
            submitting || retrying || !has_metadata,
        );
        self.dom
            .download_btn
            .set_text_content(Some(if submitting || retrying {
                "提交中…"
            } else {
                "下载所选格式"
            }));
    }

    fn sync_library(&self, restoring: bool) {
        let state = self.state.borrow();
        if !matches!(serde_json::to_string(&state.sources), Ok(json) if update_collection(&json, restoring).is_ok())
        {
            self.dom
                .copy_status
                .set_text_content(Some("资源库更新失败，请重新采集。"));
        }
    }

    fn restore_library(&self) {
        let raw = load_collection();
        let Ok(sources) = serde_json::from_str::<Vec<(String, Metadata)>>(&raw) else {
            invalid_history();
            return;
        };
        if sources.len() > SOURCE_LIMIT
            || sources.iter().any(|(source, metadata)| {
                validate_url(source).is_err() || validate_url(&metadata.original_url).is_err()
            })
        {
            invalid_history();
            return;
        }
        let mut state = self.state.borrow_mut();
        state.metadata = sources.first().map(|(_, metadata)| metadata.clone());
        state.sources = sources;
        drop(state);
        self.render_collection(0, true);
        self.render_meta_card();
        self.sync_library(true);
    }

    fn render_collection(&self, selected: usize, refresh: bool) {
        if let Err(error) = self.populate_collection(selected, refresh) {
            web_sys::console::error_1(&error);
            self.dom
                .copy_status
                .set_text_content(Some("资源列表加载失败，请重新采集。"));
        }
    }

    fn populate_collection(&self, selected: usize, refresh: bool) -> Result<(), JsValue> {
        let doc = self.dom.sources.owner_document().ok_or(JsValue::NULL)?;
        let state = self.state.borrow();
        let count = state.sources.len();
        self.dom
            .source_count
            .set_text_content(Some(&count.to_string()));
        self.dom.sources.set_text_content(None);
        let formats = state
            .sources
            .iter()
            .flat_map(|(_, metadata)| &metadata.formats);
        self.dom
            .copy_session
            .set_disabled(!formats.clone().any(|fmt| fmt.media_url.is_some()));
        let clean_count = formats
            .filter(|fmt| fmt.watermark == Some(false))
            .filter_map(|fmt| fmt.media_url.as_deref())
            .collect::<BTreeSet<_>>()
            .len();
        self.dom.copy_clean.set_disabled(clean_count == 0);
        self.dom
            .copy_clean
            .set_text_content(Some(&format!("复制全部无水印候选（{clean_count}）")));
        for (index, (source, metadata)) in state.sources.iter().enumerate() {
            let option = doc.create_element("option")?;
            let title = metadata.title.as_deref().unwrap_or(&metadata.platform);
            option.set_text_content(Some(&format!("#{} · {title} · {source}", index + 1)));
            self.dom.sources.append_child(&option)?;
        }
        self.dom.sources.set_selected_index(selected as i32);
        if !refresh {
            return Ok(());
        }
        self.dom.resources.set_text_content(None);
        self.dom.copy_status.set_text_content(None);
        self.dom.copy_manual.set_hidden(true);
        self.dom.copy_manual.set_value("");
        let Some((source, metadata)) = state.sources.get(selected) else {
            self.dom.copy_media.set_disabled(true);
            self.dom.copy_media.set_text_content(Some("未取得媒体原链"));
            return Ok(());
        };
        let row = |label: &str, url: &str, media: bool| -> Result<(), JsValue> {
            let item = doc.create_element("div")?;
            item.set_class_name(if media { "resource media" } else { "resource" });
            let caption = doc.create_element("span")?;
            caption.set_text_content(Some(label));
            let field = doc
                .create_element("input")?
                .dyn_into::<HtmlInputElement>()?;
            field.set_read_only(true);
            field.set_attribute("aria-label", label)?;
            field.set_value(url);
            let button = doc.create_element("button")?;
            button.set_class_name("secondary");
            button.set_attribute("aria-label", &format!("复制{label}链接"))?;
            button.set_text_content(Some("复制"));
            item.append_child(&caption)?;
            item.append_child(&field)?;
            item.append_child(&button)?;
            self.dom.resources.append_child(&item)?;
            Ok(())
        };
        row("来源", source, false)?;
        if metadata.url != *source {
            row("作品页", &metadata.url, false)?;
        }
        if let Some(cover) = metadata
            .thumbnail_url
            .as_deref()
            .filter(|url| url.starts_with("https://") || url.starts_with("http://"))
        {
            row("封面", cover, false)?;
        }
        let mut urls = BTreeSet::new();
        for format in &metadata.formats {
            if let Some(url) = &format.media_url {
                let mut label = format_option_label(format);
                if format.watermark.is_none() && format.video_codec.as_deref() != Some("none") {
                    label.push_str(" · 水印未知");
                }
                row(&label, url, true)?;
                urls.insert(url);
            }
        }
        self.dom.copy_media.set_disabled(urls.is_empty());
        self.dom
            .copy_media
            .set_text_content(Some(&if urls.is_empty() {
                "未取得媒体原链".to_string()
            } else {
                format!("复制当前来源媒体（{}）", urls.len())
            }));
        self.dom.resources.set_scroll_top(0);
        Ok(())
    }

    fn render_meta_card(&self) {
        let metadata = self.state.borrow().metadata.clone();
        if let Some(metadata) = metadata {
            let title = metadata
                .title
                .clone()
                .filter(|t| !t.trim().is_empty())
                .unwrap_or_else(|| "（无标题）".to_string());
            self.dom.meta_title.set_text_content(Some(&title));
            let mut parts = vec![metadata.platform.clone()];
            if let Some(extractor) = metadata.extractor.as_deref().filter(|e| !e.is_empty()) {
                parts.push(extractor.to_string());
            }
            if let Some(uploader) = metadata.uploader.as_deref().filter(|u| !u.is_empty()) {
                parts.push(uploader.to_string());
            }
            if let Some(duration) = format_duration(metadata.duration_seconds) {
                parts.push(duration);
            }
            if metadata.is_live {
                parts.push("直播".to_string());
            }
            self.dom
                .meta_meta
                .set_text_content(Some(&parts.join(" · ")));
            self.populate_formats(&metadata);
            self.dom.meta_card.set_hidden(false);
            self.dom.resolve_empty.set_hidden(true);
        } else {
            self.dom.meta_title.set_text_content(Some(""));
            self.dom.meta_meta.set_text_content(Some(""));
            self.dom.format_select.set_inner_html("");
            self.dom.meta_card.set_hidden(true);
            let (has_error, resolving) = {
                let state = self.state.borrow();
                (state.resolve_error.is_some(), state.resolving)
            };
            self.dom.resolve_empty.set_hidden(has_error || resolving);
        }
    }

    fn populate_formats(&self, metadata: &Metadata) {
        let doc = match web_sys::window().and_then(|w| w.document()) {
            Some(doc) => doc,
            None => return,
        };
        self.dom.format_select.set_inner_html("");
        let default_option = match doc.create_element("option") {
            Ok(el) => el,
            Err(_) => return,
        };
        let _ = default_option.set_attribute("value", "");
        default_option.set_text_content(Some("默认最佳（video+audio → mp4）"));
        let _ = self.dom.format_select.append_child(&default_option);
        let mut seen = std::collections::BTreeSet::new();
        for format in &metadata.formats {
            if format.format_id.is_empty() || !seen.insert(format.format_id.clone()) {
                continue;
            }
            let option = match doc.create_element("option") {
                Ok(el) => el,
                Err(_) => continue,
            };
            let _ = option.set_attribute("value", &format.format_id);
            option.set_text_content(Some(&format_option_label(format)));
            let _ = self.dom.format_select.append_child(&option);
        }
        self.dom.format_select.set_value("");
    }

    fn set_notice(&self, text: Option<&str>) {
        if let Some(text) = text {
            self.dom.download_status.set_text_content(Some(text));
            self.dom.download_status.set_hidden(false);
        } else {
            self.dom.download_status.set_text_content(Some(""));
            self.dom.download_status.set_hidden(true);
        }
    }

    fn render_queue_error(&self) {
        let error = {
            let state = self.state.borrow();
            state
                .queue_action_error
                .clone()
                .or_else(|| state.queue_error.clone())
        };
        if let Some(error) = error {
            self.dom
                .queue_error
                .set_text_content(Some(&friendly_error(&error)));
            self.dom.queue_error.set_hidden(false);
        } else {
            self.dom.queue_error.set_text_content(Some(""));
            self.dom.queue_error.set_hidden(true);
        }
    }

    fn viewport_height(&self) -> f64 {
        let height = self.dom.queue_scroll.client_height() as f64;
        if height > 0.0 {
            height
        } else {
            QUEUE_VIEWPORT_HEIGHT
        }
    }

    fn render_queue(&self) {
        {
            let state = self.state.borrow();
            if state.queue_pointer_down_at > 0.0
                && js_sys::Date::now() - state.queue_pointer_down_at < 1000.0
            {
                return;
            }
        }
        let (total, total_height, rows, queue_error_present, retrying) = {
            let state = self.state.borrow();
            let total = state.queue.total();
            let window = virtual_window(
                total,
                QUEUE_ROW_HEIGHT,
                self.viewport_height(),
                state.scroll_top,
                QUEUE_OVERSCAN,
            );
            let mut rows = Vec::with_capacity(window.len());
            for index in window.start..window.end {
                let task = state.queue.row(index).cloned();
                let canceling = task
                    .as_ref()
                    .map(|t| state.canceling.contains(&t.id))
                    .unwrap_or(false);
                let revealing = task
                    .as_ref()
                    .map(|t| state.revealing.contains(&t.id))
                    .unwrap_or(false);
                rows.push((index, task, canceling, revealing));
            }
            (
                total,
                window.total_height_px,
                rows,
                state.queue_error.is_some() || state.queue_action_error.is_some(),
                state.retrying,
            )
        };
        self.dom
            .queue_count
            .set_text_content(Some(&total.to_string()));
        self.dom
            .queue_empty
            .set_hidden(total != 0 || queue_error_present);
        self.dom.queue_scroll.set_hidden(total == 0);
        let _ = self
            .dom
            .queue_spacer
            .style()
            .set_property("height", &format!("{total_height:.0}px"));
        self.dom.queue_rows.set_inner_html("");
        if total == 0 {
            return;
        }
        let doc = match web_sys::window().and_then(|w| w.document()) {
            Some(doc) => doc,
            None => return,
        };
        for (index, task, canceling, revealing) in rows {
            let row = match doc.create_element("div") {
                Ok(el) => el,
                Err(_) => continue,
            };
            let _ = row.set_attribute(
                "style",
                &format!(
                    "top:{:.0}px;height:{:.0}px",
                    index as f64 * QUEUE_ROW_HEIGHT,
                    QUEUE_ROW_HEIGHT - 8.0
                ),
            );
            let Some(task) = task else {
                let _ = row.set_class_name("queue-row placeholder");
                row.set_text_content(Some(&format!("正在加载第 {} 项…", index + 1)));
                let _ = self.dom.queue_rows.append_child(&row);
                continue;
            };
            let _ = row.set_class_name(&format!("queue-row status-{}", task.status.css_class()));
            let _ = row.set_attribute("data-index", &index.to_string());
            let _ = row.set_attribute("role", "listitem");
            let _ = row.set_attribute("data-job-id", &task.id);
            let top = doc.create_element("div").ok();
            if let Some(top) = &top {
                let _ = top.set_class_name("row-top");
                let title = doc.create_element("span").ok();
                if let Some(title) = &title {
                    let _ = title.set_class_name("row-title");
                    title.set_text_content(Some(&task.display_title()));
                    let _ = top.append_child(title);
                }
                let badge = doc.create_element("span").ok();
                if let Some(badge) = &badge {
                    let _ = badge.set_class_name(&format!("badge {}", task.status.css_class()));
                    badge.set_text_content(Some(task.status.label_zh()));
                    let _ = top.append_child(badge);
                }
                let _ = row.append_child(top);
            }
            let bottom = doc.create_element("div").ok();
            if let Some(bottom) = &bottom {
                let _ = bottom.set_class_name("row-bottom");
                let track = doc.create_element("div").ok();
                if let Some(track) = &track {
                    let indeterminate = task.status == TaskStatus::Running && task.progress <= 0.0;
                    let _ = track.set_class_name(if indeterminate {
                        "progress-track indeterminate"
                    } else {
                        "progress-track"
                    });
                    let fill = doc.create_element("div").ok();
                    if let Some(fill) = &fill {
                        let _ = fill.set_class_name("progress-fill");
                        let percent = (task.progress.clamp(0.0, 1.0) * 100.0).round() as i64;
                        let _ = fill.set_attribute("style", &format!("width:{percent}%"));
                        let _ = track.append_child(fill);
                    }
                    let _ = bottom.append_child(track);
                }
                let pct = doc.create_element("span").ok();
                if let Some(pct) = &pct {
                    let _ = pct.set_class_name("row-percent");
                    let percent = (task.progress.clamp(0.0, 1.0) * 100.0).round() as i64;
                    pct.set_text_content(Some(&format!("{percent}%")));
                    let _ = bottom.append_child(pct);
                }
                let sub = doc.create_element("span").ok();
                if let Some(sub) = &sub {
                    let (text, extra_class) = match task.status {
                        TaskStatus::Failed => (
                            task.error
                                .as_deref()
                                .map(task_error_text)
                                .unwrap_or_else(|| {
                                    "下载失败：请点击「重试下载」再次尝试。".to_string()
                                }),
                            " error-text",
                        ),
                        TaskStatus::Canceled => ("已取消".to_string(), ""),
                        TaskStatus::Succeeded => {
                            if let Some(manifest) = &task.payload.manifest {
                                let dir = if manifest.output_dir.is_empty() {
                                    task.payload.output_dir.clone()
                                } else {
                                    manifest.output_dir.clone()
                                };
                                (
                                    format!("已保存 {} 个文件 · {}", manifest.files.len(), dir),
                                    "",
                                )
                            } else {
                                (task.payload.output_dir.clone(), "")
                            }
                        }
                        TaskStatus::Queued => {
                            let format = if task.payload.format_selector.is_empty() {
                                String::new()
                            } else {
                                format!("{} · ", task.payload.format_selector)
                            };
                            (format!("等待开始… · {format}{}", task.payload.url), "")
                        }
                        TaskStatus::Running => {
                            let format = if task.payload.format_selector.is_empty() {
                                String::new()
                            } else {
                                format!("{} · ", task.payload.format_selector)
                            };
                            (format!("正在下载… · {format}{}", task.payload.url), "")
                        }
                        _ => {
                            let format = if task.payload.format_selector.is_empty() {
                                String::new()
                            } else {
                                format!("{} · ", task.payload.format_selector)
                            };
                            (format!("{format}{}", task.payload.url), "")
                        }
                    };
                    let _ = sub.set_class_name(&format!("row-sub{extra_class}"));
                    sub.set_text_content(Some(&text));
                    let _ = sub.set_attribute("title", &text);
                    let _ = bottom.append_child(sub);
                }
                if task.is_active() {
                    let button = doc.create_element("button").ok();
                    if let Some(button) = &button {
                        let _ = button.set_class_name("cancel-btn");
                        let _ = button.set_attribute("type", "button");
                        let _ = button.set_attribute("data-action", "cancel");
                        let _ = button.set_attribute("data-job-id", &task.id);
                        if canceling {
                            button.set_text_content(Some("取消中…"));
                            let _ = button.set_attribute("disabled", "");
                        } else {
                            button.set_text_content(Some("取消"));
                        }
                        let _ = bottom.append_child(button);
                    }
                } else if task.status == TaskStatus::Failed {
                    let button = doc.create_element("button").ok();
                    if let Some(button) = &button {
                        let _ = button.set_class_name("retry-btn");
                        let _ = button.set_attribute("type", "button");
                        let _ = button.set_attribute("data-action", "retry");
                        let _ = button.set_attribute("data-job-id", &task.id);
                        let _ = button.set_attribute("data-url", &task.payload.url);
                        if !task.payload.format_selector.is_empty() {
                            let _ =
                                button.set_attribute("data-format", &task.payload.format_selector);
                        }
                        if retrying {
                            button.set_text_content(Some("重试中…"));
                            let _ = button.set_attribute("disabled", "");
                        } else {
                            button.set_text_content(Some("重试下载"));
                        }
                        let _ = bottom.append_child(button);
                    }
                } else if task.status == TaskStatus::Succeeded {
                    let button = doc.create_element("button").ok();
                    if let Some(button) = &button {
                        let _ = button.set_class_name("reveal-btn");
                        let _ = button.set_attribute("type", "button");
                        let _ = button.set_attribute("data-action", "reveal");
                        let _ = button.set_attribute("data-job-id", &task.id);
                        if revealing {
                            button.set_text_content(Some("打开中…"));
                            let _ = button.set_attribute("disabled", "");
                        } else {
                            button.set_text_content(Some("在访达中显示"));
                        }
                        let _ = bottom.append_child(button);
                    }
                }
                let _ = row.append_child(bottom);
            }
            let _ = self.dom.queue_rows.append_child(&row);
        }
    }

    fn collect_result(&self, url: String, metadata: Metadata, first: bool) {
        let mut state = self.state.borrow_mut();
        let previous = state
            .sources
            .get(self.dom.sources.selected_index() as usize)
            .map(|(source, _)| source.clone());
        state.sources.retain(|(source, _)| source != &url);
        state.sources.insert(0, (url, metadata));
        state.sources.truncate(SOURCE_LIMIT);
        let selected = if first {
            0
        } else {
            state
                .sources
                .iter()
                .position(|(source, _)| Some(source) == previous.as_ref())
                .unwrap_or(0)
        };
        if selected == 0 {
            state.metadata = Some(state.sources[0].1.clone());
        }
        drop(state);
        self.render_collection(selected, selected == 0);
        self.sync_library(false);
        if selected == 0 {
            self.render_meta_card();
            self.render_resolve_controls();
        }
    }

    fn start_resolve(self: &Rc<Self>) {
        if self.state.borrow().resolving || self.state.borrow().cookie_file_picking {
            return;
        }
        let raw = self.dom.url_input.value();
        self.dom.batch_summary.set_hidden(true);
        let (inputs, (cookie_browser, cookie_file)) =
            match collection_inputs(&raw).and_then(|inputs| {
                self.current_cookie_source()
                    .map(|cookies| (inputs, cookies))
            }) {
                Ok(batch) => batch,
                Err(error) => {
                    self.state.borrow_mut().resolve_error = Some(error);
                    self.render_meta_card();
                    self.render_resolve_error();
                    self.render_resolve_controls();
                    return;
                }
            };
        let total = inputs.len();
        let batch = raw.lines().filter(|line| !line.trim().is_empty()).count() > 1;
        {
            let mut state = self.state.borrow_mut();
            state.resolve_error = None;
            state.resolving = true;
            state.stop_batch = false;
        }
        self.dom.stop_batch.set_hidden(total < 2);
        self.dom.stop_batch.set_disabled(false);
        self.dom.stop_batch.set_text_content(Some("停止后续"));
        self.dom.batch_meter.set_hidden(total < 2);
        let _ = self
            .dom
            .batch_meter
            .set_attribute("max", &total.to_string());
        let _ = self.dom.batch_meter.set_attribute("value", "0");
        self.set_notice(None);
        self.dom.resolve_empty.set_hidden(true);
        if !batch {
            self.dom.meta_card.set_hidden(true);
        }
        self.render_resolve_error();
        self.render_resolve_controls();
        let ui = Rc::clone(self);
        spawn_local(async move {
            let mut success = 0;
            let mut pending = Vec::new();
            let mut errors = Vec::new();
            for (index, input) in inputs.into_iter().enumerate() {
                if ui.state.borrow().stop_batch {
                    pending.push(input);
                    continue;
                }
                ui.dom.resolve_progress.set_text_content(Some(&format!(
                    "正在解析 {}/{} · 已采集 {success} · 失败 {}",
                    index + 1,
                    total,
                    errors.len()
                )));
                ui.dom.stop_batch.set_hidden(index + 1 == total);
                let result =
                    Self::resolve_one(&input, cookie_browser.as_deref(), cookie_file.as_deref())
                        .await;
                match result {
                    Ok(metadata) => {
                        ui.collect_result(input, metadata, success == 0);
                        success += 1;
                    }
                    Err(error) => {
                        pending.push(input);
                        errors.push(error);
                    }
                }
                let _ = ui
                    .dom
                    .batch_meter
                    .set_attribute("value", &(index + 1).to_string());
            }
            let skipped = pending.len() - errors.len();
            ui.dom.stop_batch.set_hidden(true);
            ui.dom.batch_meter.set_hidden(true);
            if batch || success > 0 {
                ui.dom.url_input.set_value(&pending.join("\n"));
            }
            if batch {
                let summary = format!(
                    "成功 {success} · 失败 {} · 未处理 {skipped}{}",
                    errors.len(),
                    if pending.is_empty() {
                        " · 本批完成"
                    } else {
                        " · 剩余链接已保留在输入框"
                    }
                );
                ui.dom.batch_summary.set_text_content(Some(&summary));
                ui.dom.batch_summary.set_hidden(false);
            }
            ui.dom
                .resolve_retry_btn
                .set_text_content(Some(if skipped > 0 {
                    "继续采集剩余"
                } else {
                    "重试解析"
                }));
            let mut state = ui.state.borrow_mut();
            state.resolving = false;
            state.resolve_error = if errors.len() > 1 {
                let lines = errors
                    .iter()
                    .enumerate()
                    .map(|(index, error)| {
                        format!("剩余第 {} 条：{}", index + 1, friendly_error(error))
                    })
                    .collect::<Vec<_>>();
                Some(BridgeError::new("batch_failed", lines.join("\n")))
            } else {
                errors.pop()
            };
            drop(state);
            if success == 0 {
                ui.render_meta_card();
            }
            ui.render_resolve_error();
            ui.render_resolve_controls();
        });
    }

    async fn resolve_one(
        input: &str,
        browser: Option<&str>,
        file: Option<&str>,
    ) -> Result<Metadata, BridgeError> {
        if input.chars().any(char::is_whitespace) {
            return Err(BridgeError::new("invalid_url", "每行请只放一个完整链接。"));
        }
        let url = validate_url(input)?;
        let mut pairs = vec![("url", JsValue::from_str(&url))];
        if let Some(browser) = browser {
            pairs.push(("cookiesFromBrowser", JsValue::from_str(browser)));
        }
        if let Some(file) = file {
            pairs.push(("cookiesFile", JsValue::from_str(file)));
        }
        invoke("resolve_link", args_obj(&pairs)?)
            .await
            .and_then(decode::<Metadata>)
    }

    fn start_download(self: &Rc<Self>) {
        let metadata = self.state.borrow().metadata.clone();
        let Some(metadata) = metadata else {
            return;
        };
        let selected = self.dom.format_select.value();
        let format = if selected.trim().is_empty() {
            None
        } else {
            Some(selected.trim().to_string())
        };
        let url = metadata.original_url.clone();
        self.start_submit(url, format, false);
    }

    fn start_retry_download(self: &Rc<Self>, raw_url: String, raw_format: Option<String>) {
        let url = raw_url.trim().to_string();
        if url.is_empty() {
            return;
        }
        let format = raw_format
            .map(|value| value.trim().to_string())
            .filter(|value| !value.is_empty());
        self.start_submit(url, format, true);
    }

    fn start_submit(self: &Rc<Self>, url: String, format: Option<String>, retry: bool) {
        if self.state.borrow().submitting || self.state.borrow().retrying {
            return;
        }
        if let Err(error) = validate_format(format.as_deref()) {
            {
                let mut state = self.state.borrow_mut();
                if retry {
                    state.queue_action_error = Some(error);
                } else {
                    state.resolve_error = Some(error);
                }
            }
            self.render_resolve_error();
            self.render_queue_error();
            self.render_resolve_controls();
            return;
        }
        let (cookie_browser, cookie_file) = match self.current_cookie_source() {
            Ok(source) => source,
            Err(error) => {
                {
                    let mut state = self.state.borrow_mut();
                    if retry {
                        state.queue_action_error = Some(error);
                    } else {
                        state.resolve_error = Some(error);
                    }
                }
                self.render_resolve_error();
                self.render_queue_error();
                self.render_resolve_controls();
                return;
            }
        };
        {
            let mut state = self.state.borrow_mut();
            if retry {
                state.retrying = true;
                state.queue_action_error = None;
            } else {
                state.submitting = true;
                state.resolve_error = None;
            }
        }
        self.set_notice(None);
        self.render_resolve_error();
        self.render_queue_error();
        self.render_resolve_controls();
        self.render_queue();
        let ui = Rc::clone(self);
        spawn_local(async move {
            let format_value = match &format {
                Some(value) => JsValue::from_str(value),
                None => JsValue::NULL,
            };
            let mut pairs: Vec<(&str, JsValue)> =
                vec![("url", JsValue::from_str(&url)), ("format", format_value)];
            if let Some(browser) = cookie_browser.as_deref() {
                pairs.push(("cookiesFromBrowser", JsValue::from_str(browser)));
            }
            if let Some(file) = cookie_file.as_deref() {
                pairs.push(("cookiesFile", JsValue::from_str(file)));
            }
            let result = match args_obj(&pairs) {
                Ok(args) => invoke("submit_download", args)
                    .await
                    .and_then(decode::<Task>),
                Err(err) => Err(err),
            };
            match result {
                Ok(task) => {
                    {
                        let mut state = ui.state.borrow_mut();
                        state.submitting = false;
                        state.retrying = false;
                        if retry {
                            state.queue_action_error = None;
                        } else {
                            state.resolve_error = None;
                        }
                    }
                    let notice = if retry {
                        format!("已重新加入下载队列：{}，可在队列查看进度。", task.id)
                    } else {
                        format!(
                            "已加入下载队列：{}，完成后可在队列点「在访达中显示」。",
                            task.id
                        )
                    };
                    ui.set_notice(Some(&notice));
                    ui.render_resolve_error();
                    ui.render_queue_error();
                    ui.render_resolve_controls();
                    ui.poll_queue().await;
                }
                Err(error) => {
                    {
                        let mut state = ui.state.borrow_mut();
                        state.submitting = false;
                        state.retrying = false;
                        if retry {
                            state.queue_action_error = Some(error);
                        } else {
                            state.resolve_error = Some(error);
                        }
                    }
                    ui.render_resolve_error();
                    ui.render_queue_error();
                    ui.render_resolve_controls();
                    ui.render_queue();
                }
            }
        });
    }

    fn start_reveal(self: &Rc<Self>, raw_job_id: String) {
        let job_id = match validate_job_id(&raw_job_id) {
            Ok(id) => id,
            Err(error) => {
                self.state.borrow_mut().queue_action_error = Some(error);
                self.render_queue_error();
                return;
            }
        };
        {
            let mut state = self.state.borrow_mut();
            if state.revealing.contains(&job_id) {
                return;
            }
            state.revealing.insert(job_id.clone());
            state.queue_action_error = None;
        }
        self.render_queue();
        let ui = Rc::clone(self);
        spawn_local(async move {
            let result = match args_obj(&[("jobId", JsValue::from_str(&job_id))]) {
                Ok(args) => invoke("reveal_download", args).await.map(|_| ()),
                Err(err) => Err(err),
            };
            match result {
                Ok(()) => {
                    {
                        let mut state = ui.state.borrow_mut();
                        state.revealing.remove(&job_id);
                        state.queue_action_error = None;
                    }
                    ui.set_notice(Some("已在访达中显示保存位置。"));
                    ui.render_queue_error();
                    ui.render_queue();
                }
                Err(error) => {
                    {
                        let mut state = ui.state.borrow_mut();
                        state.revealing.remove(&job_id);
                        state.queue_action_error = Some(error);
                    }
                    ui.render_queue_error();
                    ui.render_queue();
                }
            }
        });
    }

    fn start_cancel(self: &Rc<Self>, raw_job_id: String) {
        let job_id = match validate_job_id(&raw_job_id) {
            Ok(id) => id,
            Err(error) => {
                self.state.borrow_mut().queue_action_error = Some(error);
                self.render_queue_error();
                return;
            }
        };
        {
            let mut state = self.state.borrow_mut();
            if state.canceling.contains(&job_id) {
                return;
            }
            state.canceling.insert(job_id.clone());
            state.queue_action_error = None;
        }
        self.render_queue();
        let ui = Rc::clone(self);
        spawn_local(async move {
            let result = match args_obj(&[("jobId", JsValue::from_str(&job_id))]) {
                Ok(args) => invoke("cancel_job", args).await.and_then(decode::<Task>),
                Err(err) => Err(err),
            };
            match result {
                Ok(task) => {
                    {
                        let mut state = ui.state.borrow_mut();
                        if task.status.is_terminal() {
                            state.canceling.remove(&task.id);
                        }
                    }
                    ui.render_queue_error();
                    ui.poll_queue().await;
                }
                Err(error) => {
                    {
                        let mut state = ui.state.borrow_mut();
                        state.canceling.remove(&job_id);
                        state.queue_action_error = Some(error);
                    }
                    ui.render_queue();
                    ui.render_queue_error();
                }
            }
        });
    }

    async fn poll_queue(self: &Rc<Self>) {
        if self.state.borrow().queue_fetching {
            self.state.borrow_mut().queue_fetch_pending = true;
            return;
        }
        loop {
            self.state.borrow_mut().queue_fetching = true;
            let (page_size, total, scroll_top, viewport) = {
                let state = self.state.borrow();
                (
                    state.queue.page_size(),
                    state.queue.total(),
                    state.scroll_top,
                    self.viewport_height(),
                )
            };
            let window = virtual_window(
                total,
                QUEUE_ROW_HEIGHT,
                viewport,
                scroll_top,
                QUEUE_OVERSCAN,
            );
            let (first_page, last_page) = if total == 0 {
                (0, 0)
            } else {
                (
                    window.start / page_size,
                    window.end.saturating_sub(1) / page_size,
                )
            };
            let mut last_error: Option<BridgeError> = None;
            for page_index in first_page..=last_page {
                let offset = page_index * page_size;
                let args = match args_obj(&[
                    ("offset", JsValue::from_f64(offset as f64)),
                    ("limit", JsValue::from_f64(page_size as f64)),
                ]) {
                    Ok(args) => args,
                    Err(err) => {
                        last_error = Some(err);
                        break;
                    }
                };
                match invoke("queue_page", args).await.and_then(decode::<JobPage>) {
                    Ok(page) => {
                        {
                            let mut state = self.state.borrow_mut();
                            state.queue.insert_page(&page, page_index);
                            let terminal: Vec<String> = page
                                .items
                                .iter()
                                .filter(|task| task.status.is_terminal())
                                .map(|task| task.id.clone())
                                .collect();
                            for id in terminal {
                                state.canceling.remove(&id);
                            }
                            state.queue_error = None;
                        }
                        self.render_queue_error();
                        self.render_queue();
                    }
                    Err(error) => {
                        last_error = Some(error);
                        break;
                    }
                }
            }
            let pending = {
                let mut state = self.state.borrow_mut();
                state.queue_fetching = false;
                if let Some(error) = last_error {
                    state.queue_error = Some(error);
                }
                let pending = state.queue_fetch_pending;
                state.queue_fetch_pending = false;
                pending
            };
            self.render_queue_error();
            self.render_queue();
            if !pending {
                break;
            }
        }
    }

    async fn check_health(self: &Rc<Self>) {
        let result = match args_obj(&[]) {
            Ok(args) => invoke("core_health", args)
                .await
                .and_then(decode::<HealthSummary>),
            Err(err) => Err(err),
        };
        match result {
            Ok(health) => {
                let mut state = self.state.borrow_mut();
                state.health = Some(health);
                state.core_error = None;
            }
            Err(error) => {
                let mut state = self.state.borrow_mut();
                state.health = None;
                state.core_error = Some(error);
            }
        }
        self.render_health();
    }

    fn has_active_or_canceling(&self) -> bool {
        let state = self.state.borrow();
        if !state.canceling.is_empty() || state.retrying || !state.revealing.is_empty() {
            return true;
        }
        let total = state.queue.total();
        let window = virtual_window(
            total,
            QUEUE_ROW_HEIGHT,
            self.viewport_height(),
            state.scroll_top,
            QUEUE_OVERSCAN,
        );
        for index in window.start..window.end {
            if state
                .queue
                .row(index)
                .map(|t| t.is_active())
                .unwrap_or(false)
            {
                return true;
            }
        }
        false
    }

    fn attach(self: &Rc<Self>) -> Result<(), JsValue> {
        let ui = Rc::clone(self);
        let stop = Closure::<dyn FnMut(Event)>::new(move |_: Event| {
            ui.state.borrow_mut().stop_batch = true;
            ui.dom.stop_batch.set_disabled(true);
            ui.dom
                .stop_batch
                .set_text_content(Some("当前条目完成后停止"));
        });
        self.dom
            .stop_batch
            .add_event_listener_with_callback("click", stop.as_ref().unchecked_ref())?;
        stop.forget();

        for (button, clean_only) in [
            (&self.dom.copy_session, false),
            (&self.dom.copy_clean, true),
        ] {
            let ui = Rc::clone(self);
            let copy = Closure::<dyn FnMut(Event)>::new(move |_: Event| {
                let links = js_sys::Array::new();
                for (_, metadata) in &ui.state.borrow().sources {
                    for format in &metadata.formats {
                        if clean_only && format.watermark != Some(false) {
                            continue;
                        }
                        if let Some(url) = &format.media_url {
                            links.push(&JsValue::from_str(url));
                        }
                    }
                }
                copy_collected_links(&links);
            });
            button.add_event_listener_with_callback("click", copy.as_ref().unchecked_ref())?;
            copy.forget();
        }

        let ui = Rc::clone(self);
        let select = Closure::<dyn FnMut(Event)>::new(move |event: Event| {
            let mut state = ui.state.borrow_mut();
            let index = ui.dom.sources.selected_index() as usize;
            if event.type_() == "click" {
                if state.resolving {
                    return;
                }
                state.sources.clear();
                state.metadata = None;
                state.resolve_error = None;
                ui.dom.batch_summary.set_hidden(true);
            } else {
                let Some((_, metadata)) = state.sources.get(index) else {
                    return;
                };
                state.metadata = Some(metadata.clone());
            }
            drop(state);
            ui.set_notice(None);
            ui.render_resolve_error();
            ui.render_meta_card();
            ui.render_resolve_controls();
            ui.render_collection(index, true);
            if event.type_() == "click" {
                ui.sync_library(false);
            }
        });
        self.dom
            .sources
            .add_event_listener_with_callback("change", select.as_ref().unchecked_ref())?;
        self.dom
            .clear_sources
            .add_event_listener_with_callback("click", select.as_ref().unchecked_ref())?;
        select.forget();

        let submit_ui = Rc::clone(self);
        let submit_handler = Closure::<dyn FnMut(Event)>::wrap(Box::new(move |event: Event| {
            event.prevent_default();
            submit_ui.start_resolve();
        }));
        self.dom
            .resolve_form
            .add_event_listener_with_callback("submit", submit_handler.as_ref().unchecked_ref())?;
        submit_handler.forget();

        let resolve_retry_ui = Rc::clone(self);
        let resolve_retry_handler =
            Closure::<dyn FnMut(Event)>::wrap(Box::new(move |_event: Event| {
                resolve_retry_ui.start_resolve();
            }));
        self.dom
            .resolve_retry_btn
            .add_event_listener_with_callback(
                "click",
                resolve_retry_handler.as_ref().unchecked_ref(),
            )?;
        resolve_retry_handler.forget();

        let browser_ui = Rc::clone(self);
        let browser_handler = Closure::<dyn FnMut(Event)>::wrap(Box::new(move |_event: Event| {
            let selected = browser_ui.dom.cookie_browser_select.value();
            if !selected.trim().is_empty() {
                browser_ui.state.borrow_mut().cookie_file = None;
            }
            browser_ui.render_cookie_controls();
        }));
        self.dom
            .cookie_browser_select
            .add_event_listener_with_callback("change", browser_handler.as_ref().unchecked_ref())?;
        browser_handler.forget();

        let pick_ui = Rc::clone(self);
        let pick_handler = Closure::<dyn FnMut(Event)>::wrap(Box::new(move |_event: Event| {
            pick_ui.pick_cookie_file();
        }));
        self.dom
            .cookie_file_btn
            .add_event_listener_with_callback("click", pick_handler.as_ref().unchecked_ref())?;
        pick_handler.forget();

        let clear_ui = Rc::clone(self);
        let clear_handler = Closure::<dyn FnMut(Event)>::wrap(Box::new(move |_event: Event| {
            clear_ui.clear_cookie_file();
        }));
        self.dom
            .cookie_file_clear_btn
            .add_event_listener_with_callback("click", clear_handler.as_ref().unchecked_ref())?;
        clear_handler.forget();

        let download_ui = Rc::clone(self);
        let download_handler = Closure::<dyn FnMut(Event)>::wrap(Box::new(move |_event: Event| {
            download_ui.start_download();
        }));
        self.dom
            .download_btn
            .add_event_listener_with_callback("click", download_handler.as_ref().unchecked_ref())?;
        download_handler.forget();

        let scroll_ui = Rc::clone(self);
        let scroll_handler = Closure::<dyn FnMut(Event)>::wrap(Box::new(move |_event: Event| {
            let top = scroll_ui.dom.queue_scroll.scroll_top() as f64;
            scroll_ui.state.borrow_mut().scroll_top = top;
            scroll_ui.render_queue();
            let ui = Rc::clone(&scroll_ui);
            spawn_local(async move {
                ui.poll_queue().await;
            });
        }));
        self.dom
            .queue_scroll
            .add_event_listener_with_callback("scroll", scroll_handler.as_ref().unchecked_ref())?;
        scroll_handler.forget();

        let down_ui = Rc::clone(self);
        let down_handler = Closure::<dyn FnMut(Event)>::wrap(Box::new(move |_event: Event| {
            down_ui.state.borrow_mut().queue_pointer_down_at = js_sys::Date::now();
        }));
        self.dom.queue_rows.add_event_listener_with_callback(
            "pointerdown",
            down_handler.as_ref().unchecked_ref(),
        )?;
        down_handler.forget();

        let up_ui = Rc::clone(self);
        let up_handler = Closure::<dyn FnMut(Event)>::wrap(Box::new(move |_event: Event| {
            up_ui.state.borrow_mut().queue_pointer_down_at = 0.0;
        }));
        let window = web_sys::window().ok_or_else(|| JsValue::from_str("no window"))?;
        window
            .add_event_listener_with_callback("pointerup", up_handler.as_ref().unchecked_ref())?;
        window.add_event_listener_with_callback(
            "pointercancel",
            up_handler.as_ref().unchecked_ref(),
        )?;
        up_handler.forget();

        let cancel_ui = Rc::clone(self);
        let cancel_handler = Closure::<dyn FnMut(Event)>::wrap(Box::new(move |event: Event| {
            let Some(target) = event.target() else {
                return;
            };
            let Ok(mut element) = target.dyn_into::<web_sys::Element>() else {
                return;
            };
            loop {
                if let Some(action) = element.get_attribute("data-action") {
                    match action.as_str() {
                        "cancel" => {
                            if let Some(job_id) = element.get_attribute("data-job-id") {
                                cancel_ui.start_cancel(job_id);
                            }
                            return;
                        }
                        "retry" => {
                            if let Some(url) = element.get_attribute("data-url") {
                                let format = element.get_attribute("data-format");
                                cancel_ui.start_retry_download(url, format);
                            }
                            return;
                        }
                        "reveal" => {
                            if let Some(job_id) = element.get_attribute("data-job-id") {
                                cancel_ui.start_reveal(job_id);
                            }
                            return;
                        }
                        _ => {}
                    }
                }
                if element.id() == "queue-rows" {
                    return;
                }
                match element.parent_element() {
                    Some(parent) => element = parent,
                    None => return,
                }
            }
        }));
        self.dom
            .queue_rows
            .add_event_listener_with_callback("click", cancel_handler.as_ref().unchecked_ref())?;
        cancel_handler.forget();
        Ok(())
    }

    fn spawn_poll(self: Rc<Self>) {
        spawn_local(async move {
            let mut ticks: u32 = 0;
            loop {
                let active = self.has_active_or_canceling();
                sleep_ms(if active { 120 } else { 400 }).await;
                ticks = ticks.wrapping_add(1);
                self.poll_queue().await;
                if ticks % 12 == 0 && self.state.borrow().core_error.is_some() {
                    self.check_health().await;
                }
            }
        });
    }
}

#[wasm_bindgen(start)]
pub fn main() -> Result<(), JsValue> {
    console_error_panic_hook::set_once();
    let ui = Rc::new(Ui::new()?);
    ui.attach()?;
    ui.restore_library();
    ui.render_resolve_controls();
    ui.render_cookie_controls();
    let checker = Rc::clone(&ui);
    spawn_local(async move {
        checker.check_health().await;
    });
    let poller = Rc::clone(&ui);
    poller.spawn_poll();
    spawn_local(async move {
        ui.poll_queue().await;
    });
    Ok(())
}
