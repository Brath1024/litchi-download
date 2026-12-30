import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadSiteData, sha256 } from './site-config.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const OUT = path.join(ROOT, 'website', 'public');
const BASE_URL = (process.env.SITE_BASE_URL || 'https://litchi-download.litchiuniverse.com').replace(/\/+$/, '');
const REPO_URL = 'https://github.com/Brath1024/litchi-download';
let SITE;
try {
  SITE = loadSiteData(ROOT);
} catch (error) {
  console.error(`CONFIG FAIL ${error.message}`);
  process.exit(1);
}
const RELEASE = SITE.release;
const SCREENSHOT = SITE.screenshot;
const RELEASE_URL = `${REPO_URL}/releases/tag/${RELEASE.tag}`;
const DOWNLOAD_URL = `${REPO_URL}/releases/download/${RELEASE.tag}/${RELEASE.macos.asset}`;

const ROUTES = {
  home: { zh: '/zh/', en: '/en/' },
  start: { zh: '/zh/start/', en: '/en/start/' },
  macos: { zh: '/zh/macos/', en: '/en/macos/' },
  mcp: { zh: '/zh/mcp/', en: '/en/mcp/' },
  architecture: { zh: '/zh/architecture/', en: '/en/architecture/' },
  platforms: { zh: '/zh/platforms/', en: '/en/platforms/' },
};
const DOC_IDS = ['start', 'macos', 'mcp', 'architecture', 'platforms'];

const errors = [];
const warnings = [];
let linksChecked = 0;
let externalLinks = 0;
const titles = new Map();

const fail = (msg) => errors.push(msg);
const compareState = (expected, actual, prefix = '') => {
  for (const [key, value] of Object.entries(expected)) {
    const name = prefix ? `${prefix}.${key}` : key;
    const current = actual && typeof actual === 'object' ? actual[key] : undefined;
    if (value && typeof value === 'object') {
      compareState(value, current, name);
    } else if (!Object.is(current, value)) {
      fail(`stale build: ${name} is ${JSON.stringify(current)}, current config is ${JSON.stringify(value)}; rerun node scripts/build-site.mjs`);
    }
  }
};
const decode = (s) => s
  .replaceAll('&amp;', '&')
  .replaceAll('&lt;', '<')
  .replaceAll('&gt;', '>')
  .replaceAll('&quot;', '"')
  .replaceAll('&#39;', "'");

const matchOne = (html, re, label, file) => {
  const m = html.match(re);
  if (!m) {
    fail(`${file}: missing ${label}`);
    return null;
  }
  return decode(m[1]);
};

if (!fs.existsSync(OUT)) {
  fail('website/public does not exist; run node scripts/build-site.mjs first');
}

const files = [];
function walk(dir) {
  if (!fs.existsSync(dir)) return;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full);
    else files.push(full);
  }
}
walk(OUT);

for (const file of files) {
  if (!/\.(html|css|js|json|txt|xml)$|^_headers$/.test(path.basename(file))) continue;
  const text = fs.readFileSync(file, 'utf8');
  if (text.includes('{{')) fail(`${path.relative(OUT, file)}: unresolved template placeholder`);
}

