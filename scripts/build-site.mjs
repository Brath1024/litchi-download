import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SRC = path.join(ROOT, 'website', 'src');
const OUT = path.join(ROOT, 'website', 'public');
const BASE_URL = (process.env.SITE_BASE_URL || 'https://litchi-download.litchiuniverse.com').replace(/\/+$/, '');
const REPO_URL = 'https://github.com/Brath1024/litchi-download';
const LAST_MOD = '2026-12-28';

if (!/^https:\/\/[A-Za-z0-9.-]+(:\d+)?$/.test(BASE_URL)) {
  throw new Error(`SITE_BASE_URL must be an https origin without path: ${BASE_URL}`);
}

const ROUTES = {
  home: { zh: '/zh/', en: '/en/' },
  macos: { zh: '/zh/macos/', en: '/en/macos/' },
  mcp: { zh: '/zh/mcp/', en: '/en/mcp/' },
  platforms: { zh: '/zh/platforms/', en: '/en/platforms/' },
};

const NAV = {
  zh: [
    ['home', '首页', '/zh/'],
    ['macos', 'macOS 安装', '/zh/macos/'],
    ['mcp', 'MCP 快速入门', '/zh/mcp/'],
    ['platforms', '平台实测矩阵', '/zh/platforms/'],
  ],
  en: [
    ['home', 'Home', '/en/'],
    ['macos', 'macOS install', '/en/macos/'],
    ['mcp', 'MCP quick start', '/en/mcp/'],
    ['platforms', 'Platform matrix', '/en/platforms/'],
  ],
};

const FOOTER = {
  zh: `<p>© 2026 litchi-download · Apache-2.0 · <a href="${REPO_URL}">GitHub</a> · <a href="${REPO_URL}/releases">Releases</a></p><p>仅用于合法、获授权的内容与技术研究。本页内容基于仓库文档与 2026-12-28 发布状态核对。</p>`,
  en: `<p>© 2026 litchi-download · Apache-2.0 · <a href="${REPO_URL}">GitHub</a> · <a href="${REPO_URL}/releases">Releases</a></p><p>For lawful, authorized content and technical research only. Based on repository docs and release status checked 2026-12-28.</p>`,
};

const escapeHtml = (value) => String(value)
  .replaceAll('&', '&amp;')
  .replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;')
  .replaceAll('"', '&quot;')
  .replaceAll("'", '&#39;');

function readPage(id, lang) {
  const file = path.join(SRC, 'pages', `${id}.${lang}.html`);
  const raw = fs.readFileSync(file, 'utf8');
  const match = raw.match(/^<!--\s*([\s\S]*?)-->\s*/);
  if (!match) throw new Error(`Missing metadata comment in ${file}`);
  const meta = {};
  for (const line of match[1].trim().split('\n')) {
    const idx = line.indexOf(':');
    if (idx === -1) throw new Error(`Bad metadata line in ${file}: ${line}`);
    meta[line.slice(0, idx).trim()] = line.slice(idx + 1).trim();
  }
  for (const key of ['title', 'description']) {
    if (!meta[key]) throw new Error(`Missing ${key} in ${file}`);
  }
  return { meta, body: raw.slice(match[0].length).trim() };
}

function buildNav(lang, activeId) {
  const items = NAV[lang].map(([id, label, href]) => {
    const current = id === activeId ? ' aria-current="page"' : '';
    return `<a href="${href}"${current}>${escapeHtml(label)}</a>`;
  });
  items.push(`<a href="${REPO_URL}">GitHub</a>`);
  return items.join('\n      ');
}

