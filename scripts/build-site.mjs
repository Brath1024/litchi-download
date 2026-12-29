import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SRC = path.join(ROOT, 'website', 'src');
const OUT = path.join(ROOT, 'website', 'public');
const BASE_URL = (process.env.SITE_BASE_URL || 'https://litchi-download.litchiuniverse.com').replace(/\/+$/, '');
const REPO_URL = 'https://github.com/Brath1024/litchi-download';
const RELEASE = JSON.parse(fs.readFileSync(path.join(ROOT, 'website', 'release.json'), 'utf8'));
const LAST_MOD = RELEASE.checkedAt;

if (RELEASE.tag !== `v${RELEASE.version}`) {
  throw new Error('website/release.json: tag must match v{version}');
}
if (!RELEASE.macos.asset.includes(RELEASE.version) || !RELEASE.macos.asset.endsWith('.dmg')) {
  throw new Error('website/release.json: macOS asset must name the current version and end in .dmg');
}
if (!/^[0-9a-f]{64}$/.test(RELEASE.macos.sha256)) {
  throw new Error('website/release.json: macOS sha256 must be 64 lowercase hex characters');
}

const RELEASE_TOKENS = {
  release_version: RELEASE.version,
  release_tag: RELEASE.tag,
  release_url: `${REPO_URL}/releases/tag/${RELEASE.tag}`,
  download_url: `${REPO_URL}/releases/download/${RELEASE.tag}/${RELEASE.macos.asset}`,
  checksum_url: `${REPO_URL}/releases/download/${RELEASE.tag}/${RELEASE.macos.checksumAsset}`,
  release_asset: RELEASE.macos.asset,
  release_sha256: RELEASE.macos.sha256,
  release_size_bytes: RELEASE.macos.sizeBytes.toLocaleString('en-US'),
  macos_min: RELEASE.macos.minimumMacOS,
  macos_arch: RELEASE.macos.arch,
  publish_date: RELEASE.publishedAt,
  checked_date: RELEASE.checkedAt,
  next_version: RELEASE.nextVersion,
};

function applyReleaseTokens(value) {
  let text = value;
  for (const [key, replacement] of Object.entries(RELEASE_TOKENS)) {
    text = text.replaceAll(`{{${key}}}`, replacement);
  }
  return text;
}

if (!/^https:\/\/[A-Za-z0-9.-]+(:\d+)?$/.test(BASE_URL)) {
  throw new Error(`SITE_BASE_URL must be an https origin without path: ${BASE_URL}`);
}

const ROUTES = {
  home: { zh: '/zh/', en: '/en/' },
  start: { zh: '/zh/start/', en: '/en/start/' },
  macos: { zh: '/zh/macos/', en: '/en/macos/' },
  mcp: { zh: '/zh/mcp/', en: '/en/mcp/' },
  architecture: { zh: '/zh/architecture/', en: '/en/architecture/' },
  platforms: { zh: '/zh/platforms/', en: '/en/platforms/' },
};

const PAGE_LABELS = {
  zh: {
    home: '首页',
    start: '使用帮助',
    macos: '下载与安装',
    mcp: 'MCP 快速入门',
    architecture: '架构总览',
    platforms: '平台与边界',
  },
  en: {
    home: 'Home',
    start: 'Help',
    macos: 'Download & install',
    mcp: 'MCP quick start',
    architecture: 'Architecture',
    platforms: 'Platform limits',
  },
};

const DOC_ORDER = ['macos', 'start', 'platforms', 'mcp', 'architecture'];

const DOC_GROUPS = {
  zh: [
    { title: '下载与使用', ids: ['macos', 'start'] },
    { title: '平台与开发', ids: ['platforms', 'mcp', 'architecture'] },
  ],
  en: [
    { title: 'DOWNLOAD & USE', ids: ['macos', 'start'] },
    { title: 'PLATFORMS & DEVELOPERS', ids: ['platforms', 'mcp', 'architecture'] },
  ],
};

