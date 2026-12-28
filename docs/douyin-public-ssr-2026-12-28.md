# 抖音公开分享页匿名 SSR 前置候选实测记录（2026-12-28）

- 目标短链（业主明确提供）：`https://v.douyin.com/huYyB1zSRL8/`
- 目标：在现有显式本机 Cookie 支持之前增加匿名公开分享页 SSR 前置候选：短链 → 公开分享页 `window._ROUTER_DATA` → `video.play_addr.uri` → 公开 `/aweme/v1/play/`；0 Cookie、0 签名、0 第三方依赖；失败/限流/端点变更回退本机浏览器 Cookie 提示。
- 合规边界：仅公开分享视频；不登录、不读取浏览器 Cookie/Keychain、不绕过 DRM/付费墙/验证码/风控、不调用私有/付费接口；抓取只用匿名 HTTPS GET（无 Cookie/Authorization 头）。

## 1. 上游候选核对

- `moehans-official/DouyinSolver`（handoff 优先项）：2026-12-28 实测 GitHub 认证 API `repos/moehans-official/DouyinSolver`、用户 `moehans-official` 与网页均返回 **404**；仓库/用户不可见，无法核对 MIT 许可、维护状态、依赖或实际是否无需 Cookie，**不引入**。
- 其他 GitHub 候选（详见 `/Users/apple/projects/litchi_projects/docs/抖音无水印获取调研/2026-12-28-GitHub候选对比与匿名公开探测.md`）：`Evil0ctal/...` 需游客身份池/签名，部署重；`JoeanAmier/TikTokDownloader` 为 GPL-3.0 且需 Cookie/签名；`f2`、`jiji262/douyin-downloader` 需 Cookie + a_bogus/X-Bogus/websign 等签名，MIT 的 jiji262 还会在水印与净版之间兜底；均不符合“0 Cookie/0 签名/最小依赖”。
- 结论：**不引入第三方代码/依赖**；在本仓库用标准库实现等价的最小公开分享页 SSR 适配器（项目 Apache-2.0，无第三方源码拷贝）。

## 2. 实现要点

- `core/src/litchi_download/douyin_public.py`（仅 Python 标准库：`urllib`、`json`、`re`）：
  - 仅接受规范化后的公开 `/video/<id>`（`v.douyin.com` 短链与 `iesdouyin.com/share/video/<id>` 继续走既有安全规范化）；只请求固定公开分享页 `https://www.iesdouyin.com/share/video/<id>/`（iPhone Safari UA、无 Cookie 头）。
  - 解析 `_ROUTER_DATA.loaderData["video_(id)/page"].videoInfoRes.item_list`；读取 `video.play_addr.uri`、标题/作者/时长/封面/`create_time`；无 `video/play_addr` 的图文/图集/直播等直接报不支持并回退。
  - 显式区分候选：
    - 默认无水印候选：由 `uri` 构造 `https://aweme.snssdk.com/aweme/v1/play/?line=0&ratio=1080p|720p&video_id=<uri>`，`watermark=false`；默认下载依次尝试 1080p → 720p。
    - SSR 直出 `playwm` / `watermark=1` / `logo_name`：标记 `watermark=true`，formatId `public-playwm-<ratio>`，**绝不作为无水印候选**；只有用户显式选择 `public-playwm-*` 才下载并在 metadata/manifest 标记 `watermark=true`。
    - 无水印候选若被重定向到含 `playwm`/`watermark=1`/`logo_name` 的最终 URL，适配器拒绝并视为失败（回退，不会标成无水印）。
  - 下载边界：仅 HTTPS、主机白名单（`aweme.snssdk.com` / `*.snssdk.com` / `*.douyinvod.com` / `*.douyin.com` / `*.amemv.com` / `*.bytecdn.cn` / `*.ibytedtos.com`），最多 4 跳、20s 超时、HTML ≤2 MiB、媒体 ≤1 GiB、校验 `Content-Type: video/*`；写 `.part` 临时文件，失败/取消清理；流式进度回调接入现有取消机制；输出 manifest 记录 `source.watermark` 与 engine `litchi-douyin-public`。
  - 可禁用：环境变量 `LITCHI_DOUYIN_PUBLIC_SSR=0|false|off|no|disabled` 关闭；`capabilities.douyin_public_ssr` 暴露开关、引擎与边界。
- 集成：`resolver.py` / `downloader.py` 在进入 yt-dlp 前先尝试公开 SSR；失败不伪装成功，继续既有 yt-dlp 路径；若 yt-dlp 报 Fresh cookies 则仍映射为 `cookies_required` 中文提示并指引用本机浏览器/主动 cookie 文件（不自动读默认浏览器）。MCP 仍不暴露 Cookie 参数；网络仍显式允许。
- 契约：`contracts/metadata.schema.json` 的 format 增加 `watermark: bool|null`（`true` 带水印候选、`false` 无水印端点候选、`null` 未报告），engine name 增加 `litchi-douyin-public`；`contracts/manifest.schema.json` 的 source 增加 `watermark`，engine name 增加 `litchi-douyin-public`。桌面格式标签对 `watermark=true/false` 分别显示「带水印」/「无水印候选」。

## 3. 业主短链实测（匿名、公开分享，2026-12-28 20:54 CST）

### 3.1 匿名解析

