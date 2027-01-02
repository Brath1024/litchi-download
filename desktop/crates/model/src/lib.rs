//! Shared typed DTOs, validation, and virtual-list/pagination helpers for the desktop bridge.

use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::fmt;
use std::path::{Path, PathBuf};

pub const MAX_URL_LENGTH: usize = 2048;
pub const MAX_FORMAT_LENGTH: usize = 120;
pub const DEFAULT_FORMAT: &str = "bestvideo*+bestaudio/best";
pub const SUPPORTED_COOKIE_BROWSERS: [&str; 9] = [
    "chrome", "safari", "edge", "firefox", "chromium", "brave", "opera", "vivaldi", "whale",
];
pub const MAX_COOKIE_FILE_PATH: usize = 1024;
pub const QUEUE_PAGE_SIZE: usize = 100;
pub const MAX_QUEUE_PAGE: usize = 200;
pub const QUEUE_ROW_HEIGHT: f64 = 64.0;
pub const QUEUE_VIEWPORT_HEIGHT: f64 = 420.0;
pub const QUEUE_OVERSCAN: usize = 4;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct BridgeError {
    pub code: String,
    pub message: String,
}

impl BridgeError {
    pub fn new(code: &str, message: impl Into<String>) -> Self {
        Self {
            code: code.to_string(),
            message: message.into(),
        }
    }
}

impl fmt::Display for BridgeError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}: {}", self.code, self.message)
    }
}

impl std::error::Error for BridgeError {}

pub fn validate_url(raw: &str) -> Result<String, BridgeError> {
    let url = raw.trim();
    if url.is_empty() || url.len() > MAX_URL_LENGTH {
        return Err(BridgeError::new(
            "invalid_url",
            format!("url must be 1..{MAX_URL_LENGTH} characters"),
        ));
    }
    if url.chars().any(|c| (c as u32) < 0x20 || c == '\u{7f}') {
        return Err(BridgeError::new(
            "invalid_url",
            "url must not contain control characters",
        ));
    }
    let (scheme, rest) = url
        .split_once("://")
        .ok_or_else(|| BridgeError::new("invalid_url", "url is malformed"))?;
    let scheme = scheme.to_ascii_lowercase();
    if scheme != "http" && scheme != "https" {
        return Err(BridgeError::new(
            "invalid_url",
            "url scheme must be http or https",
        ));
    }
    let authority = rest.split(['/', '?', '#']).next().unwrap_or_default();
    if authority.is_empty() {
        return Err(BridgeError::new("invalid_url", "url must include a host"));
    }
    if authority.contains('@') {
        return Err(BridgeError::new(
            "invalid_url",
            "url must not contain credentials",
        ));
    }
    let (host, port) = if let Some(stripped) = authority.strip_prefix('[') {
        let end = stripped
            .find(']')
            .ok_or_else(|| BridgeError::new("invalid_url", "url is malformed"))?;
        let host = &stripped[..end];
        let tail = &stripped[end + 1..];
        let port = if let Some(p) = tail.strip_prefix(':') {
            Some(p)
        } else if tail.is_empty() {
            None
        } else {
            return Err(BridgeError::new("invalid_url", "url is malformed"));
        };
        (host, port)
    } else if let Some((h, p)) = authority.rsplit_once(':') {
        (h, Some(p))
    } else {
        (authority, None)
    };
    if host.is_empty() {
        return Err(BridgeError::new("invalid_url", "url must include a host"));
    }
    if let Some(port) = port {
        if port.is_empty() || !port.chars().all(|c| c.is_ascii_digit()) {
            return Err(BridgeError::new("invalid_url", "url is malformed"));
        }
        let port: u32 = port
            .parse()
            .map_err(|_| BridgeError::new("invalid_url", "url is malformed"))?;
        if port == 0 || port > 65535 {
            return Err(BridgeError::new("invalid_url", "url port is out of range"));
        }
    }
    Ok(url.to_string())
}

pub const DOUYIN_OPEN_HOSTS: [&str; 6] = [
    "www.douyin.com",
    "douyin.com",
    "m.douyin.com",
    "v.douyin.com",
    "www.iesdouyin.com",
    "iesdouyin.com",
];

pub fn validate_douyin_open_url(raw: &str) -> Result<String, BridgeError> {
    let url = validate_url(raw)?;
    let (scheme, rest) = url
        .split_once("://")
        .ok_or_else(|| BridgeError::new("invalid_douyin_url", "抖音原视频链接格式无效"))?;
    if !scheme.eq_ignore_ascii_case("https") {
        return Err(BridgeError::new(
            "invalid_douyin_url",
            "仅支持打开 HTTPS 抖音原视频页面",
        ));
    }
    let authority = rest.split(['/', '?', '#']).next().unwrap_or_default();
    if authority.contains(':') {
        return Err(BridgeError::new(
            "invalid_douyin_url",
            "仅支持默认端口的抖音原视频页面",
        ));
    }
    let host = authority.to_ascii_lowercase();
    if !DOUYIN_OPEN_HOSTS.contains(&host.as_str()) {
        return Err(BridgeError::new(
            "invalid_douyin_url",
            "仅支持打开抖音原视频页面",
        ));
    }
    Ok(url)
}

