use litchi_desktop_model::BridgeError;
use serde::{Deserialize, Serialize};
use std::fs::OpenOptions;
use std::io::Write;
use std::path::Path;
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Deserialize, Serialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
pub struct Resource {
    title: String,
    author: String,
    platform: String,
    source: String,
    #[serde(rename = "type")]
    kind: String,
    format: String,
    format_id: String,
    resolution: String,
    mark: String,
    url: String,
    fetched_at: String,
    #[serde(default)]
    tags: Vec<String>,
    #[serde(default)]
    note: String,
}

#[derive(Deserialize)]
#[serde(rename_all = "lowercase")]
pub enum ExportFormat {
    Json,
    Csv,
}

fn csv_field(value: &str) -> String {
    let guard = if value
        .trim_start()
        .starts_with(['=', '+', '-', '@', '＝', '＋', '－', '＠'])
        || value.starts_with(['\t', '\r', '\n'])
    {
        "'"
    } else {
        ""
    };
    format!("\"{guard}{}\"", value.replace('"', "\"\""))
}

fn encode(rows: &[Resource], format: ExportFormat) -> Result<(&'static str, String), BridgeError> {
    if rows.is_empty() || rows.len() > 20000 {
        return Err(BridgeError::new(
            "export_size",
            "请选择 1 至 20000 条资源导出。",
        ));
    }
    let mut csv = String::new();
    let mut size = 0;
    for row in rows {
        if row.tags.len() > 8
            || row.tags.iter().any(|tag| tag.chars().count() > 24)
            || row.note.chars().count() > 1000
        {
            return Err(BridgeError::new(
                "export_size",
                "标签或备注过长，请缩短后导出。",
            ));
        }
        let tags = row.tags.join("，");
        let fields = [
            &row.title,
            &row.author,
            &row.platform,
            &row.source,
            &row.kind,
            &row.format,
            &row.format_id,
            &row.resolution,
            &row.mark,
            &row.url,
            &row.fetched_at,
            &tags,
            &row.note,
        ];
        size += fields.iter().map(|value| value.len()).sum::<usize>();
        if size > 16 * 1024 * 1024 {
            return Err(BridgeError::new(
                "export_size",
                "内容过大，请缩小筛选范围后导出。",
            ));
        }
        if matches!(format, ExportFormat::Csv) {
            if csv.is_empty() {
                csv.push_str("\u{feff}标题,作者,平台,来源,类型,格式,格式编号,分辨率,水印状态,原始链接,采集时间,标签,备注\r\n");
            }
            csv.push_str(&fields.map(|value| csv_field(value)).join(","));
            csv.push_str("\r\n");
        }
    }
    match format {
        ExportFormat::Csv => Ok(("csv", csv)),
        ExportFormat::Json => serde_json::to_string_pretty(rows)
            .map(|json| ("json", json))
            .map_err(|_| BridgeError::new("export_failed", "无法生成 JSON。")),
    }
}

pub fn save(dir: &Path, rows: &[Resource], format: ExportFormat) -> Result<String, BridgeError> {
    let (extension, text) = encode(rows, format)?;
    let stamp = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let name = format!("litchi-resources-{stamp}.{extension}");
    let path = dir.join(&name);
    let mut options = OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        options.mode(0o600);
    }
    let mut file = options
        .open(&path)
        .map_err(|_| BridgeError::new("export_failed", "无法新建文件，请检查下载目录权限。"))?;
    if file
        .write_all(text.as_bytes())
        .and_then(|_| file.sync_all())
        .is_err()
    {
        drop(file);
        let message = if std::fs::remove_file(path).is_ok() {
            "写入失败，请检查可用空间。".to_string()
        } else {
            format!("写入失败，请清理下载目录中的不完整文件 {name}。")
        };
        return Err(BridgeError::new("export_failed", message));
    }
    Ok(name)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn exports_preserve_links_and_neutralize_spreadsheet_formulas() {
        let row = serde_json::json!({
            "title": " =SUM(1,2)", "author": "甲,\"乙\"\n丙", "platform": "test",
            "source": "https://example.test", "type": "视频", "format": "mp4",
            "formatId": "001", "resolution": "1080p", "mark": "无水印候选",
            "url": "https://example.test/a?x=a%2Bb&n=1&n=2", "fetchedAt": "2027-01-01",
            "tags": ["素材", "待剪辑"], "note": "=SUM(1,2)\n第二行"
        });
        let rows = [serde_json::from_value(row.clone()).unwrap()];
        let (_, json) = encode(&rows, ExportFormat::Json).unwrap();
        assert_eq!(
            serde_json::from_str::<serde_json::Value>(&json).unwrap()[0],
            row
        );
        let (_, csv) = encode(&rows, ExportFormat::Csv).unwrap();
        assert!(csv.starts_with('\u{feff}'));
        assert!(csv.contains("\"' =SUM(1,2)\",\"甲,\"\"乙\"\"\n丙\""));
        assert!(csv.contains(&rows[0].url));
        assert!(csv.contains("\"素材，待剪辑\",\"'=SUM(1,2)\n第二行\""));
        assert!(encode(&[], ExportFormat::Csv).is_err());
        assert!(serde_json::from_str::<ExportFormat>("\"../file\"").is_err());
    }
}
