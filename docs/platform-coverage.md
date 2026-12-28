# 平台覆盖与合规元数据探测（P1–P3）

- 日期：2026-12-27（P1 初版；P2 补充抖音分享文本/短链规范化、图文边界与快手后续方案）；2026-12-28 P3 补充本机回环自有 HTTP 测试源验证（§7，不代表平台覆盖）
- 探测时间（UTC）：`2026-12-27T11:22:13+00:00`
- 上游核对基线：yt-dlp `2026.12.12`（本机只读快照 `supportedsites.md` 与 `yt_dlp/extractor/*.py`）
- 机器可读证据：`core/src/litchi_download/data/platform_probes.json`
- CLI 输出：`cd core && PYTHONPATH=src .venv/bin/python -m litchi_download platforms --json`

## 1. 探测方法与合规边界

每个平台只做一次「合规公开页元数据探测」：

1. 先抓取该站点 `robots.txt`，用探测 UA `litchi-download-probe/0.1` 调用标准 `urllib.robotparser` 判定是否允许访问目标 URL。
2. robots 不允许、不可达或返回 401/403 时：**不请求目标页面**，直接记为 `skipped_robots` / `skipped_robots_unreachable` 并写明原因。
3. robots 允许时：按 `Crawl-delay` 等待（上限 5 秒），然后只发 **1 次**匿名 HTTPS GET。
   - 不带 Cookie、不带登录态、不带 Authorization、不执行 JavaScript、不安装 CA、不修改系统代理。
   - 每站最多读取 512 KiB（`truncated` 字段标记是否触顶），超时 15 秒，TLS 证书正常校验。
   - 只解析静态 HTML 的 `<title>` 与少量 `meta`（`og:*` / `description` / `twitter:title` / JSON-LD 计数），**不下载任何媒体**。
4. 结果按实际表现分类：`metadata_found`、`metadata_missing`、`blocked`、`http_error`、`error`、`skipped_robots`、`skipped_robots_unreachable`、`untested`。

`metadata_found` 只表示页面静态 HTML 里能读到标题等页面级元数据，**不等于** yt-dlp extractor 可用，也不等于能拿到视频流。P1 **没有**对任何第三方平台运行 yt-dlp extractor、没有下载第三方媒体、没有使用账号或 Cookie。

## 2. 上游能力核对（yt-dlp 2026.12.12，只读源码结论）

| 平台 | 区域 | yt-dlp 支持 | extractor（主要） | 已知限制 |
|---|---|---|---|---|
| B 站 `bilibili` | cn | supported | BiliBiliIE / BiliBiliBangumiIE / BilibiliCheeseIE / BilibiliSpaceVideoIE / BilibiliCollectionListIE / BilibiliSeriesListIE / BilibiliFavoritesListIE / BiliBiliSearchIE | `b23.tv` 短链需先解析 |
| 小红书 `xiaohongshu` | cn | supported | XiaoHongShuIE | 仅匹配 `/explore/<id>` 与 `/discovery/item/<id>`（可带 `xsec_token`）；`xhslink.com` 短链需先解析 |
| 微博 `weibo` | cn | supported | WeiboIE / WeiboVideoIE / WeiboUserIE | 登录态 / 风控内容不在 P1 范围 |
| 西瓜视频 `xigua` | cn | supported | IxiguaIE | 登录 / 会员内容不在 P1 范围 |
| 优酷 `youku` | cn | supported | YoukuIE / YoukuShowIE | 会员 / 付费内容不在 P1 范围 |
| 爱奇艺 `iqiyi` | cn | supported | IqiyiIE / IqIE / IqAlbumIE | 含 iq.com 国际版；部分内容需 VIP 登录 |
| 腾讯视频 `tencent` | cn | supported | VQQVideoIE / VQQSeriesIE / WeTvEpisodeIE / WeTvSeriesIE | VIP 内容不在 P1 范围 |
| 抖音 `douyin` | cn | **partial** | DouyinIE | 仅匹配 `douyin.com/video/<id>`；不支持 `v.douyin.com` 短链、图文 note、用户主页批量 |
| 快手 `kuaishou` | cn | **not_supported** | 无 | yt-dlp 2026.12.12 无快手 extractor；待后续阶段另行设计，P1 不实现 |
| YouTube `youtube` | global | supported | YoutubeIE | 平台有风控 / 令牌机制，P1 未实测 extractor |
| TikTok `tiktok` | global | supported | TikTokIE / TikTokUserIE / TikTokSoundIE / TikTokTagIE / TikTokLiveIE | 风控 / 地区限制不在 P1 绕过 |
| X `x` | global | supported | TwitterIE / TwitterShortenerIE / TwitterCardIE | 未登录访问常受限，P1 不绕过 |
| Instagram `instagram` | global | supported | InstagramIE / InstagramUserIE / InstagramTagIE / InstagramStoryIE | 未登录访问常受限，P1 不绕过 |
| Vimeo `vimeo` | global | supported | VimeoIE / VimeoOndemandIE / VimeoChannelIE / VimeoUserIE 等 | 无 |
| Twitch `twitch` | global | supported | TwitchStreamIE / TwitchVodIE / TwitchClipsIE / TwitchVideosIE | 无 |

