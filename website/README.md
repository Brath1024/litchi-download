# litchi-download 文档站（双语静态站）

最小静态文档站：首页、macOS 安装与发布状态、MCP 快速入门、平台实测矩阵；中文 `/zh/...`、英文 `/en/...`，含 canonical / hreflang / sitemap / robots（显式允许 `OAI-SearchBot`）。

## 构建与检查

只需 Node.js（无第三方依赖）：

```bash
node scripts/build-site.mjs   # 生成 website/public/
node scripts/check-site.mjs   # 校验 SEO 元数据、hreflang、sitemap/robots、内部断链与未发布产物链接
```

- 源文件在 `website/src/`：`layout.html`、`pages/*.html`（顶部注释含 `title` / `description`）、`assets/style.css`、`robots.txt`、`headers.txt`（构建为 Pages `_headers`）。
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
npx wrangler pages deploy website/public --project-name litchi-download-docs
```

部署后再在 Pages 项目中绑定自定义域 `litchi-download.litchiuniverse.com`（Cloudflare 会自动创建对应 CNAME；如手工建记录则为 `litchi-download` → `litchi-download-docs.pages.dev`，Proxied），并复核 HTTPS 证书、DNS、`/robots.txt`、`/sitemap.xml`。

部署前检查：

- `wrangler whoami` 必须显示已登录账号；未登录时原样提示：`You are not authenticated. Please run \`wrangler login\`.`（不要把 token 写入仓库或日志）。
- 只在唯一明确的业主 Cloudflare zone 下创建 `litchi-download` 子域名；有多个不确定 zone 时不要猜、不要改 DNS。
- 不要升级账单计划，不创建与本次无关的资源。

## 内容口径

- 已发布：`v0.5.0` GitHub prerelease（unsigned/unnotarized macOS arm64 `.pkg`）。
- 未发布：`v0.5.1` DMG 目前没有 GitHub Release，不得写成已发布或提供下载链接。
- 平台矩阵只是 yt-dlp `2026.12.12` 只读登记 + 2026-12-27 合规探测快照；真实第三方平台 extractor / 下载未实测。