pub const SOURCE_LIMIT: usize = 30;

pub fn collection_inputs(raw: &str) -> Result<Vec<String>, BridgeError> {
    let mut inputs = Vec::new();
    for line in raw.lines().map(str::trim).filter(|line| !line.is_empty()) {
        let mut links = line.split_whitespace().filter(|word| {
            word.split_once("://").is_some_and(|(scheme, _)| {
                scheme.eq_ignore_ascii_case("https") || scheme.eq_ignore_ascii_case("http")
            })
        });
        let input = match (links.next(), links.next()) {
            (Some(link), None) => link,
            _ => line,
        };
        if !inputs.iter().any(|existing| existing == input) {
            if inputs.len() == SOURCE_LIMIT {
                return Err(BridgeError::new(
                    "invalid_url",
                    "每批最多 30 个来源，请分批采集。",
                ));
            }
            inputs.push(input.to_owned());
        }
    }
    if inputs.is_empty() {
        return Err(BridgeError::new("invalid_url", "empty input"));
    }
    Ok(inputs)
}

pub fn validate_format(selector: Option<&str>) -> Result<String, BridgeError> {
    let Some(selector) = selector else {
        return Ok(DEFAULT_FORMAT.to_string());
    };
    let selector = selector.trim();
    if selector.is_empty() || selector.len() > MAX_FORMAT_LENGTH {
        return Err(BridgeError::new(
            "invalid_format",
            format!("format must be 1..{MAX_FORMAT_LENGTH} characters"),
        ));
    }
    let allowed = |c: char| {
        c.is_ascii_alphanumeric()
            || matches!(
                c,
                '_' | '.'
                    | '+'
                    | '-'
                    | '/'
                    | '*'
                    | '['
                    | ']'
                    | '='
                    | '<'
                    | '>'
                    | ':'
                    | ','
                    | '~'
                    | ' '
            )
    };
    if !selector.chars().all(allowed) {
        return Err(BridgeError::new(
            "invalid_format",
            "format contains characters outside the allowed set",
        ));
    }
    Ok(selector.to_string())
}

pub fn validate_cookie_source(
    browser: Option<&str>,
    file: Option<&str>,
) -> Result<(Option<String>, Option<String>), BridgeError> {
    let browser = browser
        .map(str::trim)
        .filter(|value| !value.is_empty())
        .map(str::to_ascii_lowercase);
    if let Some(value) = browser.as_deref() {
        if !SUPPORTED_COOKIE_BROWSERS.contains(&value) {
            return Err(BridgeError::new(
                "invalid_cookie_source",
                "不支持的本机浏览器选项；支持 chrome/safari/edge/firefox/chromium/brave/opera/vivaldi/whale。",
            ));
        }
    }
    let file = file
        .map(str::trim)
        .filter(|value| !value.is_empty())
        .map(str::to_string);
    if let Some(value) = file.as_deref() {
        if value.len() > MAX_COOKIE_FILE_PATH || value.chars().any(|c| c.is_control()) {
            return Err(BridgeError::new(
                "invalid_cookie_source",
                "所选 cookie 文件路径无效：不能包含控制字符且长度不能超过 1024。",
            ));
        }
    }
    if browser.is_some() && file.is_some() {
        return Err(BridgeError::new(
            "invalid_cookie_source",
            "Cookie 来源只能选择一种：本机浏览器或 cookie 文件，不能同时指定。",
        ));
    }
    Ok((browser, file))
}