## 3. 本次合规元数据探测结果

| 平台 | 探测的公开 URL（类型） | robots 判定 | HTTP / 读取 | 结果 | 说明（证据字段见 JSON） |
|---|---|---|---|---|---|
| bilibili | `https://www.bilibili.com/video/BV1GJ411x7h7`（内容页） | 允许（200） | 200 / 51037 B，未截断 | `metadata_missing` | 匿名 HTML 中未解析到静态 `<title>` / OpenGraph；未绕过，未做 JS/风控处理 |
| xiaohongshu | `https://www.xiaohongshu.com/explore`（公开探索页） | **拒绝**（200） | 未请求页面 | `skipped_robots` | robots.txt 对 `User-agent: *` 为 `Disallow: /` |
| weibo | `https://weibo.com/`（首页） | **拒绝**（200，crawl-delay 1） | 未请求页面 | `skipped_robots` | robots.txt 对 `User-agent: *` 拒绝 |
| xigua | `https://www.ixigua.com/`（首页） | 允许（200） | 200 / 7765 B，未截断 | `metadata_missing` | 未解析到静态 `<title>` / OpenGraph（未校验稳定公开内容 URL，记录首页探测） |
| youku | `https://www.youku.com/`（首页） | 允许（200） | 200 / 524288 B（触顶截断），重定向到 `/ku/webhome` | `metadata_found` | 标题「优酷-热门独播剧集综艺电影在线观看-为好内容全力以赴」+ description/og |
| iqiyi | `https://www.iqiyi.com/`（首页） | 允许（200） | 200 / 9122 B，未截断 | `metadata_found` | 标题「爱奇艺 iQIYI-热门独播剧集在线观看」+ description + 1 段 JSON-LD |
| tencent | `https://v.qq.com/`（首页） | 允许（200） | 200 / 141898 B，未截断 | `metadata_found` | 标题「腾讯视频-中国领先的在线视频媒体平台，海量高清视频在线观看」+ og/twitter/description/JSON-LD |
| douyin | `https://www.douyin.com/`（首页） | 允许（200） | 200 / 72914 B，未截断 | `metadata_missing` | 未解析到静态 `<title>` / OpenGraph（未校验稳定公开内容 URL，记录首页探测） |
| kuaishou | `https://www.kuaishou.com/`（首页） | **拒绝**（200） | 未请求页面 | `skipped_robots` | robots.txt 对 `User-agent: *` 拒绝 |
| youtube | `https://www.youtube.com/watch?v=dQw4w9WgXcQ`（内容页） | 允许（200） | 200 / 524288 B（触顶截断） | `metadata_missing` | 读取上限内未出现 `<title>` / OpenGraph（页面头部为脚本，或标题在 512 KiB 之后）；不能据此断言页面无元数据 |
| tiktok | `https://www.tiktok.com/@tiktok`（官方账号页） | 允许（200） | 200 / 402463 B，未截断 | `metadata_found` | 仅静态 `<title>`「TikTok - Make Your Day」，无 OpenGraph/meta |
| x | `https://x.com/X`（官方账号页） | **拒绝**（200） | 未请求页面 | `skipped_robots` | robots.txt 对 `User-agent: *` 拒绝 |
| instagram | `https://www.instagram.com/instagram/`（官方账号页） | **拒绝**（200） | 未请求页面 | `skipped_robots` | robots.txt 声明未经许可禁止自动化数据采集，规则拒绝探测 UA |
| vimeo | `https://vimeo.com/76979871`（内容页） | 允许（200，crawl-delay 2） | 200 / 13437 B，未截断 | `metadata_found` | 已等待 2 秒；标题「The New Vimeo Player (You Know, For Videos)」+ og/twitter/description/og:image |
| twitch | `https://www.twitch.tv/twitch`（官方频道页） | 允许（200） | 200 / 237884 B，未截断 | `metadata_found` | 标题「Twitch - Twitch」+ og/twitter/description/JSON-LD |