const NAV = {
  zh: [
    ['macos', '下载', '/zh/macos/'],
    ['start', '帮助', '/zh/start/'],
    ['platforms', '平台边界', '/zh/platforms/'],
    ['architecture', '开发者', '/zh/architecture/'],
  ],
  en: [
    ['macos', 'Download', '/en/macos/'],
    ['start', 'Help', '/en/start/'],
    ['platforms', 'Platform limits', '/en/platforms/'],
    ['architecture', 'Developers', '/en/architecture/'],
  ],
};

const SEARCH_DIALOG = {
  zh: `<dialog class="search-dialog" id="search-dialog" aria-labelledby="search-title">
  <div class="search-head">
    <h2 id="search-title">搜索文档</h2>
    <button class="search-close" type="button" data-search-close aria-label="关闭搜索">Esc</button>
  </div>
  <form class="search-form" role="search">
    <label class="sr-only" for="search-input">搜索文档</label>
    <input class="search-input" id="search-input" type="search" placeholder="搜索页面、标题或关键词…" autocomplete="off" spellcheck="false">
  </form>
  <div class="search-results" id="search-results" aria-live="polite"></div>
</dialog>`,
  en: `<dialog class="search-dialog" id="search-dialog" aria-labelledby="search-title">
  <div class="search-head">
    <h2 id="search-title">Search docs</h2>
    <button class="search-close" type="button" data-search-close aria-label="Close search">Esc</button>
  </div>
  <form class="search-form" role="search">
    <label class="sr-only" for="search-input">Search docs</label>
    <input class="search-input" id="search-input" type="search" placeholder="Search pages, headings or keywords…" autocomplete="off" spellcheck="false">
  </form>
  <div class="search-results" id="search-results" aria-live="polite"></div>
</dialog>`,
};

const escapeHtml = (value) => String(value)
  .replaceAll('&', '&amp;')
  .replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;')
  .replaceAll('"', '&quot;')
  .replaceAll("'", '&#39;');

const stripTags = (value) => String(value)
  .replace(/<[^>]*>/g, '')
  .replace(/\s+/g, ' ')
  .trim();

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
  return NAV[lang].map(([id, label, href]) => {
    const current = id === activeId ? ' aria-current="page"' : '';
    return `<a href="${href}"${current}>${escapeHtml(label)}</a>`;
  }).join('\n      ');
}

function buildMobileLinks(lang, activeId) {
  const downloadLabel = lang === 'zh'
    ? `下载 v${RELEASE.version} · Apple Silicon`
    : `Download v${RELEASE.version} · Apple Silicon`;
  const items = [`<a class="mobile-download" href="${RELEASE_TOKENS.download_url}">${downloadLabel}</a>`];
  items.push(...DOC_ORDER.map((id) => {
    const current = id === activeId ? ' aria-current="page"' : '';
    return `<a href="${ROUTES[id][lang]}"${current}>${escapeHtml(PAGE_LABELS[lang][id])}</a>`;
  }));
  items.push(`<a href="${REPO_URL}">GitHub</a>`);
  return items.join('\n    ');
}

function buildSidebar(lang, activeId) {
  const groups = DOC_GROUPS[lang].map((group) => {
    const links = group.ids.map((id) => {
      const current = id === activeId ? ' aria-current="page"' : '';
      return `<a href="${ROUTES[id][lang]}"${current}>${escapeHtml(PAGE_LABELS[lang][id])}</a>`;
    }).join('\n        ');
    return `<div class="docs-nav-group">
      <p class="docs-nav-title">${escapeHtml(group.title)}</p>
      <nav class="docs-nav" aria-label="${escapeHtml(group.title)}">
        ${links}
      </nav>
    </div>`;
  }).join('\n    ');
  const foot = lang === 'zh'
    ? `技术预览 · 状态核对 ${RELEASE.checkedAt}<br><a href="${REPO_URL}">github.com/Brath1024/litchi-download</a>`
    : `Technical preview · status checked ${RELEASE.checkedAt}<br><a href="${REPO_URL}">github.com/Brath1024/litchi-download</a>`;
  return `<div class="docs-sidebar-head">
      <p class="sidebar-label">${lang === 'zh' ? '文档目录' : 'DOCS INDEX'}</p>
      <button class="docs-sidebar-close" type="button" data-docs-close aria-label="${lang === 'zh' ? '关闭目录' : 'Close docs navigation'}">×</button>
    </div>
    <button class="sidebar-search" type="button" data-search-open>
      <svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="4.2" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="m10.2 10.2 3 3" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>
      <span>${lang === 'zh' ? '搜索文档' : 'Search docs'}</span>
      <kbd>⌘K</kbd>
    </button>
    ${groups}
    <div class="docs-sidebar-foot">${foot}</div>`;
}