pub fn validate_job_id(job_id: &str) -> Result<String, BridgeError> {
    let valid = !job_id.is_empty()
        && job_id.len() <= 64
        && job_id
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-');
    if !valid {
        return Err(BridgeError::new(
            "invalid_job_id",
            "job id must match [A-Za-z0-9_-]{1,64}",
        ));
    }
    Ok(job_id.to_string())
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct FormatOption {
    pub format_id: String,
    pub media_url: Option<String>,
    pub ext: Option<String>,
    pub width: Option<i64>,
    pub height: Option<i64>,
    pub fps: Option<f64>,
    pub video_codec: Option<String>,
    pub audio_codec: Option<String>,
    pub has_video: bool,
    pub has_audio: bool,
    pub filesize_bytes: Option<i64>,
    pub bitrate_kbps: Option<f64>,
    pub protocol: Option<String>,
    #[serde(default)]
    pub watermark: Option<bool>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Subtitle {
    pub language: String,
    pub ext: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Engine {
    pub name: String,
    pub version: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Metadata {
    pub schema_version: String,
    pub platform: String,
    pub extractor: Option<String>,
    pub id: Option<String>,
    pub title: Option<String>,
    pub url: String,
    pub original_url: String,
    pub uploader: Option<String>,
    pub duration_seconds: Option<f64>,
    pub upload_date: Option<String>,
    pub thumbnail_url: Option<String>,
    pub is_live: bool,
    pub formats: Vec<FormatOption>,
    pub subtitles: Vec<Subtitle>,
    pub fetched_at: String,
    pub engine: Engine,
}

pub fn human_size(bytes: i64) -> String {
    if bytes < 0 {
        return "-".to_string();
    }
    let value = bytes as f64;
    if value >= 1024.0 * 1024.0 * 1024.0 {
        format!("{:.2} GB", value / (1024.0 * 1024.0 * 1024.0))
    } else if value >= 1024.0 * 1024.0 {
        format!("{:.1} MB", value / (1024.0 * 1024.0))
    } else if value >= 1024.0 {
        format!("{:.1} KB", value / 1024.0)
    } else {
        format!("{} B", bytes)
    }
}

pub fn format_option_label(fmt: &FormatOption) -> String {
    let mut parts = Vec::new();
    if !fmt.format_id.is_empty() {
        parts.push(fmt.format_id.clone());
    }
    match (fmt.width, fmt.height) {
        (Some(w), Some(h)) if w > 0 && h > 0 => parts.push(format!("{w}x{h}")),
        (_, Some(h)) if h > 0 => parts.push(format!("{h}p")),
        _ => {}
    }
    if let Some(ext) = fmt.ext.as_deref().filter(|e| !e.is_empty()) {
        parts.push(ext.to_string());
    }
    if let Some(codec) = fmt
        .video_codec
        .as_deref()
        .filter(|c| !c.is_empty() && *c != "none")
    {
        parts.push(codec.to_string());
    }
    if let Some(bytes) = fmt.filesize_bytes.filter(|b| *b > 0) {
        parts.push(human_size(bytes));
    }
    match fmt.watermark {
        Some(true) => parts.push("带水印".to_string()),
        Some(false) => parts.push("无水印候选".to_string()),
        None => {}
    }
    if parts.is_empty() {
        "format".to_string()
    } else {
        parts.join(" · ")
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
pub enum TaskStatus {
    Queued,
    Running,
    Paused,
    Succeeded,
    Failed,
    Canceled,
}

impl TaskStatus {
    pub fn is_terminal(self) -> bool {
        matches!(self, Self::Succeeded | Self::Failed | Self::Canceled)
    }

    pub fn label_zh(self) -> &'static str {
        match self {
            Self::Queued => "排队中",
            Self::Running => "下载中",
            Self::Paused => "已暂停",
            Self::Succeeded => "已完成",
            Self::Failed => "失败",
            Self::Canceled => "已取消",
        }
    }

    pub fn css_class(self) -> &'static str {
        match self {
            Self::Queued => "queued",
            Self::Running => "running",
            Self::Paused => "paused",
            Self::Succeeded => "succeeded",
            Self::Failed => "failed",
            Self::Canceled => "canceled",
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Default)]
#[serde(rename_all = "camelCase")]
pub struct ManifestFile {
    #[serde(default)]
    pub path: String,
    #[serde(default)]
    pub kind: String,
    #[serde(default)]
    pub size_bytes: i64,
    #[serde(default)]
    pub sha256: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Default)]
#[serde(rename_all = "camelCase")]
pub struct ManifestSource {
    #[serde(default)]
    pub title: Option<String>,
    #[serde(default)]
    pub platform: String,
    #[serde(default)]
    pub duration_seconds: Option<f64>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Default)]
#[serde(rename_all = "camelCase")]
pub struct Manifest {
    #[serde(default)]
    pub schema_version: String,
    #[serde(default)]
    pub task_id: String,
    #[serde(default)]
    pub status: String,
    #[serde(default)]
    pub source: Option<ManifestSource>,
    #[serde(default)]
    pub output_dir: String,
    #[serde(default)]
    pub files: Vec<ManifestFile>,
    #[serde(default)]
    pub engine: Option<Engine>,
    #[serde(default)]
    pub ffmpeg: Option<serde_json::Value>,
    #[serde(default)]
    pub created_at: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Default)]
#[serde(rename_all = "camelCase")]
pub struct TaskPayload {
    #[serde(default)]
    pub url: String,
    #[serde(default)]
    pub output_dir: String,
    #[serde(default)]
    pub format_selector: String,
    #[serde(default)]
    pub manifest: Option<Manifest>,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Task {
    pub id: String,
    pub kind: String,
    pub status: TaskStatus,
    pub progress: f64,
    pub error: Option<String>,
    pub created_at: String,
    pub updated_at: String,
    pub payload: TaskPayload,
}

impl Task {
    pub fn is_active(&self) -> bool {
        !self.status.is_terminal()
    }

    pub fn display_title(&self) -> String {
        if let Some(manifest) = &self.payload.manifest {
            if let Some(source) = &manifest.source {
                if let Some(title) = source.title.as_deref().filter(|t| !t.trim().is_empty()) {
                    return title.to_string();
                }
            }
        }
        if !self.payload.url.is_empty() {
            return self.payload.url.clone();
        }
        self.id.clone()
    }
}

/// Resolves the Finder reveal target from core-provided task paths only.
/// Never accepts paths from the UI; the task must have finished successfully.
/// The payload output directory is authoritative and every target must stay
/// inside it (no absolute paths, `..`, symlinks, or manifest directory mismatch).
pub fn reveal_target(task: &Task) -> Result<PathBuf, BridgeError> {
    if task.status != TaskStatus::Succeeded {
        return Err(BridgeError::new(
            "task_not_ready",
            "该任务尚未成功完成，无法在访达中显示保存位置。",
        ));
    }
    let payload_dir_raw = task.payload.output_dir.trim();
    let payload_dir = Path::new(payload_dir_raw);
    if payload_dir_raw.is_empty() || !payload_dir.is_absolute() {
        return Err(BridgeError::new(
            "output_missing",
            "任务保存目录无效或不存在，无法在访达中显示。",
        ));
    }
    let job_dir = payload_dir.canonicalize().map_err(|_| {
        BridgeError::new(
            "output_missing",
            "下载文件或保存位置已不存在，可能已被移动或删除。",
        )
    })?;
    if !job_dir.is_dir() {
        return Err(BridgeError::new(
            "output_missing",
            "下载文件或保存位置已不存在，可能已被移动或删除。",
        ));
    }
    if is_app_bundle_name(&job_dir) {
        return Err(BridgeError::new(
            "unsafe_target",
            "保存位置指向应用包目录，已拒绝在访达中显示。",
        ));
    }
    if let Some(manifest) = &task.payload.manifest {
        let manifest_dir_raw = manifest.output_dir.trim();
        if !manifest_dir_raw.is_empty() {
            let manifest_dir = Path::new(manifest_dir_raw);
            if !manifest_dir.is_absolute() {
                return Err(BridgeError::new(
                    "invalid_manifest",
                    "任务清单中的输出目录无效，已拒绝在访达中显示。",
                ));
            }
            let manifest_dir_canon = manifest_dir.canonicalize().map_err(|_| {
                BridgeError::new(
                    "invalid_manifest",
                    "任务清单中的输出目录不存在，已拒绝在访达中显示。",
                )
            })?;
            if manifest_dir_canon != job_dir {
                return Err(BridgeError::new(
                    "invalid_manifest",
                    "任务清单中的输出目录与任务保存目录不一致，已拒绝在访达中显示。",
                ));
            }
        }
        for entry in &manifest.files {
            let raw = entry.path.trim();
            if raw.is_empty() {
                continue;
            }
            let relative = Path::new(raw);
            if relative.is_absolute()
                || !relative
                    .components()
                    .all(|component| matches!(component, std::path::Component::Normal(_)))
            {
                return Err(BridgeError::new(
                    "invalid_manifest",
                    "任务清单包含输出目录外的文件路径，已拒绝在访达中显示。",
                ));
            }
            let candidate = job_dir.join(relative);
            let metadata = match std::fs::symlink_metadata(&candidate) {
                Ok(metadata) => metadata,
                Err(_) => continue,
            };
            if metadata.file_type().is_symlink() {
                return Err(BridgeError::new(
                    "invalid_manifest",
                    "任务清单路径包含符号链接，已拒绝在访达中显示。",
                ));
            }
            let canonical = candidate.canonicalize().map_err(|_| {
                BridgeError::new(
                    "invalid_manifest",
                    "任务清单中的文件路径无法解析，已拒绝在访达中显示。",
                )
            })?;
            if !canonical.starts_with(&job_dir) {
                return Err(BridgeError::new(
                    "invalid_manifest",
                    "任务清单包含输出目录外的文件路径，已拒绝在访达中显示。",
                ));
            }
            if canonical.is_file() {
                return Ok(canonical);
            }
        }
    }
    Ok(job_dir)
}

fn is_app_bundle_name(path: &Path) -> bool {
    path.file_name()
        .map(|name| {
            name.to_string_lossy()
                .to_ascii_lowercase()
                .ends_with(".app")
        })
        .unwrap_or(false)
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct JobPage {
    pub offset: usize,
    pub limit: usize,
    pub total: usize,
    pub items: Vec<Task>,
    pub revision: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct HealthSummary {
    pub status: String,
    pub name: String,
    pub version: String,
    pub stage: String,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct VirtualWindow {
    pub start: usize,
    pub end: usize,
    pub total: usize,
    pub total_height_px: f64,
}

impl VirtualWindow {
    pub fn len(&self) -> usize {
        self.end.saturating_sub(self.start)
    }

    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }
}

/// Computes the visible row range with overscan; only these rows should exist in the DOM.
pub fn virtual_window(
    total: usize,
    row_height: f64,
    viewport_height: f64,
    scroll_top: f64,
    overscan: usize,
) -> VirtualWindow {
    if total == 0 || !row_height.is_finite() || row_height <= 0.0 {
        return VirtualWindow {
            start: 0,
            end: 0,
            total,
            total_height_px: 0.0,
        };
    }
    let total_height_px = total as f64 * row_height;
    let viewport = if viewport_height.is_finite() && viewport_height > 0.0 {
        viewport_height
    } else {
        0.0
    };
    let max_scroll = (total_height_px - viewport).max(0.0);
    let scroll = if scroll_top.is_finite() {
        scroll_top.clamp(0.0, max_scroll)
    } else {
        0.0
    };
    let first = ((scroll / row_height).floor() as usize).min(total - 1);
    let visible_end = ((scroll + viewport) / row_height).ceil() as usize;
    let last_exclusive = visible_end.max(first + 1).min(total);
    let start = first.saturating_sub(overscan);
    let end = last_exclusive.saturating_add(overscan).min(total);
    VirtualWindow {
        start,
        end,
        total,
        total_height_px,
    }
}

/// Bounded page cache for a long queue; the host serves pages, the UI keeps only a few.
#[derive(Debug)]
pub struct QueueCache {
    page_size: usize,
    capacity_pages: usize,
    total: usize,
    revision: u64,
    pages: HashMap<usize, Vec<Task>>,
}

impl QueueCache {
    pub fn new(page_size: usize, capacity_pages: usize) -> Self {
        let page_size = page_size.clamp(1, MAX_QUEUE_PAGE);
        let capacity_pages = capacity_pages.max(1);
        Self {
            page_size,
            capacity_pages,
            total: 0,
            revision: 0,
            pages: HashMap::new(),
        }
    }

    pub fn page_size(&self) -> usize {
        self.page_size
    }

    pub fn total(&self) -> usize {
        self.total
    }

    pub fn revision(&self) -> u64 {
        self.revision
    }

    pub fn page_for_index(&self, index: usize) -> usize {
        index / self.page_size
    }

    pub fn page_range(&self, page: usize) -> (usize, usize) {
        let offset = page.saturating_mul(self.page_size);
        let remaining = self.total.saturating_sub(offset);
        (offset, self.page_size.min(remaining))
    }

    pub fn insert_page(&mut self, page: &JobPage, refresh_page: usize) {
        if page.revision != self.revision || page.total != self.total {
            if self.revision != 0 || !self.pages.is_empty() {
                self.pages.clear();
            }
            self.revision = page.revision;
            self.total = page.total;
        }
        if page.offset % self.page_size != 0 || page.items.len() > self.page_size {
            return;
        }
        let page_index = page.offset / self.page_size;
        if page.items.len() != page.limit && page.limit != 0 {
            // Partial tail pages are still valid when the total explains the shorter length.
        }
        self.pages.insert(page_index, page.items.clone());
        if self.pages.len() > self.capacity_pages {
            if let Some(oldest) = self
                .pages
                .keys()
                .copied()
                .filter(|key| *key != page_index && *key != refresh_page)
                .min()
            {
                self.pages.remove(&oldest);
            }
        }
    }

    pub fn row(&self, index: usize) -> Option<&Task> {
        if index >= self.total {
            return None;
        }
        let page_index = index / self.page_size;
        let offset = page_index * self.page_size;
        self.pages
            .get(&page_index)
            .and_then(|items| items.get(index - offset))
    }

    pub fn is_page_loaded(&self, page: usize) -> bool {
        self.pages.contains_key(&page)
    }

    pub fn loaded_pages(&self) -> usize {
        self.pages.len()
    }
}

impl Default for QueueCache {
    fn default() -> Self {
        Self::new(QUEUE_PAGE_SIZE, 16)
    }
}

pub fn task_query_offset(offset: usize, limit: usize) -> Result<(usize, usize), BridgeError> {
    if limit == 0 || limit > MAX_QUEUE_PAGE {
        return Err(BridgeError::new(
            "invalid_page",
            format!("limit must be 1..{MAX_QUEUE_PAGE}"),
        ));
    }
    Ok((offset, limit))
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Instant;

    fn sample_task(index: usize) -> Task {
        Task {
            id: format!("job-{index:05}"),
            kind: "download".to_string(),
            status: TaskStatus::Queued,
            progress: 0.0,
            error: None,
            created_at: "2026-12-28T00:00:00+00:00".to_string(),
            updated_at: "2026-12-28T00:00:00+00:00".to_string(),
            payload: TaskPayload {
                url: format!("http://127.0.0.1:8000/clip-{index}.mp4"),
                output_dir: format!("/tmp/litchi/{index}"),
                format_selector: DEFAULT_FORMAT.to_string(),
                manifest: None,
            },
        }
    }

    #[test]
    fn collection_preserves_query_order_and_never_truncates_a_batch() {
        let link = "https://example.test/a%2Fb?sig=a%2Bb&n=1&n=2";
        assert_eq!(
            collection_inputs(&format!("分享 {link} 复制打开\r\n\n{link}\ninvalid")).unwrap(),
            [link, "invalid"]
        );
        assert!(collection_inputs(" \n ").is_err());
        let mut lines = (0..SOURCE_LIMIT)
            .map(|index| format!("https://example.test/{index}"))
            .collect::<Vec<_>>();
        assert_eq!(collection_inputs(&lines.join("\n")).unwrap(), lines);
        lines.push(link.to_string());
        assert!(collection_inputs(&lines.join("\n")).is_err());
    }

    #[test]
    fn validates_urls_like_core() {
        assert_eq!(
            validate_url(" http://127.0.0.1:8000/clip.mp4 ").unwrap(),
            "http://127.0.0.1:8000/clip.mp4"
        );
        assert_eq!(
            validate_url("https://example.com/v/1").unwrap(),
            "https://example.com/v/1"
        );
        assert_eq!(
            validate_url("http://[::1]:9000/a").unwrap(),
            "http://[::1]:9000/a"
        );
        for bad in [
            "",
            "ftp://example.com/a",
            "http://user:pass@127.0.0.1/a",
            "http://127.0.0.1:0/a",
            "http://127.0.0.1:70000/a",
            "http:///no-host",
            "http://127.0.0.1/a\nb",
        ] {
            assert!(validate_url(bad).is_err(), "expected reject: {bad:?}");
        }
        assert!(validate_url(&format!("http://a.com/{}", "x".repeat(MAX_URL_LENGTH))).is_err());
    }

    #[test]
    fn validates_douyin_open_urls() {
        for good in [
            "https://www.douyin.com/video/7723604881277629297",
            "https://douyin.com/video/7723604881277629297?from=web",
            "https://m.douyin.com/video/7723604881277629297",
            "https://v.douyin.com/AbCd123/",
            "https://www.iesdouyin.com/share/video/7723604881277629297/",
            "https://iesdouyin.com/share/video/7723604881277629297/",
        ] {
            assert_eq!(validate_douyin_open_url(good).unwrap(), good);
        }
        for bad in [
            "http://www.douyin.com/video/7723604881277629297",
            "https://example.com/video/7723604881277629297",
            "https://www.douyin.com.evil.example/video/7723604881277629297",
            "https://www.douyin.com:8443/video/7723604881277629297",
            "https://user@www.douyin.com/video/7723604881277629297",
            "javascript:alert(1)",
            "file:///tmp/video.mp4",
        ] {
            assert!(
                validate_douyin_open_url(bad).is_err(),
                "expected reject: {bad:?}"
            );
        }
    }

    #[test]
    fn format_labels_distinguish_watermark_candidates() {
        let base = FormatOption {
            media_url: None,
            format_id: "public-play-1080p".to_string(),
            ext: Some("mp4".to_string()),
            width: Some(1920),
            height: Some(1080),
            fps: None,
            video_codec: Some("h264".to_string()),
            audio_codec: Some("aac".to_string()),
            has_video: true,
            has_audio: true,
            filesize_bytes: None,
            bitrate_kbps: None,
            protocol: Some("https".to_string()),
            watermark: Some(false),
        };
        assert!(format_option_label(&base).contains("无水印候选"));
        let watermarked = FormatOption {
            format_id: "public-playwm-720p".to_string(),
            width: Some(1280),
            height: Some(720),
            watermark: Some(true),
            ..base.clone()
        };
        assert!(format_option_label(&watermarked).contains("带水印"));
        assert!(!format_option_label(&watermarked).contains("无水印候选"));
    }

    #[test]
    fn validates_explicit_cookie_sources() {
        assert_eq!(validate_cookie_source(None, None).unwrap(), (None, None));
        for browser in SUPPORTED_COOKIE_BROWSERS {
            assert_eq!(
                validate_cookie_source(Some(browser), None).unwrap(),
                (Some(browser.to_string()), None)
            );
        }
        assert_eq!(
            validate_cookie_source(Some(" Chrome "), None).unwrap(),
            (Some("chrome".to_string()), None)
        );
        assert_eq!(
            validate_cookie_source(None, Some("/tmp/cookies.txt")).unwrap(),
            (None, Some("/tmp/cookies.txt".to_string()))
        );
        assert_eq!(
            validate_cookie_source(Some(""), Some("  ")).unwrap(),
            (None, None)
        );
        for bad_browser in ["firefox-private", "default", "chrome; rm -rf /"] {
            let error = validate_cookie_source(Some(bad_browser), None).unwrap_err();
            assert_eq!(error.code, "invalid_cookie_source");
        }
        for bad_file in ["/tmp/a\nb", &format!("/{}", "x".repeat(1025))] {
            let error = validate_cookie_source(None, Some(bad_file)).unwrap_err();
            assert_eq!(error.code, "invalid_cookie_source");
        }
        let both = validate_cookie_source(Some("chrome"), Some("/tmp/cookies.txt")).unwrap_err();
        assert_eq!(both.code, "invalid_cookie_source");
    }

    #[test]
    fn validates_formats_and_job_ids() {
        assert_eq!(validate_format(None).unwrap(), DEFAULT_FORMAT);
        assert_eq!(
            validate_format(Some(" bestvideo*+bestaudio/137+140 ")).unwrap(),
            "bestvideo*+bestaudio/137+140"
        );
        for bad in [
            "",
            "best; rm -rf /",
            "a\nb",
            &"x".repeat(MAX_FORMAT_LENGTH + 1),
        ] {
            assert!(
                validate_format(Some(bad)).is_err(),
                "expected reject: {bad:?}"
            );
        }
        assert!(validate_job_id("abc-123_X").is_ok());
        for bad in ["", "../etc", "a/b", &"x".repeat(65)] {
            assert!(validate_job_id(bad).is_err(), "expected reject: {bad:?}");
        }
    }

    #[test]
    fn reveal_target_prefers_existing_file_and_rejects_unready_tasks() {
        let root = std::env::temp_dir().join(format!(
            "litchi-reveal-test-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        let dir = root.join("job");
        std::fs::create_dir_all(&dir).unwrap();
        let media = dir.join("clip.mp4");
        std::fs::write(&media, b"fixture").unwrap();
        let dir_canon = dir.canonicalize().unwrap();
        let media_canon = media.canonicalize().unwrap();

        let mut task = sample_task(0);
        task.status = TaskStatus::Succeeded;
        task.payload.output_dir = dir.to_string_lossy().to_string();
        task.payload.manifest = Some(Manifest {
            output_dir: dir.to_string_lossy().to_string(),
            files: vec![
                ManifestFile {
                    path: "../escape.mp4".to_string(),
                    ..ManifestFile::default()
                },
                ManifestFile {
                    path: "clip.mp4".to_string(),
                    ..ManifestFile::default()
                },
            ],
            ..Manifest::default()
        });
        assert_eq!(reveal_target(&task).unwrap_err().code, "invalid_manifest");

        task.payload.manifest.as_mut().unwrap().files.remove(0);
        assert_eq!(reveal_target(&task).unwrap(), media_canon);

        let mut failed = task.clone();
        failed.status = TaskStatus::Failed;
        assert_eq!(reveal_target(&failed).unwrap_err().code, "task_not_ready");

        let mut dir_only = task.clone();
        dir_only.payload.manifest = None;
        assert_eq!(reveal_target(&dir_only).unwrap(), dir_canon);

        dir_only.payload.output_dir = root.join("gone").to_string_lossy().to_string();
        assert_eq!(reveal_target(&dir_only).unwrap_err().code, "output_missing");

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn reveal_target_rejects_untrusted_manifest_paths_and_app_bundles() {
        let root = std::env::temp_dir().join(format!(
            "litchi-reveal-guard-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        let dir = root.join("job");
        let outside = root.join("outside");
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::create_dir_all(&outside).unwrap();
        let outside_file = outside.join("secret.mp4");
        std::fs::write(&outside_file, b"outside").unwrap();
        let inside_file = dir.join("clip.mp4");
        std::fs::write(&inside_file, b"inside").unwrap();
        let dir_canon = dir.canonicalize().unwrap();

        let mut task = sample_task(0);
        task.status = TaskStatus::Succeeded;
        task.payload.output_dir = dir.to_string_lossy().to_string();

        // Manifest outputDir must match the task payload output directory.
        task.payload.manifest = Some(Manifest {
            output_dir: outside.to_string_lossy().to_string(),
            files: vec![ManifestFile {
                path: "clip.mp4".to_string(),
                ..ManifestFile::default()
            }],
            ..Manifest::default()
        });
        assert_eq!(reveal_target(&task).unwrap_err().code, "invalid_manifest");

        // Absolute paths and traversal never resolve outside the output dir.
        for bad in [
            outside_file.to_string_lossy().to_string(),
            "../outside/secret.mp4".to_string(),
        ] {
            task.payload.manifest = Some(Manifest {
                output_dir: dir.to_string_lossy().to_string(),
                files: vec![ManifestFile {
                    path: bad,
                    ..ManifestFile::default()
                }],
                ..Manifest::default()
            });
            assert_eq!(reveal_target(&task).unwrap_err().code, "invalid_manifest");
        }

        // Symlinks inside the output dir are rejected.
        let link = dir.join("link.mp4");
        #[cfg(unix)]
        {
            std::os::unix::fs::symlink(&outside_file, &link).unwrap();
            task.payload.manifest = Some(Manifest {
                output_dir: dir.to_string_lossy().to_string(),
                files: vec![ManifestFile {
                    path: "link.mp4".to_string(),
                    ..ManifestFile::default()
                }],
                ..Manifest::default()
            });
            assert_eq!(reveal_target(&task).unwrap_err().code, "invalid_manifest");
        }

        // Missing valid file falls back to the job directory.
        task.payload.manifest = Some(Manifest {
            output_dir: dir.to_string_lossy().to_string(),
            files: vec![ManifestFile {
                path: "gone.mp4".to_string(),
                ..ManifestFile::default()
            }],
            ..Manifest::default()
        });
        assert_eq!(reveal_target(&task).unwrap(), dir_canon);

        // A payload directory named *.app is refused as a reveal fallback.
        let app_dir = root.join("evil.app");
        std::fs::create_dir_all(&app_dir).unwrap();
        let mut app_task = task.clone();
        app_task.payload.output_dir = app_dir.to_string_lossy().to_string();
        app_task.payload.manifest = None;
        assert_eq!(reveal_target(&app_task).unwrap_err().code, "unsafe_target");

        let _ = std::fs::remove_dir_all(&root);
    }

    #[test]
    fn virtual_window_bounds_and_overscan() {
        let empty = virtual_window(0, 64.0, 420.0, 0.0, 4);
        assert_eq!((empty.start, empty.end, empty.len()), (0, 0, 0));
        let top = virtual_window(10_000, 64.0, 420.0, 0.0, 4);
        assert_eq!(top.start, 0);
        assert_eq!(top.end, 11);
        assert_eq!(top.total_height_px, 640_000.0);

        let bottom = virtual_window(10_000, 64.0, 420.0, 900_000.0, 4);
        assert_eq!(bottom.end, 10_000);
        assert_eq!(bottom.start, 9_989);

        let max_dom_rows = (420.0_f64 / 64.0).ceil() as usize + 1 + 2 * 4;
        for step in 0..2000 {
            let scroll = step as f64 * 317.0;
            let window = virtual_window(10_000, 64.0, 420.0, scroll, 4);
            assert!(window.start <= window.end);
            assert!(window.end <= 10_000);
            assert!(
                window.len() <= max_dom_rows,
                "window too large: {:?}",
                window
            );
        }
    }

    #[test]
    fn queue_cache_pages_and_evicts() {
        let mut cache = QueueCache::new(100, 2);
        for page_index in 0..2 {
            let offset = page_index * 100;
            let items = (offset..offset + 100).map(sample_task).collect();
            cache.insert_page(
                &JobPage {
                    offset,
                    limit: 100,
                    total: 10_000,
                    items,
                    revision: 1,
                },
                page_index,
            );
        }
        assert_eq!(cache.total(), 10_000);
        assert_eq!(cache.loaded_pages(), 2);
        assert_eq!(cache.row(150).unwrap().id, "job-00150");
        assert!(cache.row(9_999).is_none());
        cache.insert_page(
            &JobPage {
                offset: 200,
                limit: 100,
                total: 10_000,
                items: (200..300).map(sample_task).collect(),
                revision: 1,
            },
            2,
        );
        assert!(cache.loaded_pages() <= 2);
        // A new revision invalidates cached pages.
        cache.insert_page(
            &JobPage {
                offset: 0,
                limit: 100,
                total: 10_000,
                items: (0..100).map(sample_task).collect(),
                revision: 2,
            },
            0,
        );
        assert_eq!(cache.revision(), 2);
        assert_eq!(cache.loaded_pages(), 1);
        assert!(cache.row(50).is_some());
        assert!(cache.row(250).is_none());
    }

    #[test]
    fn perf_virtual_window_and_pagination_10k() {
        // Reproducible evidence: cargo test -p litchi-desktop-model --release perf_ -- --nocapture
        let mut samples_ns = Vec::with_capacity(20_000);
        for step in 0..20_000u64 {
            let scroll = (step * 97 % 640_001) as f64;
            let start = Instant::now();
            let window = virtual_window(10_000, 64.0, 420.0, scroll, 4);
            samples_ns.push(start.elapsed().as_nanos());
            assert!(window.len() <= 17);
        }
        samples_ns.sort_unstable();
        let p50 = samples_ns[samples_ns.len() / 2];
        let p95 = samples_ns[samples_ns.len() * 95 / 100];
        let p99 = samples_ns[samples_ns.len() * 99 / 100];

        let all: Vec<Task> = (0..10_000).map(sample_task).collect();
        let serialize_start = Instant::now();
        let json = serde_json::to_string(&all).unwrap();
        let serialize_ms = serialize_start.elapsed().as_secs_f64() * 1000.0;
        let deserialize_start = Instant::now();
        let parsed: Vec<Task> = serde_json::from_str(&json).unwrap();
        let deserialize_ms = deserialize_start.elapsed().as_secs_f64() * 1000.0;
        assert_eq!(parsed.len(), 10_000);

        let page_start = Instant::now();
        let mut cache = QueueCache::new(100, 128);
        for page_index in 0..100 {
            let offset = page_index * 100;
            cache.insert_page(
                &JobPage {
                    offset,
                    limit: 100,
                    total: 10_000,
                    items: all[offset..offset + 100].to_vec(),
                    revision: 1,
                },
                page_index,
            );
        }
        let page_fill_ms = page_start.elapsed().as_secs_f64() * 1000.0;
        assert_eq!(cache.row(9_999).unwrap().id, "job-09999");

        let scroll_start = Instant::now();
        let mut row_hits = 0usize;
        for step in 0..10_000u64 {
            let scroll = (step * 61 % 640_001) as f64;
            let window = virtual_window(10_000, 64.0, 420.0, scroll, 4);
            for index in window.start..window.end {
                if cache.row(index).is_some() {
                    row_hits += 1;
                }
            }
        }
        let scroll_ms = scroll_start.elapsed().as_secs_f64() * 1000.0;
        assert!(row_hits > 100_000);
        println!(
            "perf 10k rows: virtual_window p50={p50}ns p95={p95}ns p99={p99}ns; \
             json serialize={serialize_ms:.2}ms deserialize={deserialize_ms:.2}ms bytes={}; \
             pagination fill 100 pages={page_fill_ms:.2}ms; 10k scroll windows row hits={row_hits} time={scroll_ms:.2}ms",
            json.len()
        );
        assert!(p95 < 100_000, "virtual_window p95 too slow: {p95}ns");
    }
}