const htmlByRoute = new Map();
const canonicalByRoute = new Map();
const descriptionByRoute = new Map();
for (const [id, routes] of Object.entries(ROUTES)) {
  for (const lang of ['zh', 'en']) {
    const rel = path.join(routes[lang], 'index.html');
    const file = path.join(OUT, rel);
    const label = rel;
    if (!fs.existsSync(file)) {
      fail(`${label}: missing built page`);
      continue;
    }
    const html = fs.readFileSync(file, 'utf8');
    htmlByRoute.set(`${id}:${lang}`, html);
    const htmlLang = matchOne(html, /<html lang="([^"]+)"/, 'html lang', label);
    const expectedLang = lang === 'zh' ? 'zh-CN' : 'en';
    if (htmlLang && htmlLang !== expectedLang) fail(`${label}: html lang=${htmlLang}, expected ${expectedLang}`);

    const title = matchOne(html, /<title>([^<]+)<\/title>/, 'title', label);
    if (title) {
      if (title.length < 10 || title.length > 75) warnings.push(`${label}: title length ${title.length} (recommended 10-70)`);
      if (titles.has(title)) fail(`${label}: duplicate title with ${titles.get(title)}`);
      titles.set(title, label);
    }
    const description = matchOne(html, /<meta name="description" content="([^"]*)"/, 'meta description', label);
    if (description) {
      descriptionByRoute.set(`${id}:${lang}`, description);
      if (description.length < 40 || description.length > 170) warnings.push(`${label}: description length ${description.length} (recommended 40-160)`);
      if ((id === 'home' || id === 'macos') && !description.includes(RELEASE.version)) {
        fail(`${label}: meta description does not mention current release ${RELEASE.version}`);
      }
    }

    const expectedCanonical = `${BASE_URL}${routes[lang]}`;
    const canonical = matchOne(html, /<link rel="canonical" href="([^"]+)"/, 'canonical', label);
    if (canonical && canonical !== expectedCanonical) fail(`${label}: canonical ${canonical} != ${expectedCanonical}`);
    if (canonical) canonicalByRoute.set(`${id}:${lang}`, canonical);

    const alternates = {};
    for (const m of html.matchAll(/<link rel="alternate" hreflang="([^"]+)" href="([^"]+)"/g)) {
      alternates[m[1]] = decode(m[2]);
    }
    const altZh = `${BASE_URL}${routes.zh}`;
    const altEn = `${BASE_URL}${routes.en}`;
    if (alternates['zh-CN'] !== altZh) fail(`${label}: hreflang zh-CN=${alternates['zh-CN']}, expected ${altZh}`);
    if (alternates.en !== altEn) fail(`${label}: hreflang en=${alternates.en}, expected ${altEn}`);
    if (alternates['x-default'] !== altZh) fail(`${label}: hreflang x-default=${alternates['x-default']}, expected ${altZh}`);

    if (/<script(?![^>]*\bsrc="\/assets\/site\.js")/i.test(html)) fail(`${label}: inline or unexpected script element`);
    if (/\sstyle="/i.test(html)) fail(`${label}: inline style attribute is blocked by CSP`);
    if (/\son[a-z]+\s*=\s*["']/i.test(html)) warnings.push(`${label}: inline event handler found; verify CSP`);
    if (/href="javascript:/i.test(html)) fail(`${label}: javascript: link not allowed`);

    if (id === 'home' || id === 'macos') {
      if (!html.includes(`href="${DOWNLOAD_URL}"`)) fail(`${label}: missing current DMG download link`);
      if (!html.includes(`href="${RELEASE_URL}"`)) fail(`${label}: missing current explicit release tag link`);
    }

    for (const m of html.matchAll(/(?:href|src)="([^"]+)"/g)) {
      const raw = decode(m[1]);
      if (raw.startsWith('http://') || raw.startsWith('https://')) {
        externalLinks += 1;
        if (/\/releases\/latest(?:\/|$)/.test(raw)) {
          fail(`${label}: release link must name the pre-release tag, not releases/latest: ${raw}`);
        }
        const releaseVersion = raw.match(/\/releases\/(?:tag|download)\/(v[^/#?]+)/);
        if (releaseVersion && releaseVersion[1] !== RELEASE.tag) {
          fail(`${label}: release link version ${releaseVersion[1]} does not match ${RELEASE.tag}: ${raw}`);
        }
        if (/\.dmg(\?|$)/i.test(raw) && raw !== DOWNLOAD_URL) {
          fail(`${label}: DMG link does not match website/release.json: ${raw}`);
        }
        continue;
      }
      if (raw.startsWith('mailto:') || raw.startsWith('tel:') || raw.startsWith('data:') || raw.startsWith('#')) continue;
      if (raw.startsWith('//')) {
        fail(`${label}: protocol-relative link not allowed: ${raw}`);
        continue;
      }
      const clean = raw.split('#')[0].split('?')[0];
      if (!clean) continue;
      const target = clean.startsWith('/')
        ? clean
        : path.posix.join('/' + path.posix.dirname(rel), clean);
      const resolved = target.endsWith('/')
        ? path.join(OUT, target, 'index.html')
        : path.join(OUT, target);
      linksChecked += 1;
      if (!fs.existsSync(resolved) || fs.statSync(resolved).isDirectory()) {
        fail(`${label}: broken internal link ${raw} (resolved ${path.relative(OUT, resolved)})`);
      }
    }

    if (id === 'home') {
      for (const cls of ['home-hero', 'hero-visual', 'product-shot', 'manifesto', 'bento', 'doc-entries', 'status-panel', 'cta-band']) {
        if (!html.includes(`class="${cls}`) && !html.includes(` ${cls}"`)) fail(`${label}: home page missing ${cls}`);
      }
      const figure = html.match(/<figure class="product-shot">[\s\S]*?<\/figure>/)?.[0] || '';
      // With a stale stylesheet, a fixed HTML height survives max-width scaling.
      if (/<img\b[^>]*\sheight\s*=/i.test(figure)) {
        fail(`${label}: allow the product image to derive its height from its natural ratio`);
      }
      const screenshotAlt = figure.match(/<img[^>]*\balt="([^"]*)"/)?.[1] || '';
      const screenshotCaption = figure.match(/<figcaption>([\s\S]*?)<\/figcaption>/)?.[1] || '';
      if (!screenshotAlt.includes(`v${SCREENSHOT.version}`)) {
        fail(`${label}: product screenshot alt text is not labeled v${SCREENSHOT.version}`);
      }
      if (!screenshotCaption.includes(`v${SCREENSHOT.version}`)) {
        fail(`${label}: product screenshot caption is not labeled v${SCREENSHOT.version}`);
      }
      if (SCREENSHOT.version !== RELEASE.version
        && (screenshotAlt.includes(`v${RELEASE.version}`) || screenshotCaption.includes(`v${RELEASE.version}`))) {
        fail(`${label}: product screenshot uses current release v${RELEASE.version} instead of screenshot v${SCREENSHOT.version}`);
      }
    } else {
      for (const marker of ['class="doc-shell"', 'class="docs-sidebar"', 'class="doc-sheet"', 'class="docs-toc"', 'class="breadcrumbs"', 'class="page-nav"', 'id="search-dialog"', 'data-docs-toggle', 'data-search-open']) {
        if (!html.includes(marker)) fail(`${label}: docs page missing ${marker}`);
      }
      const sidebarCurrent = (html.match(/docs-nav[\s\S]*?aria-current="page"/g) || []).length;
      if (sidebarCurrent < 1) fail(`${label}: docs sidebar missing aria-current="page"`);
      const tocHrefs = [...html.matchAll(/<ul class="toc-list">[\s\S]*?<\/ul>/g)]
        .flatMap((block) => [...block[0].matchAll(/href="#([^"]+)"/g)].map((m) => m[1]));
      const ids = new Set([...html.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]));
      const missingAnchors = [...new Set(tocHrefs)].filter((anchor) => !ids.has(anchor));
      if (!tocHrefs.length) fail(`${label}: docs TOC has no links`);
      if (missingAnchors.length) fail(`${label}: TOC anchors missing targets: ${missingAnchors.join(', ')}`);
      if (!/<(h2|h3)[^>]*>[\s\S]*?<a class="heading-anchor"/.test(html)) fail(`${label}: headings missing anchor links`);
      const pageNavLinks = (html.match(/class="page-nav-link/g) || []).length;
      if (pageNavLinks < 1) fail(`${label}: missing prev/next link`);
    }

    const tableWraps = (html.match(/<div class="table-wrap"/g) || []).length;
    const accessibleTables = (html.match(/<div class="table-wrap" role="region" aria-label="[^"]+" tabindex="0">/g) || []).length;
    if (accessibleTables !== tableWraps) {
      fail(`${label}: ${tableWraps - accessibleTables} scrollable table wrapper(s) missing role="region", aria-label, or tabindex="0"`);
    }
  }
}

for (const [id, routes] of Object.entries(ROUTES)) {
  if (canonicalByRoute.get(`${id}:zh`) !== `${BASE_URL}${routes.zh}` || canonicalByRoute.get(`${id}:en`) !== `${BASE_URL}${routes.en}`) {
    fail(`${id}: hreflang/canonical pairing incomplete`);
  }
}

const rootFile = path.join(OUT, 'index.html');
if (!fs.existsSync(rootFile)) fail('missing root index.html');
else {
  const rootHtml = fs.readFileSync(rootFile, 'utf8');
  if (!/http-equiv="refresh" content="0; url=\/zh\/"/.test(rootHtml)) fail('root index.html missing /zh/ redirect');
  if (!/name="robots" content="noindex"/.test(rootHtml)) fail('root index.html missing noindex');
}
if (!fs.existsSync(path.join(OUT, '404.html'))) fail('missing 404.html');

const sitemapFile = path.join(OUT, 'sitemap.xml');
if (!fs.existsSync(sitemapFile)) fail('missing sitemap.xml');
else {
  const sitemap = fs.readFileSync(sitemapFile, 'utf8');
  const locs = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => decode(m[1]));
  const expectedUrls = Object.keys(ROUTES).length * 2;
  if (locs.length !== expectedUrls) fail(`sitemap.xml has ${locs.length} URLs, expected ${expectedUrls}`);
  for (const [id, routes] of Object.entries(ROUTES)) {
    for (const lang of ['zh', 'en']) {
      const url = `${BASE_URL}${routes[lang]}`;
      if (!locs.includes(url)) fail(`sitemap.xml missing ${url}`);
    }
  }
  const altCount = (sitemap.match(/<xhtml:link rel="alternate"/g) || []).length;
  if (altCount !== expectedUrls * 3) fail(`sitemap.xml has ${altCount} alternate links, expected ${expectedUrls * 3}`);
}

const robotsFile = path.join(OUT, 'robots.txt');
if (!fs.existsSync(robotsFile)) fail('missing robots.txt');
else {
  const robots = fs.readFileSync(robotsFile, 'utf8');
  if (!/^User-agent: \*$/m.test(robots) || !/^Allow: \/$/m.test(robots)) fail('robots.txt must allow general crawling');
  if (!/^User-agent: OAI-SearchBot$/m.test(robots)) fail('robots.txt must explicitly allow OAI-SearchBot');
  if (!robots.includes(`Sitemap: ${BASE_URL}/sitemap.xml`)) fail('robots.txt missing sitemap URL');
}

const headersFile = path.join(OUT, '_headers');
if (!fs.existsSync(headersFile)) fail('missing _headers');
else {
  const headers = fs.readFileSync(headersFile, 'utf8');
  for (const needle of ['X-Content-Type-Options: nosniff', 'Content-Security-Policy:', "script-src 'self' https://static.cloudflareinsights.com", "style-src 'self'", "object-src 'none'", 'frame-ancestors']) {
    if (!headers.includes(needle)) fail(`_headers missing ${needle}`);
  }
}

for (const name of ['style.css', 'site.js', 'mark.svg', 'favicon.svg', 'app.png', 'search-index.json']) {
  if (!fs.existsSync(path.join(OUT, 'assets', name))) fail(`missing assets/${name}`);
}
const appPng = path.join(OUT, 'assets', 'app.png');
if (fs.existsSync(appPng) && sha256(appPng) !== SCREENSHOT.sha256) {
  fail('assets/app.png does not match website/screenshot.json sha256');
}
const favicon = fs.existsSync(path.join(OUT, 'assets', 'favicon.svg')) ? fs.readFileSync(path.join(OUT, 'assets', 'favicon.svg'), 'utf8') : '';
if (!favicon.includes('lychee') || !favicon.includes('stream')) fail('favicon.svg does not look like the lychee-ring brand icon');

const cssFile = path.join(OUT, 'assets', 'style.css');
if (fs.existsSync(cssFile)) {
  const css = fs.readFileSync(cssFile, 'utf8');
  if (/@import\s+url\(/i.test(css)) fail('style.css must not use external @import');
  if (/url\(\s*['"]?https?:/i.test(css)) fail('style.css must not load external URLs');
}

const searchFile = path.join(OUT, 'assets', 'search-index.json');
if (!fs.existsSync(searchFile)) fail('missing search-index.json');
else {
  let index = null;
  try {
    index = JSON.parse(fs.readFileSync(searchFile, 'utf8'));
  } catch (err) {
    fail(`search-index.json is not valid JSON: ${err.message}`);
  }
  if (Array.isArray(index)) {
    const expectedEntries = DOC_IDS.length * 2;
    if (index.length !== expectedEntries) fail(`search-index.json has ${index.length} entries, expected ${expectedEntries}`);
    for (const id of DOC_IDS) {
      for (const lang of ['zh', 'en']) {
        const entry = index.find((item) => item.id === id && item.lang === lang);
        if (!entry) {
          fail(`search-index.json missing ${id}:${lang}`);
          continue;
        }
        const expectedUrl = `${BASE_URL}${ROUTES[id][lang]}`;
        if (entry.url !== expectedUrl) fail(`search-index.json ${id}:${lang} url ${entry.url} != ${expectedUrl}`);
        if (entry.description !== descriptionByRoute.get(`${id}:${lang}`)) {
          fail(`search-index.json ${id}:${lang} description differs from page meta description`);
        }
        if (!entry.headings || !entry.headings.length) fail(`search-index.json ${id}:${lang} has no headings`);
        if (!entry.body || entry.body.length < 200) fail(`search-index.json ${id}:${lang} has no body text`);
        const html = htmlByRoute.get(`${id}:${lang}`) || '';
        for (const heading of entry.headings || []) {
          if (!html.includes(`id="${heading.id}"`)) fail(`search-index.json ${id}:${lang} heading #${heading.id} missing in page`);
        }
      }
    }
  } else if (index !== null) {
    fail('search-index.json must be a JSON array');
  }
}

const stateFile = path.join(OUT, 'assets', 'build-state.json');
if (!fs.existsSync(stateFile)) {
  fail('missing assets/build-state.json; run node scripts/build-site.mjs');
} else {
  let state = null;
  try {
    state = JSON.parse(fs.readFileSync(stateFile, 'utf8'));
  } catch (err) {
    fail(`assets/build-state.json is not valid JSON: ${err.message}`);
  }
  if (state) compareState(SITE.state, state);
}

for (const file of files) {
  if (file.endsWith('.html')) {
    const html = fs.readFileSync(file, 'utf8');
    const m = html.match(/<meta name="description" content="([^"]*)"/);
    if (path.basename(file) === '404.html' || file === rootFile) continue;
    if (!m) fail(`${path.relative(OUT, file)}: missing meta description`);
  }
}

for (const warning of warnings) console.warn(`WARN  ${warning}`);
for (const error of errors) console.error(`FAIL  ${error}`);
console.log(`Checked ${Object.keys(ROUTES).length * 2} localized pages, ${linksChecked} internal links, ${externalLinks} external links, docs chrome, search index, sitemap, robots, _headers.`);
if (errors.length) {
  console.error(`${errors.length} error(s), ${warnings.length} warning(s)`);
  process.exit(1);
}
console.log(`OK (${warnings.length} warning(s))`);