### 汇总（15 个平台）

- `metadata_found`：6（youku、iqiyi、tencent、tiktok、vimeo、twitch）
- `metadata_missing`：4（bilibili、xigua、douyin、youtube）
- `skipped_robots`：5（xiaohongshu、weibo、kuaishou、x、instagram）
- `blocked` / `http_error` / `error` / `untested`：0 / 0 / 0 / 0

## 4. 未测项与限制（如实标注）

1. **yt-dlp extractor 真实平台可用性**：15 个平台均未调用 yt-dlp extractor 实测；表中 `supported` / `partial` / `not_supported` 是只读源码核对结论，平台随时可能改版。抖音短链 / 图文 note、快手、登录与 VIP 内容均未测。
2. **内容页覆盖不全**：西瓜、优酷、爱奇艺、腾讯视频、抖音只探测了公开首页（未找到/未校验稳定且允许自动化的公开内容 URL）；小红书 / 微博 / 快手 / X / Instagram 受 robots 限制连页面都未请求。
3. **YouTube 截断**：读取上限 512 KiB 内未出现静态标题，记为 `metadata_missing` 而非「无元数据」。
4. **robots 是时点快照**：判定时间 2026-12-27 UTC，站点更新 robots.txt 后结果可能失效；每次探测前重新检查，不复用历史放行结论。
5. **元数据级别**：`metadata_found` 仅代表页面级标题/描述存在，不代表媒体流、清晰度、字幕或下载可用。
6. **无登录态、无 Cookie、无 JS、无代理、无 CA**：未绕过任何验证码、付费墙、DRM 或风控；未下载第三方媒体。

## 5. 复现方式

```sh
cd core
PYTHONPATH=src .venv/bin/python -m litchi_download platforms --json
# 重新探测（会按同一方法各发一次 robots.txt + 至多一次匿名 GET）：
PYTHONPATH=src .venv/bin/python -m litchi_download.probe --output src/litchi_download/data/platform_probes.json
```

## 6. P2 补充：抖音分享文本/短链规范化、视频直链验证、图文边界与快手方案（2026-12-27）

### 6.1 能力与安全约束

- 新增 `litchi_download.douyin.normalize_douyin_url()` 与 CLI `normalize <分享文本或URL>`：
  - 从分享文本中提取首个允许域名下的抖音 URL（支持 `www.douyin.com/video/<id>`、`www.iesdouyin.com/share/video/<id>`、`v.douyin.com/<code>` 等）。
  - 短链仅用真实、无 Cookie 的匿名 GET 逐跳读取 `Location`，**不读取响应体、不执行 JS、不使用账号/Cookie/代理/CA**。
  - 跳转安全限制：仅允许 `https` 协议；仅允许 `v.douyin.com`、`www.douyin.com`、`douyin.com`、`m.douyin.com`、`www.iesdouyin.com`、`iesdouyin.com`；禁止 URL 凭据与非默认端口；最多 4 跳；循环跳转直接拒绝；不合法目标在请求前即拒绝。
  - 规范化结果：视频返回 `canonicalUrl = https://www.douyin.com/video/<id>`；图文 note 返回 `status = unsupported_note`（边界说明，不进入下载管线）。
  - `resolve` / `download` 管线先规范化抖音输入；note URL 在发起任何网络请求前直接拒绝。