function enhanceHeadings(body, lang) {
  const items = [];
  let h2Count = 0;
  let h3Count = 0;
  let current = null;
  const anchorLabel = lang === 'zh' ? '链接到本节' : 'Link to this section';
  const html = body.replace(/<(h2|h3)([^>]*)>([\s\S]*?)<\/\1>/g, (match, tag, attrs, inner) => {
    const text = stripTags(inner);
    let id;
    if (tag === 'h2') {
      h2Count += 1;
      h3Count = 0;
      id = `s${h2Count}`;
      current = { id, text, children: [] };
      items.push(current);
    } else {
      h3Count += 1;
      id = `s${h2Count}-${h3Count}`;
      if (!current) {
        current = { id: 's0', text: '', children: [] };
        items.push(current);
      }
      current.children.push({ id, text });
    }
    return `<${tag}${attrs} id="${id}">${inner}<a class="heading-anchor" href="#${id}" aria-label="${anchorLabel}">#</a></${tag}>`;
  });
  return { html, items };
}

function buildTocList(items) {
  const rows = items.map((item) => {
    const children = item.children.length
      ? `<ul>${item.children.map((child) => `<li class="toc-h3"><a href="#${child.id}">${escapeHtml(child.text)}</a></li>`).join('')}</ul>`
      : '';
    return `<li><a href="#${item.id}">${escapeHtml(item.text)}</a>${children}</li>`;
  }).join('');
  return `<ul class="toc-list">${rows}</ul>`;
}

function buildBreadcrumbs(lang, id) {
  const t = (zh, en) => (lang === 'zh' ? zh : en);
  return `<nav class="breadcrumbs" aria-label="${t('面包屑', 'Breadcrumbs')}">
      <ol>
        <li><a href="${ROUTES.home[lang]}">${escapeHtml(PAGE_LABELS[lang].home)}</a></li>
        <li><a href="${ROUTES.macos[lang]}">${t('文档', 'Docs')}</a></li>
        <li aria-current="page">${escapeHtml(PAGE_LABELS[lang][id])}</li>
      </ol>
      <span class="doc-updated">${t(`更新于 ${RELEASE.checkedAt}`, `Updated ${RELEASE.checkedAt}`)}</span>
    </nav>`;
}

function buildPrevNext(lang, id) {
  const t = (zh, en) => (lang === 'zh' ? zh : en);
  const index = DOC_ORDER.indexOf(id);
  const prev = index > 0 ? DOC_ORDER[index - 1] : null;
  const next = index < DOC_ORDER.length - 1 ? DOC_ORDER[index + 1] : null;
  if (!prev && !next) return '';
  const link = (target, dir) => {
    if (!target) return '';
    const label = dir === 'prev' ? t('← 上一页', '← Previous') : t('下一页 →', 'Next →');
    return `<a class="page-nav-link ${dir}" href="${ROUTES[target][lang]}"><span>${label}</span><strong>${escapeHtml(PAGE_LABELS[lang][target])}</strong></a>`;
  };
  const links = [link(prev, 'prev'), link(next, 'next')].filter(Boolean).join('\n      ');
  return `<nav class="page-nav" aria-label="${t('文档翻页', 'Docs pagination')}">
      ${links}
    </nav>`;
}