命令：`PYTHONPATH=core/src core/.venv/bin/python -m litchi_download resolve 'https://v.douyin.com/huYyB1zSRL8/'`（未使用任何 Cookie 参数/环境）

结果：退出码 0；`platform=douyin`、`extractor=DouyinPublicSSR`、`engine.name=litchi-douyin-public`；`id=7723604881277629297`；作者 `林远Ai`；`durationSeconds=369.662`；`uploadDate=20261226`；首条文案为公开分享页返回内容；formats：

| formatId | 尺寸 | watermark | 说明 |
|---|---|---|---|
| `public-play-1080p` | 1920×1080 | `false` | 公开 `/play/?line=0&ratio=1080p` 候选 |
| `public-play-720p` | 1280×720 | `false` | 公开 `/play/?line=0&ratio=720p` 候选 |
| `public-playwm-720p` | 1280×720 | `true` | SSR 直出 `playwm` 地址，仅显式选择时使用 |

SSR 当次探测：短链 302 → `https://www.iesdouyin.com/share/video/7723604881277629297/?...`（200，约 73 KB HTML）；`play_addr.url_list` 仅含 `https://aweme.snssdk.com/aweme/v1/playwm/?...ratio=720p...`（带水印）；`play_addr.uri=v2800fgi0000dcns2ovog65lrqje5e8g`；无 `download_addr`/`bit_rate`。

### 3.2 匿名临时下载与抽帧/元数据核验

命令：`... -m litchi_download download 'https://v.douyin.com/huYyB1zSRL8/' --output <临时目录>`（默认最佳格式，无 Cookie），临时媒体位于 `/tmp` 下并在核验后删除、未入库。

- 结果：退出码 0，耗时约 3s；engine `litchi-douyin-public v1.0`，`source.extractor=DouyinPublicSSR`，`source.watermark=false`；文件大小 **37,973,645 bytes**，SHA-256 `ccaf21dca0bc4db83230a83c62c60ecbcf76c64ad882b528092d0a6ea8d7dc36`。
- ffprobe：视频 `h264 1920×1080 25fps`（视频码率约 769 kbps），音频 `aac`（约 47.8 kbps），容器时长 `369.660998s`。
- 抽帧核验：抽取 3s、180s 帧并裁左上角 640×260 区域做 macOS Vision OCR；3s 仅识别到视频画面内文字（Internet Explorer/计算机/表哥发的片等），180s 无文字；**均未识别到“抖音 / 抖音号 / 林远Ai”水印**；与 2026-12-28 20:34–20:43 调研报告对同一样本抽帧目视结论一致（同一 1080p 净版文件大小 37,973,645 bytes）。
- 水印检测口径：应用内自动标记基于候选/最终 URL 元数据（`playwm`、`watermark=1`、`logo_name`）与 `Content-Type: video/*` 校验；真实探测额外用 ffprobe + 抽帧 OCR 复核。该检测不是通用像素级水印识别器；带水印候选显式标 `watermark=true` 且不会被默认下载/标成无水印。

### 3.3 显式禁用与回退

`LITCHI_DOUYIN_PUBLIC_SSR=0` 时解析同一短链：退出码 1，结构化错误 `cookies_required` 中文提示；证明适配器可禁用且失败/关闭回退到既有显式本机 Cookie 路径，不自动读取默认浏览器。

## 4. 离线回归（无第三方网络）

- 新增 `core/tests/test_douyin_public.py`（19 例）：`playwm`/`watermark=1` 显式水印分类；SSR 解析出 1080p/720p 无水印候选 + `playwm` 带水印候选且不误标；缺失/改版/无视频错误码；请求头无 Cookie/Authorization；URL 白名单/协议/端口校验；metadata 契约；resolver 先公开 SSR 不调用 yt-dlp；失败与 Fresh cookies 回退 `cookies_required`；环境变量禁用；CLI resolve；默认下载 1080p→720p 回退；显式 playwm 标 `watermark=true`；无水印重定向到 playwm 被拒绝；非 `video/*` / 超过大小上限清理 `.part`；进度回调取消清理 `.part`；未知格式选择器跳过公开适配器；manifest 字段与 engine。
- 全量 Python：**97 tests OK（skipped=8，capture 二进制未构建）**；`ruff==0.17.8 check` / `format --check` 通过（30 files）。
- 临时媒体已删除（`/tmp/litchi-public-probe-20261228` 不存在）；仓库不包含任何第三方媒体或 Cookie。

## 5. 明确限制与未验证

- 仅支持公开分享**视频**；图文/图集/实况/Story/直播回放/付费/私密/朋友可见/地区限制未验证，遇到无 `video.play_addr` 或结构变化直接回退。
- 仅对业主提供的 1 条公开视频做了真实匿名成功探测；其他作品、多次请求的限流/封禁、`/aweme/v1/play/` 未文档化端点未来变更、CDN 主机白名单外新域名均可能导致回退。
- 不承诺普适无水印或永久可用；自动水印判定为端点/URL 元数据级，未来若平台在 `/play/` 固定水印则应用标记可能不足（真实抽帧 OCR 仅用于本次核验），需继续用抽帧/目视复核。
- 未引入 moehans-official/DouyinSolver（404 不可核对），未引入任何签名逆向、游客身份池、第三方 demo、付费 API 或匿名 Cookie 池。