- 新增 yt-dlp 插件提取器（非复制上游源码）：`core/plugins/litchi_douyin/yt_dlp_plugins/extractor/litchi_douyin.py`（`LitchiDouyinShareIE`，`IE_NAME=douyin:share`），匹配 `v.douyin.com/<code>` 与 `(www.)(ies)douyin.com/share/video/<id>`，规范化后通过 `url_result(..., ie="Douyin")` 委派给上游 `DouyinIE`；不匹配普通 `/video/<id>`，不覆盖上游 extractor。

### 6.2 P2 覆盖矩阵（URL / 日期 / 证据 / 失败原因 / 未测项）

| 平台/场景 | URL | 日期（UTC） | 证据 | 结果 / 失败原因 | 未测项 |
|---|---|---|---|---|---|
| 抖音 · 分享文本（含规范视频 URL） | 样例文本中 `https://www.douyin.com/video/6961737553342991651?from=share` | 2026-12-27 | `core/tests/test_douyin.py::test_share_text_with_canonical_video_url`、CLI `normalize` 测试 | **通过（离线 fixture）**：提取 URL、`status=normalized`、`canonicalUrl=https://www.douyin.com/video/6961737553342991651` | 无真实分享文本来源样本；未实测不同文案模板 |
| 抖音 · 分享视频页 URL | `https://www.iesdouyin.com/share/video/6961737553342991651/?region=CN` | 2026-12-27 | `test_share_video_url_normalizes_without_network`、插件测试 | **通过（离线 fixture）**：无需网络即规范化到 `https://www.douyin.com/video/6961737553342991651` | 未在线验证真实分享页 |
| 抖音 · 短链跳转 | `https://v.douyin.com/AbCd123/`（fixture 跳转到 `iesdouyin` 分享页） | 2026-12-27 | `test_short_link_redirect_fixture`、`test_short_link_modal_id_redirect`、`test_prepare_url_for_pipeline` | **通过（离线 fixture）**：仅请求短链 1 次、记录 1 跳、得到规范视频 URL | 无稳定公开短链样本，**未做真实短链在线跳转探测**；真实站点改版/风控未验证 |
| 抖音 · 跳转安全限制 | 恶意目标：`evil.example`、`http://`、`javascript:`、`file:`、URL 凭据、`:8443`、`v.douyin.com.evil.example`、`//evil.example`；循环与 5 跳链 | 2026-12-27 | `test_disallowed_redirect_host_not_fetched`、`test_disallowed_redirects_scheme_credentials_port_suffix`、`test_redirect_loop_rejected`、`test_redirect_chain_limit` | **通过**：非法目标在请求前拒绝；合法 4 跳通过，第 5 跳报 `too_many_redirects`；循环报 `redirect_loop` | 未针对真实 DNS/重定向服务验证 |
| 抖音 · 视频直链（规范视频页 URL） | `https://www.douyin.com/video/6961737553342991651`（来自 yt-dlp `DouyinIE._TESTS` 只读样例） | 2026-12-27 | `test_canonical_video_url_accepted_by_upstream_douyin_extractor`；公开探测见下一行 | **通过（URL 规范化/识别层）**：`DouyinIE.suitable(canonicalUrl) == True`，插件不误匹配规范 URL | **媒体 CDN 直链未提取、未验证**：需平台未公开接口/风控 Cookie 或受保护媒体，按合规边界不做 |
| 抖音 · 公开视频页合规探测 | `https://www.douyin.com/video/6961737553342991651` | 2026-12-27T11:42:26+00:00 | robots `https://www.douyin.com/robots.txt` HTTP 200 且对探测 UA `litchi-download-probe/0.2` 允许；单次匿名 GET | HTTP 200，`bytesRead=72914`，未截断，`outcome=metadata_missing`（静态 HTML 无 `<title>`/OpenGraph；无 blockedSignals）；**未执行 JS、未绕过反爬、未下载媒体** | 页面正文/评论/流地址未解析；未调用 yt-dlp `DouyinIE`（其内部 web detail 接口需要新鲜 Cookie，不在 P2 调用） |
| 抖音 · 短链 robots 门禁 | `https://v.douyin.com/AbCd123/`（仅检查 robots） | 2026-12-27 | `check_robots` 输出：`https://v.douyin.com/robots.txt` HTTP 200，允许探测 UA | 门禁允许（未请求短链页面；无真实短链样本） | 未探测真实短链 |
| 抖音 · 公开图文 / 多图 note | `https://www.douyin.com/note/6961737553342991651`（样例 ID） | 2026-12-27 | `test_note_url_reports_boundary_without_network`、`test_cli_resolve_note_rejected_before_network` | **边界 / 未完成**：`status=unsupported_note`；未找到平台明确允许匿名自动化的公开接口；未调用任何未授权接口；`resolve`/`download` 在网络请求前拒绝；仅接受用户自行提供的材料（本阶段未实现材料导入） | 图文/多图解析与下载全部未测、未实现；真实 note 页面未探测 |
| 快手 · 公开提取 | 无（yt-dlp 2026.12.12 无 extractor；首页 robots 拒绝） | 2026-12-27 | P1 §3 探测记录；本阶段未改探测结果 | **未实现 / 方案仅记录**：见 §6.3；本阶段不实现代理、不截获第三方 TLS、不安装 CA | 快手全部能力未测、未实现 |

