# litchi-download 官网 + 文档站（双语静态站）

面向 `https://litchi-download.litchiuniverse.com/` 的官方站点与文档站，零第三方依赖、沿用现有静态构建与 Cloudflare Pages 项目 `litchi-download-docs`。

- 首页：采集器与 Agent 采集定位、启动即显示的采集面板真实截图、直接下载入口、Apple Silicon / macOS 版本、未签名未公证提示、标签/备注/看板与 MCP/Skill 摘要、公开包与 main 开发版边界。
- 文档：持久侧栏、本页目录（滚动高亮）、搜索（侧栏按钮或 `⌘K` / `Ctrl+K`，索引为 `/assets/search-index.json`）、代码复制按钮、移动端抽屉导航与本页目录、面包屑、上一页 / 下一页。
- 页面（中英一致）：首页 `/zh/` `/en/`、下载与安装 `/zh/macos/` `/en/macos/`、首次使用与排查 `/zh/start/` `/en/start/`、平台与实测边界 `/zh/platforms/` `/en/platforms/`、MCP 快速入门 `/zh/mcp/` `/en/mcp/`、架构总览 `/zh/architecture/` `/en/architecture/`；含 canonical / hreflang / sitemap / robots（显式允许 `OAI-SearchBot`）。
- 视觉与 `/zh/` 一起保持荔枝珊瑚 / 青绿 / 石墨、暖纸阅读面板、宋体标题与零依赖系统字体；动效遵循 `prefers-reduced-motion`。

## 构建与检查

只需 Node.js（无第三方依赖）：

```bash
node scripts/build-site.mjs   # 生成 website/public/（含 assets/search-index.json）
node scripts/check-site.mjs   # 校验 SEO、hreflang、sitemap/robots、内部断链、文档组件、搜索索引与 CSP 约束
node scripts/test-site.mjs    # 在临时副本验证版本切换、非法配置与未重建产物的反例
```

- 源文件在 `website/src/`：`layout.html`、`pages/*.html`（顶部注释含 `title` / `description`）、`assets/style.css`、`assets/site.js`、`assets/mark.svg`、`assets/favicon.svg`、`assets/app.png`、`robots.txt`、`headers.txt`（构建为 Pages `_headers`）；发布元数据在 `website/release.json`，真实界面截图的版本、日期与 SHA-256 独立记录在 `website/screenshot.json`。页面标题、description、搜索索引和正文中的版本、下载 URL、文件名、大小与 SHA-256 在构建时统一注入；构建会写入 `website/public/assets/build-state.json`，供 `check-site.mjs` 识别只改配置却未重建的过期产物。
- 目标域名默认 `https://litchi-download.litchiuniverse.com`；如需改用其他 origin，构建和检查时传同一个环境变量：

```bash
SITE_BASE_URL=https://<final-origin> node scripts/build-site.mjs
SITE_BASE_URL=https://<final-origin> node scripts/check-site.mjs
```

本地预览：

```bash
python3 -m http.server 8788 --bind 127.0.0.1 --directory website/public
# 打开 http://127.0.0.1:8788/zh/ 与 /en/
```

## Cloudflare Pages 部署（需要已认证的 Cloudflare CLI/账号）

```bash
npx -y wrangler@3.114.17 pages deploy website/public --project-name litchi-download-docs
```

自定义域 `litchi-download.litchiuniverse.com` 已绑定到该项目（CNAME `litchi-download` → `litchi-download-docs.pages.dev`，Proxied）；无需改动其他 DNS。部署后复核 HTTPS、页面、`/assets/*`、`/robots.txt`、`/sitemap.xml` 与安全响应头。

部署前检查：

- `wrangler whoami` 必须显示已登录账号；未登录时原样提示：`You are not authenticated. Please run \`wrangler login\`.`（不要把 token 写入仓库或日志）。
- 只在唯一明确的业主 Cloudflare zone 下操作；有多个不确定 zone 时不要猜、不要改 DNS。
- 不要升级账单计划，不创建与本次无关的资源。
- `_headers` 的 CSP 仅允许同源脚本/样式/连接、Pages 自动注入的 Cloudflare Web Analytics beacon（`static.cloudflareinsights.com` / `cloudflareinsights.com`）与 `data:` 图片；页面不得加入内联 `<script>`、`style` 属性或 `javascript:` 链接（`check-site.mjs` 会失败）。

## 内容口径

- 当前已发布：`v0.5.4` GitHub **prerelease**，2026-12-30 公开的本机干净构建技术预览（unsigned/unnotarized macOS 11.0+ arm64 `.dmg`，38,854,030 bytes）；不捆绑 ffmpeg，Gatekeeper 实测拒绝。最终包未复测可见窗口及双击安装，不宣称托管 Release 工作流成功。下载只指向按标签固定的 Release，禁止用会跳过预发行的 `latest` 代表当前版本。
- 当前 `main` 开发版（2027-01-01，未发布安装包）：启动即显示采集面板、批量采集、标签/备注/采集看板、原链复制、可选本机历史、JSON/CSV 导出、独立 `litchi-mcp` 与随包 Skill。官网介绍这些开发版能力时必须明确说明公开 v0.5.4 DMG 尚未包含，不得把开发版说成公开 Release。
- 没有已定下一版本时省略 `nextVersion`，不展示猜测的版本或发布承诺。该字段若存在仍必须为合法版本且不同于当前版本；截图版本独立保留真实 v0.5.3。
- 同步版本时：更新 `website/release.json` 的 version / tag / publishedAt / checkedAt / nextVersion、DMG 文件名 / 字节数 / SHA-256，再运行构建与检查。版本字段必须完整、非空且合法；`checksumAsset` 只能是同一 Release 内的文件名，`sizeBytes` 必须是正整数，`nextVersion` 不得等于当前版本，日期与 macOS 架构/最低版本也会校验。
- 截图与发布版本解耦：只更新 `website/release.json` 时，页面仍使用 `website/screenshot.json` 标注现有 `assets/app.png` 的真实版本，不能把旧截图伪称新版。只有重新截取真实界面后，才更新图片与 `website/screenshot.json` 的 version / capturedAt / SHA-256，并重建检查。`assets/app.png` 当前是 2027-01-01 从本机已安装的 main 开发版 v0.5.4 真实窗口截取的启动空态采集面板；仅裁去底部下载队列区域，未重绘界面或伪造数据，页面明确标注“main 开发版”与“采集面板 · 本机空态”。
- 平台内容：yt-dlp `2026.12.12` 只读登记 + 2026-12-27 合规探测快照 + 本机合成媒体验收；真实平台只记录 1 条公开抖音分享视频的匿名成功样本，不构成覆盖、持续可用或统一无水印承诺。