function renderPage(id, lang) {
  const { meta, body } = readPage(id, lang);
  const other = lang === 'zh' ? 'en' : 'zh';
  const canonical = `${BASE_URL}${ROUTES[id][lang]}`;
  const altZh = `${BASE_URL}${ROUTES[id].zh}`;
  const altEn = `${BASE_URL}${ROUTES[id].en}`;
  const tokens = {
    html_lang: lang === 'zh' ? 'zh-CN' : 'en',
    og_locale: lang === 'zh' ? 'zh_CN' : 'en_US',
    title: escapeHtml(meta.title),
    description: escapeHtml(meta.description),
    canonical,
    alt_zh: altZh,
    alt_en: altEn,
    alt_default: altZh,
    home_url: ROUTES.home[lang],
    nav_label: lang === 'zh' ? '主导航' : 'Main navigation',
    nav: buildNav(lang, id),
    switch_url: ROUTES[id][other],
    switch_hreflang: other === 'zh' ? 'zh-CN' : 'en',
    switch_html_lang: other === 'zh' ? 'zh-CN' : 'en',
    switch_label: other === 'zh' ? '简体中文' : 'English',
    body,
    footer: FOOTER[lang],
  };
  let html = fs.readFileSync(path.join(SRC, 'layout.html'), 'utf8');
  for (const [key, value] of Object.entries(tokens)) {
    html = html.replaceAll(`{{${key}}}`, value);
  }
  if (html.includes('{{')) throw new Error(`Unresolved placeholder in ${id}.${lang}`);
  return html;
}

function write(relPath, content) {
  const target = path.join(OUT, relPath);
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.writeFileSync(target, content);
}

fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(OUT, { recursive: true });

let pageCount = 0;
for (const id of Object.keys(ROUTES)) {
  for (const lang of ['zh', 'en']) {
    write(path.join(ROUTES[id][lang], 'index.html'), renderPage(id, lang));
    pageCount += 1;
  }
}

write('index.html', `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<meta http-equiv="refresh" content="0; url=/zh/">
<title>litchi-download 文档</title>
<link rel="canonical" href="${BASE_URL}/zh/">
<link rel="alternate" hreflang="zh-CN" href="${BASE_URL}/zh/">
<link rel="alternate" hreflang="en" href="${BASE_URL}/en/">
<link rel="alternate" hreflang="x-default" href="${BASE_URL}/zh/">
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/assets/style.css">
</head>
<body>
<main class="wrap">
<h1>litchi-download 文档</h1>
<p>正在跳转到 <a href="/zh/">简体中文</a>…</p>
<p>Redirecting to <a href="/en/">English</a>…</p>
</main>
</body>
</html>
`);

write('404.html', `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>404 — litchi-download 文档 / Docs</title>
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/assets/style.css">
</head>
<body>
<main class="wrap">
<h1>404 · 页面不存在 / Page not found</h1>
<p><a href="/zh/">简体中文首页</a> · <a href="/en/">English home</a></p>
</main>
</body>
</html>
`);

fs.mkdirSync(path.join(OUT, 'assets'), { recursive: true });
for (const name of fs.readdirSync(path.join(SRC, 'assets'))) {
  fs.copyFileSync(path.join(SRC, 'assets', name), path.join(OUT, 'assets', name));
}

const robots = fs.readFileSync(path.join(SRC, 'robots.txt'), 'utf8').replaceAll('{{BASE_URL}}', BASE_URL);
write('robots.txt', robots);
fs.copyFileSync(path.join(SRC, 'headers.txt'), path.join(OUT, '_headers'));

const sitemapEntries = [];
for (const id of Object.keys(ROUTES)) {
  const altZh = `${BASE_URL}${ROUTES[id].zh}`;
  const altEn = `${BASE_URL}${ROUTES[id].en}`;
  for (const lang of ['zh', 'en']) {
    sitemapEntries.push(`  <url>
    <loc>${BASE_URL}${ROUTES[id][lang]}</loc>
    <lastmod>${LAST_MOD}</lastmod>
    <xhtml:link rel="alternate" hreflang="zh-CN" href="${altZh}"/>
    <xhtml:link rel="alternate" hreflang="en" href="${altEn}"/>
    <xhtml:link rel="alternate" hreflang="x-default" href="${altZh}"/>
  </url>`);
  }
}
write('sitemap.xml', `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">
${sitemapEntries.join('\n')}
</urlset>
`);

console.log(`Built ${pageCount} localized pages + / redirect + 404 + sitemap.xml + robots.txt + _headers into ${path.relative(ROOT, OUT)} (base ${BASE_URL})`);