### 6.3 快手后续方案（仅记录，本阶段不实现）

- 前提：仅在**自有环境或明确授权环境**、由用户**主动开启**时运行，默认关闭；不安装 CA、不修改系统代理、不拦截或解密第三方 TLS、不绕过平台访问控制/反爬/DRM/付费墙。
- 优先级 1：用户主动提供的自有/已授权素材或平台明确开放的授权接口（凭据由用户本机配置，不入库、不打印日志）。
- 优先级 2（未来 Go 采集服务）：仅采集用户自有设备/授权测试环境内的本地回环导出或授权数据，显式开关 + 一次性会话令牌 + 仅回环监听 + 最小审计记录；不实现 MITM/系统代理/CA 证书。
- 本阶段（P2）不落地任何采集实现；待业主单独评审授权模型后再进入。

### 6.4 P2 未测项汇总

1. 真实抖音短链在线跳转未测（无稳定公开样本；仅离线 fixture 与 robots 门禁检查）；短链若遇 200 验证页/非跳转页面按 `unresolved` 处理，不绕过。
2. 抖音规范视频页仅验证到 URL 识别/规范化层；未运行 yt-dlp `DouyinIE` 提取，未提取媒体 CDN 直链，未下载任何媒体。
3. 抖音图文/多图 note 无合规公开来源，未实现、未探测页面、未调用未授权接口。
4. 快手未实现任何提取/采集；只有后续方案记录。

## 7. P3 补充：本机回环采集（自有 HTTP 测试源）验证（2026-12-28）

> 本节只记录**本机回环、显式配置的自有 HTTP 测试源**与自制合成媒体的验证，**不是第三方平台覆盖**。抖音图文 note、真实抖音短链在线跳转、快手及所有第三方平台的嗅探/采集仍保持未验证或未完成（见 §6.2、§6.4）。

### 7.1 能力与安全边界

