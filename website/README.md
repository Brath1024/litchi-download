# litchi-download 官网 + 文档站（双语静态站）

面向 `https://litchi-download.litchiuniverse.com/` 的官方站点与文档站，零第三方依赖、沿用现有静态构建与 Cloudflare Pages 项目 `litchi-download-docs`。

- 首页：产品 hero 与抽象核心地图预览（不伪造界面/能力）、新荔枝品牌图标、双 CTA（开始使用 / GitHub）、能力与限制、架构 / Agent / 平台矩阵入口、发布状态。
- 文档：持久侧栏、本页目录（滚动高亮）、搜索（侧栏按钮或 `⌘K` / `Ctrl+K`，索引为 `/assets/search-index.json`）、代码复制按钮、移动端抽屉导航与本页目录、面包屑、上一页 / 下一页。
- 页面（中英一致）：首页 `/zh/` `/en/`、快速开始 `/zh/start/` `/en/start/`、macOS 安装 `/zh/macos/` `/en/macos/`、MCP 快速入门 `/zh/mcp/` `/en/mcp/`、架构总览 `/zh/architecture/` `/en/architecture/`、平台实测矩阵 `/zh/platforms/` `/en/platforms/`；含 canonical / hreflang / sitemap / robots（显式允许 `OAI-SearchBot`）。
- 视觉与 `/zh/` 一起保持荔枝珊瑚 / 青绿 / 石墨、暖纸阅读面板、宋体标题与零依赖系统字体；动效遵循 `prefers-reduced-motion`。

## 构建与检查

只需 Node.js（无第三方依赖）：

```bash
node scripts/build-site.mjs   # 生成 website/public/（含 assets/search-index.json）
node scripts/check-site.mjs   # 校验 SEO、hreflang、sitemap/robots、内部断链、文档组件、搜索索引与 CSP 约束
```

- 源文件在 `website/src/`：`layout.html`、`pages/*.html`（顶部注释含 `title` / `description`）、`assets/style.css`、`assets/site.js`、`assets/mark.svg`、`assets/favicon.svg`、`robots.txt`、`headers.txt`（构建为 Pages `_headers`）。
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

- 已发布：`v0.5.0` GitHub prerelease（unsigned/unnotarized macOS arm64 `.pkg`）。
- 未发布：`v0.5.1` DMG 目前没有 GitHub Release，不得写成已发布或提供下载链接；仓库内仅为本机验证候选（非 Release）。
- 平台矩阵只是 yt-dlp `2026.12.12` 只读登记 + 2026-12-27 合规探测快照；真实第三方平台 extractor / 下载未实测。
