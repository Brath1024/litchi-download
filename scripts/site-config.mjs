import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

const VERSION_PATTERN = /^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/;
const DATE_PATTERN = /^\d{4}-\d{2}-\d{2}$/;
const SHA256_PATTERN = /^[0-9a-f]{64}$/;

function readJson(file, label) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (error) {
    throw new Error(`website/${label}: must contain valid JSON (${error.message})`);
  }
}

function requireObject(value, label) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error(`website/${label}: must be a JSON object`);
  }
}

function requireVersion(value, label) {
  if (typeof value !== 'string' || !VERSION_PATTERN.test(value)) {
    throw new Error(`website/${label}: must be a SemVer string such as 0.5.3`);
  }
}

function isValidDate(value) {
  if (typeof value !== 'string' || !DATE_PATTERN.test(value)) return false;
  const [year, month, day] = value.split('-').map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year
    && date.getUTCMonth() === month - 1
    && date.getUTCDate() === day;
}

function requireDate(value, label) {
  if (!isValidDate(value)) {
    throw new Error(`website/${label}: must be a valid YYYY-MM-DD date`);
  }
}

function requireFileName(value, label) {
  if (typeof value !== 'string'
    || !value
    || value !== value.trim()
    || /[\/\\\0]/.test(value)
    || value === '.'
    || value === '..') {
    throw new Error(`website/${label}: must be a non-empty file name without path separators`);
  }
}

function sha256File(file) {
  return crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
}

export function loadSiteData(root) {
  const release = readJson(path.join(root, 'website', 'release.json'), 'release.json');
  requireObject(release, 'release.json');
  requireVersion(release.version, 'release.json: version');
  if (release.tag !== `v${release.version}`) {
    throw new Error('website/release.json: tag must match v{version}');
  }
  if (release.nextVersion !== undefined) requireVersion(release.nextVersion, 'release.json: nextVersion');
  if (release.nextVersion === release.version) {
    throw new Error('website/release.json: nextVersion must differ from version');
  }
  requireDate(release.publishedAt, 'release.json: publishedAt');
  requireDate(release.checkedAt, 'release.json: checkedAt');
  if (release.checkedAt < release.publishedAt) {
    throw new Error('website/release.json: checkedAt must not precede publishedAt');
  }
  requireObject(release.macos, 'release.json: macos');
  requireFileName(release.macos.asset, 'release.json: macos.asset');
  requireFileName(release.macos.checksumAsset, 'release.json: macos.checksumAsset');
  if (!release.macos.asset.includes(release.version) || !release.macos.asset.endsWith('.dmg')) {
    throw new Error('website/release.json: macos.asset must name the current version and end in .dmg');
  }
  if (!/^[0-9a-f]{64}$/.test(release.macos.sha256)) {
    throw new Error('website/release.json: macos.sha256 must be 64 lowercase hex characters');
  }
  if (!Number.isSafeInteger(release.macos.sizeBytes) || release.macos.sizeBytes <= 0) {
    throw new Error('website/release.json: macos.sizeBytes must be a positive integer');
  }
  if (typeof release.macos.minimumMacOS !== 'string'
    || !/^\d+\.\d+$/.test(release.macos.minimumMacOS)
    || Number(release.macos.minimumMacOS) < 11) {
    throw new Error('website/release.json: macos.minimumMacOS must be a numeric version at least 11.0');
  }
  if (release.macos.arch !== 'arm64') {
    throw new Error('website/release.json: macos.arch must be arm64 for this Apple Silicon site');
  }

  const screenshot = readJson(path.join(root, 'website', 'screenshot.json'), 'screenshot.json');
  requireObject(screenshot, 'screenshot.json');
  requireVersion(screenshot.version, 'screenshot.json: version');
  requireDate(screenshot.capturedAt, 'screenshot.json: capturedAt');
  if (!SHA256_PATTERN.test(screenshot.sha256)) {
    throw new Error('website/screenshot.json: sha256 must be 64 lowercase hex characters');
  }
  const screenshotFile = path.join(root, 'website', 'src', 'assets', 'app.png');
  if (!fs.existsSync(screenshotFile) || sha256File(screenshotFile) !== screenshot.sha256) {
    throw new Error('website/screenshot.json: sha256 does not match website/src/assets/app.png');
  }

  const state = {
    release: {
      version: release.version,
      tag: release.tag,
      publishedAt: release.publishedAt,
      checkedAt: release.checkedAt,
      nextVersion: release.nextVersion ?? null,
      asset: release.macos.asset,
      checksumAsset: release.macos.checksumAsset,
      sizeBytes: release.macos.sizeBytes,
      sha256: release.macos.sha256,
      minimumMacOS: release.macos.minimumMacOS,
      arch: release.macos.arch,
    },
    screenshot: {
      version: screenshot.version,
      capturedAt: screenshot.capturedAt,
      sha256: screenshot.sha256,
    },
  };

  return { release, screenshot, state };
}

export function siteTokens(site, repoUrl) {
  const { release, screenshot } = site;
  return {
    release_version: release.version,
    release_tag: release.tag,
    release_url: `${repoUrl}/releases/tag/${release.tag}`,
    download_url: `${repoUrl}/releases/download/${release.tag}/${release.macos.asset}`,
    checksum_url: `${repoUrl}/releases/download/${release.tag}/${release.macos.checksumAsset}`,
    release_asset: release.macos.asset,
    release_sha256: release.macos.sha256,
    release_size_bytes: release.macos.sizeBytes.toLocaleString('en-US'),
    macos_min: release.macos.minimumMacOS,
    macos_arch: release.macos.arch,
    publish_date: release.publishedAt,
    checked_date: release.checkedAt,
    next_version: release.nextVersion ?? '',
    screenshot_version: screenshot.version,
  };
}

export function applySiteTokens(value, site, repoUrl) {
  let text = value;
  for (const [key, replacement] of Object.entries(siteTokens(site, repoUrl))) {
    text = text.replaceAll(`{{${key}}}`, replacement);
  }
  return text;
}

export function sha256(file) {
  return sha256File(file);
}