- 实现 `capture/cmd/litchi-capture` 独立 headless Go 服务（默认禁用；必须 `--enable` + 显式回环 `--upstream` + 会话令牌才启动）；控制端口与数据端口都只绑定 `127.0.0.1`。
- 数据面是**固定配置上游的受限反向代理**：要求 `Authorization: Bearer <会话令牌>`（常量时间比较）并校验 `Host`（回环数据端口或已配置上游 authority）/`Origin`（缺省或回环数据源）；只接受 `GET`，仅允许固定回环上游；拒绝外部目标、CONNECT、路径穿越、超长请求；不跟随重定向；不向客户端开放通用转发。
- **不实现** HTTPS 解密、CA 生成/安装、系统代理修改、TLS 截获、拦截第三方流量、嗅探或绕过保护；**不需要 CA 证书，也不需要 USB 设备或手机**。
- 按响应 `Content-Type` 分类（`video/*`→video、`audio/*`→audio、`image/*`→image、HLS m3u8→playlist、其余→other）；仅抓取 2xx 且非 other 的响应，资源记录只含 `id/path(无查询)/kind/contentType/sizeBytes/sha256/capturedAt`。
- 限制：单资源默认 8 MiB（上限 64 MiB）、总字节默认 32 MiB（上限 256 MiB）、资源数默认 64（上限 1024）、并发默认 4（上限 16）、上游超时默认 10s（上限 60s）；超限返回 413/429/503。
- 不记录 Cookie/Authorization/查询参数；服务不逐请求写日志；CLI 状态文件权限 `0600`，令牌不进入命令行参数与 stdout。

### 7.2 P3 验证矩阵（本机回环测试源）

| 场景 | 输入 / URL | 日期（UTC） | 证据 | 结果 | 未测项 |
|---|---|---|---|---|---|
| 本机视频源经 curl 走受限代理 | 上游 `http://127.0.0.1:<up>/clip.mp4?token=curlsecret&x=1`（自制 ffmpeg `testsrc` 合成 mp4，5387 B） | 2026-12-27 | `test_sniff.py::test_start_list_download_stop_end_to_end`；DEV LOG P3 §4 curl 输出 | **通过**：`HTTP 200`、`X-Litchi-Capture: captured`、`Content-Type: video/mp4`、响应字节 SHA-256 与源文件一致（`7eff19de…eb5b`） | 未测试大文件流式传输、真实平台媒体、HTTPS 上游 |
| 本机非媒体响应 | 上游 `http://127.0.0.1:<up>/page.html`（`text/html`） | 2026-12-27 | 同上；Go `TestServiceCaptureListDownloadStop` | **通过**：透传 200、`X-Litchi-Capture: ignored`，不进入资源列表（`stats.ignored=1`） | 仅测试 `text/html` 与 Go 单测中的 404；未枚举全部 MIME |
| 外部目标经代理 | `curl -x <data> http://example.com/escape.mp4` | 2026-12-27 | 同上；Go 单测 | **通过（拒绝）**：HTTP 403 `target_not_allowed`，不发起外部请求 | 无（设计即拒绝外部目标） |
| CONNECT / 路径穿越 / 非 GET | `CONNECT example.com:443`；`GET /../secret`；`POST /clip.mp4` | 2026-12-27 | Go 单测、`test_sniff.py::test_negative_control_and_data_requests` | **通过（拒绝）**：405 / 403 / 405 | 未测试完整 HTTP/2、WebSocket 等协议（服务只处理 HTTP/1.1 GET） |
| 控制面与数据面鉴权 / Host / Origin | 无令牌 / 错误令牌访问 `/api/resources` 与数据端口；数据面 `Host: evil.example`；`Origin: http://evil.example` | 2026-12-28（安全加固） | Go 单测、`test_sniff.py::test_negative_control_and_data_requests` | **通过（拒绝）**：无/错令牌 401；非法 Host 403 `host_not_allowed`；跨源 403 `origin_not_allowed`；合法令牌仍受固定上游与 GET 限制 | 仅 HTTP/1.1 回环；未做浏览器实际跨源页面验证 |
| 不安全上游配置拒绝 | `https://`、`example.com`、`10.0.0.5`、URL 凭据、带路径/查询、缺端口 | 2026-12-27 | `test_sniff.py::test_start_rejects_unconfigured_or_unsafe_upstreams`；Go `TestParseUpstreamAndValidateConfig` | **通过（拒绝）**：`sniff_failed`，不创建会话状态 | 无 |
| 限额与并发 | 超单资源上限、超总字节、超并发 | 2026-12-27 | Go `TestResourceLimits`、`TestConcurrencyLimit` | **通过**：413、429、503 且不落盘/不进入列表 | 未做长时压力/内存剖析；仅单测级别验证 |
| 资源列表不泄露查询参数 | 捕获含 `token=curlsecret`、`again=anothersecret` 的请求 | 2026-12-27 | 端到端测试与 curl 证据 | **通过**：`sniff list` 输出无查询参数/密钥；`resource.path=/clip.mp4` | 未做日志采集审计（服务本身不逐请求写日志） |
| 资源下载 + manifest | `sniff download <id> --output <dir>` | 2026-12-27 | `test_sniff.py`；curl E2E；`contracts/manifest.schema.json` | **通过**：写出 `clip.mp4` 与 `manifest.json`；`engine.name=litchi-capture`、`version=0.3.0`、`source.platform=local-capture`；文件大小/SHA-256 与源一致 | manifest 的 `ffmpeg` 字段固定 `available=false`（采集下载不做合并） |
| 停止与资源释放 | `sniff stop` | 2026-12-27 | `test_sniff.py`；curl E2E | **通过**：`portsReleased.control/data=true`、`storeRemoved=true`、`stateRemoved=true`；停机后端口不可连接、抓取目录与状态文件不存在 | 未测试 kill -9 异常退出后的残留清理（状态文件可能残留，需重新 start/stop 处理） |
| 下载/停止前置条件 | 无活动会话执行 `list/stop/download`；非法资源 ID | 2026-12-27 | `test_sniff.py::test_download_and_stop_require_active_session` | **通过（拒绝）**：退出码 1、`sniff_failed` 错误信封 | 无 |

