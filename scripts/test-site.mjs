import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'litchi-site-test-'));
let passed = false;

try {
  fs.cpSync(path.join(ROOT, 'scripts'), path.join(temp, 'scripts'), { recursive: true });
  fs.mkdirSync(path.join(temp, 'website'), { recursive: true });
  fs.cpSync(path.join(ROOT, 'website', 'src'), path.join(temp, 'website', 'src'), { recursive: true });
  fs.copyFileSync(path.join(ROOT, 'website', 'release.json'), path.join(temp, 'website', 'release.json'));
  fs.copyFileSync(path.join(ROOT, 'website', 'screenshot.json'), path.join(temp, 'website', 'screenshot.json'));

  const releaseFile = path.join(temp, 'website', 'release.json');
  const screenshotFile = path.join(temp, 'website', 'screenshot.json');
  const originalRelease = fs.readFileSync(releaseFile, 'utf8');
  const originalScreenshot = fs.readFileSync(screenshotFile, 'utf8');
  const originalVersion = JSON.parse(originalRelease).version;
  const screenshotVersion = JSON.parse(originalScreenshot).version;
  const changedScreenshotVersion = screenshotVersion === '0.5.99' ? '0.5.98' : '0.5.99';
  const publicDir = path.join(temp, 'website', 'public');

  const run = (script) => spawnSync(process.execPath, [path.join('scripts', `${script}-site.mjs`)], {
    cwd: temp,
    encoding: 'utf8',
  });
  const output = (result) => `${result.stdout}\n${result.stderr}`.trim();
  const pass = (label) => console.log(`PASS ${label}`);
  const writeJson = (file, value) => fs.writeFileSync(file, `${JSON.stringify(value, null, 2)}\n`);
  const succeed = (label, script) => {
    const result = run(script);
    if (result.status !== 0) {
      throw new Error(`${label}: ${script} exited ${result.status}\n${output(result)}`);
    }
    pass(label);
    return result;
  };
  const rejected = (label, file, original, mutate, expected) => {
    const value = JSON.parse(original);
    mutate(value);
    writeJson(file, value);
    const result = run('build');
    if (result.status === 0 || !output(result).includes(expected)) {
      throw new Error(`${label}: expected failure containing ${JSON.stringify(expected)}\n${output(result)}`);
    }
    pass(label);
  };
  const stale = (label, file, mutate, expected) => {
    const value = JSON.parse(file === releaseFile ? originalRelease : originalScreenshot);
    mutate(value);
    writeJson(file, value);
    const result = run('check');
    if (result.status === 0 || !output(result).includes(expected)) {
      throw new Error(`${label}: expected stale-output failure containing ${JSON.stringify(expected)}\n${output(result)}`);
    }
    pass(label);
  };
  const assert = (condition, message) => {
    if (!condition) throw new Error(message);
  };

  fs.writeFileSync(releaseFile, originalRelease);
  fs.writeFileSync(screenshotFile, originalScreenshot);
  succeed('baseline build', 'build');
  succeed('baseline check', 'check');
  assert(!Object.hasOwn(JSON.parse(originalRelease), 'nextVersion'), 'current release must not invent a next version');
  pass('omitted nextVersion builds and checks successfully');

  const nextRelease = JSON.parse(originalRelease);
  nextRelease.version = '9.8.7';
  nextRelease.tag = 'v9.8.7';
  nextRelease.nextVersion = '9.8.8';
  nextRelease.macos.asset = nextRelease.macos.asset.replace(JSON.parse(originalRelease).version, '9.8.7');
  writeJson(releaseFile, nextRelease);
  succeed('9.8.7 build', 'build');
  succeed('9.8.7 check', 'check');

  for (const rel of ['zh/index.html', 'en/index.html', 'zh/macos/index.html', 'en/macos/index.html']) {
    const html = fs.readFileSync(path.join(publicDir, rel), 'utf8');
    const description = html.match(/<meta name="description" content="([^"]*)"/)?.[1] || '';
    assert(description.includes('9.8.7') && !description.includes(originalVersion), `${rel}: description was not rendered for 9.8.7`);
  }
  const searchIndex = fs.readFileSync(path.join(publicDir, 'assets', 'search-index.json'), 'utf8');
  assert(!searchIndex.includes(originalVersion), 'search-index.json retained the previous release version');
  assert(searchIndex.includes('v9.8.7'), 'search-index.json did not receive the current release version');
  for (const rel of ['zh/index.html', 'en/index.html']) {
    const html = fs.readFileSync(path.join(publicDir, rel), 'utf8');
    const figure = html.match(/<figure class="product-shot">[\s\S]*?<\/figure>/)?.[0] || '';
    const alt = figure.match(/<img[^>]*\balt="([^"]*)"/)?.[1] || '';
    const caption = figure.match(/<figcaption>([\s\S]*?)<\/figcaption>/)?.[1] || '';
    assert(alt.includes(`v${screenshotVersion}`) && !alt.includes('v9.8.7'), `${rel}: screenshot alt followed the release version`);
    assert(caption.includes(`v${screenshotVersion}`) && !caption.includes('v9.8.7'), `${rel}: screenshot caption followed the release version`);
    assert(!html.replace(/<figure class="product-shot">[\s\S]*?<\/figure>/g, '').includes(originalVersion), `${rel}: stale ${originalVersion} outside screenshot figure`);
  }
  const allHtml = [];
  const collect = (dir) => {
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) collect(full);
      else if (entry.name.endsWith('.html')) allHtml.push(full);
    }
  };
  collect(publicDir);
  for (const file of allHtml) {
    const html = fs.readFileSync(file, 'utf8').replace(/<figure class="product-shot">[\s\S]*?<\/figure>/g, '');
    assert(!html.includes(originalVersion), `${path.relative(publicDir, file)} retained ${originalVersion} outside the screenshot figure`);
  }
  pass('9.8.7 switch clears release residue and preserves the screenshot version');

  rejected(
    'rejects empty checksumAsset',
    releaseFile,
    originalRelease,
    (value) => { value.macos.checksumAsset = ''; },
    'CONFIG FAIL website/release.json: macos.checksumAsset: must be a non-empty file name without path separators',
  );
  rejected(
    'rejects traversing checksumAsset',
    releaseFile,
    originalRelease,
    (value) => { value.macos.checksumAsset = '../SHA256SUMS.txt'; },
    'CONFIG FAIL website/release.json: macos.checksumAsset: must be a non-empty file name without path separators',
  );
  rejected(
    'rejects negative string sizeBytes',
    releaseFile,
    originalRelease,
    (value) => { value.macos.sizeBytes = '-1'; },
    'CONFIG FAIL website/release.json: macos.sizeBytes must be a positive integer',
  );
  rejected(
    'rejects current version equal to nextVersion',
    releaseFile,
    originalRelease,
    (value) => { value.nextVersion = value.version; },
    'website/release.json: nextVersion must differ from version',
  );
  rejected(
    'rejects empty optional nextVersion',
    releaseFile,
    originalRelease,
    (value) => { value.nextVersion = ''; },
    'website/release.json: nextVersion: must be a SemVer string',
  );
  rejected(
    'rejects invalid publishedAt',
    releaseFile,
    originalRelease,
    (value) => { value.publishedAt = '2026-02-30'; },
    'website/release.json: publishedAt: must be a valid YYYY-MM-DD date',
  );
  rejected(
    'rejects invalid checkedAt',
    releaseFile,
    originalRelease,
    (value) => { value.checkedAt = '2026-12-32'; },
    'website/release.json: checkedAt: must be a valid YYYY-MM-DD date',
  );
  rejected(
    'rejects checkedAt before publishedAt',
    releaseFile,
    originalRelease,
    (value) => { value.checkedAt = '2026-12-28'; },
    'website/release.json: checkedAt must not precede publishedAt',
  );
  rejected(
    'rejects invalid minimumMacOS',
    releaseFile,
    originalRelease,
    (value) => { value.macos.minimumMacOS = 'latest'; },
    'website/release.json: macos.minimumMacOS must be a numeric version at least 11.0',
  );
  rejected(
    'rejects invalid architecture',
    releaseFile,
    originalRelease,
    (value) => { value.macos.arch = 'universal'; },
    'website/release.json: macos.arch must be arm64 for this Apple Silicon site',
  );

  fs.writeFileSync(releaseFile, originalRelease);
  fs.writeFileSync(screenshotFile, originalScreenshot);
  succeed('restore baseline build', 'build');
  succeed('restore baseline check', 'check');

  stale(
    'detects sha256 change without rebuild',
    releaseFile,
    (value) => { value.macos.sha256 = 'f'.repeat(64); },
    'stale build: release.sha256',
  );
  fs.writeFileSync(releaseFile, originalRelease);
  stale(
    'detects sizeBytes change without rebuild',
    releaseFile,
    (value) => { value.macos.sizeBytes += 1; },
    'stale build: release.sizeBytes',
  );
  fs.writeFileSync(releaseFile, originalRelease);
  stale(
    'detects publishedAt change without rebuild',
    releaseFile,
    (value) => { value.publishedAt = '2026-12-28'; },
    'stale build: release.publishedAt',
  );
  fs.writeFileSync(releaseFile, originalRelease);
  stale(
    'detects checkedAt change without rebuild',
    releaseFile,
    (value) => { value.checkedAt = '2026-12-31'; },
    'stale build: release.checkedAt',
  );
  fs.writeFileSync(releaseFile, originalRelease);
  stale(
    'detects screenshot version change without rebuild',
    screenshotFile,
    (value) => { value.version = changedScreenshotVersion; },
    'stale build: screenshot.version',
  );
  fs.writeFileSync(screenshotFile, originalScreenshot);
  succeed('check passes after restoring release and screenshot metadata', 'check');

  passed = true;
  console.log('OK (site counterexamples passed)');
} finally {
  if (passed) fs.rmSync(temp, { recursive: true, force: true });
  else console.error(`Kept failing temp copy: ${temp}`);
}
