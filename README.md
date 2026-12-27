# litchi-download

> 荔枝宇宙开源的「国内外主流平台下载 / 采集」技术参考项目 —— 把 **yt-dlp**（站点提取器）与 **res-downloader**（本地代理嗅探）两条路线合到一处，并提供 Agent 接入（MCP / CLI / HTTP）。

> ⚠️ **仅作技术参考与学习研究。** 请遵守目标平台的服务条款、robots 协议与著作权法律；不得用于侵权传播、绕过付费墙 / DRM / 验证码或其他违法用途。仓库不包含任何平台密钥、Cookie 或账号凭据；下载内容的版权归原作者与平台所有。

## 目标覆盖

- **国外**：沿用 yt-dlp 的千余个站点提取器（YouTube、TikTok、X/Twitter、Instagram、Vimeo、Twitch、Reddit、SoundCloud 等）。
- **国内**：B 站、小红书、微博、西瓜视频、优酷、爱奇艺、腾讯视频、抖音、快手。

## 计划能力

- **双引擎**：API 提取（清晰度 / 字幕 / 元数据）+ 本地代理嗅探（强反爬平台兜底）。
- **Agent 接入**：MCP Server、CLI、本地 HTTP API，统一 JSON 输出。
- **热点站对接**：把解析出的元数据推给「荔枝AI热点」（AIHOT 外部推送接口）。
- **本地优先**：Cookie、代理与下载文件全部留在本机。

## 状态

早期骨架，开发中。调研与设计见 `docs/`。

## 上游与许可

- 上游思路：yt-dlp https://github.com/yt-dlp/yt-dlp （Unlicense）、res-downloader https://github.com/putyy/res-downloader （Apache-2.0）
- 本项目：Apache-2.0，详见 `LICENSE` 与 `NOTICE`