### 7.3 P3 未验证项 / 限制

1. 仅验证本机回环、明文 HTTP、显式配置的自有测试源；**未验证任何第三方平台**，不把本节结果算作平台覆盖。
2. 不实现也不验证：HTTPS 上游、外部目标、CONNECT 隧道、HTTPS 解密、CA 生成/安装、系统代理修改、浏览器/系统级嗅探、账号/Cookie/登录态采集。
3. 抖音图文 note、真实抖音短链在线跳转、抖音媒体 CDN 直链、快手采集状态与 P2 一致：未实现或未验证（见 §6.4）。
4. 截至候选分支技术预览（`preview/technical-preview-0.5.0` / 草稿 PR #1）：MCP/HTTP 适配器（P4）、AIHOT 推送（P5）、CI 工作流（已在候选分支 GitHub Actions 通过 run `52209184533`；Release 工作流未触发、未发布）、Tauri 2 + Rust/WASM 桌面 UI（已实现并经无头/隐藏 WKWebView 验证，未打包/未签名/未做可见前台验收）已交付；MCP/REST URL 网络工具默认禁用，Agent 采集只读 `LITCHI_CAPTURE_UPSTREAM`，数据面要求令牌并校验 Host/Origin。Go 服务仅在 macOS arm64 本机运行验证（Linux CI 仅格式化/vet/Go 单测/构建与桌面编译检查），未在 Windows 验证。
5. 抓取资源仅保存在会话临时目录并在停止时删除，不持久化、不支持断点续传/大文件流式落盘。

### 7.4 复现命令

```sh
cd capture
gofmt -l .
go vet ./...
go test ./...
go build -o bin/litchi-capture ./cmd/litchi-capture
cd ../core
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
# curl 端到端步骤与实测输出见 docs/DEVELOPMENT-LOG.md P3 §4
```
