import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const OUT = path.join(ROOT, 'website', 'public');
const BASE_URL = (process.env.SITE_BASE_URL || 'https://litchi-download.litchiuniverse.com').replace(/\/+$/, '');

const ROUTES = {
  home: { zh: '/zh/', en: '/en/' },
  macos: { zh: '/zh/macos/', en: '/en/macos/' },
  mcp: { zh: '/zh/mcp/', en: '/en/mcp/' },
  platforms: { zh: '/zh/platforms/', en: '/en/platforms/' },
};

const errors = [];
const warnings = [];
let linksChecked = 0;
let externalLinks = 0;
const titles = new Map();

const fail = (msg) => errors.push(msg);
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
  if (!/\.(html|css|txt|xml)$|^_headers$/.test(path.basename(file))) continue;
  const text = fs.readFileSync(file, 'utf8');
  if (text.includes('{{')) fail(`${path.relative(OUT, file)}: unresolved template placeholder`);
}

const canonicalByRoute = new Map();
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
      if (description.length < 40 || description.length > 170) warnings.push(`${label}: description length ${description.length} (recommended 40-160)`);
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

    const jsonLd = html.includes('application/ld+json');
    if (jsonLd) warnings.push(`${label}: inline JSON-LD present; verify CSP`);

    for (const m of html.matchAll(/(?:href|src)="([^"]+)"/g)) {
      const raw = decode(m[1]);
      if (raw.startsWith('http://') || raw.startsWith('https://')) {
        externalLinks += 1;
        if (/releases\/(tag|download)\/v0\.5\.1/.test(raw) || /\.dmg(\?|$)/i.test(raw)) {
          fail(`${label}: links to unpublished v0.5.1 DMG or release: ${raw}`);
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
  if (locs.length !== 8) fail(`sitemap.xml has ${locs.length} URLs, expected 8`);
  for (const [id, routes] of Object.entries(ROUTES)) {
    for (const lang of ['zh', 'en']) {
      const url = `${BASE_URL}${routes[lang]}`;
      if (!locs.includes(url)) fail(`sitemap.xml missing ${url}`);
    }
  }
  const altCount = (sitemap.match(/<xhtml:link rel="alternate"/g) || []).length;
  if (altCount !== 24) fail(`sitemap.xml has ${altCount} alternate links, expected 24`);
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
else if (!fs.readFileSync(headersFile, 'utf8').includes('X-Content-Type-Options: nosniff')) fail('_headers missing security headers');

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
console.log(`Checked ${ROUTES ? Object.keys(ROUTES).length * 2 : 0} localized pages, ${linksChecked} internal links, ${externalLinks} external links, sitemap, robots, _headers.`);
if (errors.length) {
  console.error(`${errors.length} error(s), ${warnings.length} warning(s)`);
  process.exit(1);
}
console.log(`OK (${warnings.length} warning(s))`);