function buildFooter(lang) {
  const t = (zh, en) => (lang === 'zh' ? zh : en);
  const brandLine = t(
    '面向合法、获授权内容的开源 macOS 下载器。解析、格式、队列与本地文件，一套清晰流程。',
    'An open-source macOS downloader for lawful, authorized content. Resolve, choose a format, queue, and save locally in one clear flow.',
  );
  const legal = t(
    `仅用于合法、获授权的内容与技术研究。发布状态与校验值核对至 ${RELEASE.checkedAt}。`,
    `For lawful, authorized content and technical research only. Release status and checksums checked ${RELEASE.checkedAt}.`,
  );
  return `<footer class="site-footer">
  <div class="container footer-grid">
    <div class="footer-brand">
      <a class="brand" href="${ROUTES.home[lang]}" aria-label="litchi-download">
        <img class="brand-mark" src="/assets/mark.svg" width="34" height="34" alt="">
        <span class="brand-text">litchi-download<small>OPEN SOURCE · APACHE-2.0</small></span>
      </a>
      <p>${brandLine}</p>
    </div>
    <div class="footer-col">
      <h4>${t('使用', 'USE')}</h4>
      <a href="${ROUTES.macos[lang]}">${escapeHtml(PAGE_LABELS[lang].macos)}</a>
      <a href="${ROUTES.start[lang]}">${escapeHtml(PAGE_LABELS[lang].start)}</a>
      <a href="${ROUTES.platforms[lang]}">${escapeHtml(PAGE_LABELS[lang].platforms)}</a>
    </div>
    <div class="footer-col">
      <h4>${t('开发', 'DEVELOPERS')}</h4>
      <a href="${ROUTES.mcp[lang]}">${escapeHtml(PAGE_LABELS[lang].mcp)}</a>
      <a href="${ROUTES.architecture[lang]}">${escapeHtml(PAGE_LABELS[lang].architecture)}</a>
      <a href="${REPO_URL}">GitHub</a>
    </div>
    <div class="footer-col">
      <h4>${t('项目', 'PROJECT')}</h4>
      <a href="${REPO_URL}/releases/tag/${RELEASE.tag}">${RELEASE.tag} Release</a>
      <a href="${REPO_URL}/blob/main/LICENSE">Apache-2.0</a>
      <a href="${REPO_URL}/blob/main/SECURITY.md">${t('安全策略', 'Security')}</a>
    </div>
  </div>
  <div class="container footer-bottom">
    <span>© 2026 litchi-download · Apache-2.0</span>
    <span class="footer-legal">${legal}</span>
  </div>
</footer>`;
}

const searchIndex = [];

function renderPage(id, lang) {
  const { meta, body: sourceBody } = readPage(id, lang);
  const body = applyReleaseTokens(sourceBody);
  const other = lang === 'zh' ? 'en' : 'zh';
  const canonical = `${BASE_URL}${ROUTES[id][lang]}`;
  let main = body;
  let searchDialog = '';
  if (id !== 'home') {
    searchDialog = SEARCH_DIALOG[lang];
    const { html, items } = enhanceHeadings(body, lang);
    const tocList = buildTocList(items);
    const tocMobile = items.length
      ? `<details class="toc-mobile">
        <summary>${lang === 'zh' ? '本页目录' : 'On this page'}</summary>
        ${tocList}
      </details>`
      : '';
    const tocDesktop = items.length
      ? `<p class="toc-title">${lang === 'zh' ? '本页目录' : 'ON THIS PAGE'}</p>${tocList}`
      : '';
    const sidebar = buildSidebar(lang, id);
    main = `<div class="doc-shell">
  <aside class="docs-sidebar" id="docs-sidebar" aria-label="${lang === 'zh' ? '文档导航' : 'Docs navigation'}">
    ${sidebar}
  </aside>
  <div class="docs-content">
    <div class="docs-mobile-bar">
      <button class="docs-menu-btn" type="button" data-docs-toggle aria-expanded="false" aria-controls="docs-sidebar">
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 4h11M2.5 8h11M2.5 12h11" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>
        <span>${lang === 'zh' ? '目录' : 'Contents'}</span>
      </button>
      <button class="search-trigger" type="button" data-search-open>
        <svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="7" cy="7" r="4.2" fill="none" stroke="currentColor" stroke-width="1.3"/><path d="m10.2 10.2 3 3" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>
        <span>${lang === 'zh' ? '搜索文档' : 'Search docs'}</span>
      </button>
    </div>
    <article class="doc-sheet">
      ${tocMobile}
      ${buildBreadcrumbs(lang, id)}
      ${html}
      ${buildPrevNext(lang, id)}
    </article>
  </div>
  <aside class="docs-toc" aria-label="${lang === 'zh' ? '本页目录' : 'On this page'}">
    ${tocDesktop}
  </aside>
</div>
<div class="docs-scrim" data-docs-scrim hidden></div>`;

    const headings = [];
    for (const item of items) {
      headings.push({ id: item.id, text: item.text });
      for (const child of item.children) headings.push({ id: child.id, text: child.text });
    }
    searchIndex.push({
      lang,
      id,
      url: `${BASE_URL}${ROUTES[id][lang]}`,
      title: meta.title,
      navTitle: PAGE_LABELS[lang][id],
      description: meta.description,
      body: stripTags(html).slice(0, 8000),
      headings,
    });
  }

  const tokens = {
    html_lang: lang === 'zh' ? 'zh-CN' : 'en',
    og_locale: lang === 'zh' ? 'zh_CN' : 'en_US',
    title: escapeHtml(meta.title),
    description: escapeHtml(meta.description),
    canonical,
    alt_zh: `${BASE_URL}${ROUTES[id].zh}`,
    alt_en: `${BASE_URL}${ROUTES[id].en}`,
    alt_default: `${BASE_URL}${ROUTES[id].zh}`,
    body_class: id === 'home' ? 'is-home' : 'is-doc',
    home_url: ROUTES.home[lang],
    nav_label: lang === 'zh' ? '主导航' : 'Main navigation',
    nav_links: buildNav(lang, id),
    lang_url: ROUTES[id][other],
    lang_hreflang: other === 'zh' ? 'zh-CN' : 'en',
    lang_html_lang: other === 'zh' ? 'zh-CN' : 'en',
    lang_label: other === 'zh' ? '简体中文' : 'English',
    cta_url: ROUTES.macos[lang],
    cta_label: lang === 'zh' ? '下载' : 'Download',
    menu_label: lang === 'zh' ? '打开菜单' : 'Open menu',
    skip_label: lang === 'zh' ? '跳到正文' : 'Skip to content',
    mobile_links: buildMobileLinks(lang, id),
    main,
    footer: buildFooter(lang),
    search_dialog: searchDialog,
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

searchIndex.sort((a, b) => {
  const langOrder = a.lang === 'zh' ? 0 : 1;
  const otherLang = b.lang === 'zh' ? 0 : 1;
  if (langOrder !== otherLang) return langOrder - otherLang;
  return DOC_ORDER.indexOf(a.id) - DOC_ORDER.indexOf(b.id);
});
write('assets/search-index.json', JSON.stringify(searchIndex));

write('index.html', `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<meta http-equiv="refresh" content="0; url=/zh/">
<title>litchi-download</title>
<link rel="canonical" href="${BASE_URL}/zh/">
<link rel="alternate" hreflang="zh-CN" href="${BASE_URL}/zh/">
<link rel="alternate" hreflang="en" href="${BASE_URL}/en/">
<link rel="alternate" hreflang="x-default" href="${BASE_URL}/zh/">
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/assets/style.css">
</head>
<body>
<main class="container simple-page">
<div class="doc-sheet">
<p class="eyebrow">litchi-download</p>
<h1>正在跳转到简体中文…</h1>
<p>Redirecting to <a href="/en/">English</a>…</p>
</div>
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
<title>404 — litchi-download</title>
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/assets/style.css">
</head>
<body>
<main class="container simple-page">
<div class="doc-sheet">
<p class="eyebrow">404 · NOT FOUND</p>
<h1>页面不存在 / Page not found</h1>
<p>这个地址没有对应页面。可以回到 <a href="/zh/">简体中文首页</a> 或 <a href="/en/">English home</a>。</p>
<p class="muted">This address has no matching page. Return to the <a href="/zh/">Chinese home</a> or <a href="/en/">English home</a>.</p>
</div>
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

console.log(`Built ${pageCount} localized pages + / redirect + 404 + search-index.json + sitemap.xml + robots.txt + _headers into ${path.relative(ROOT, OUT)} (base ${BASE_URL})`);
