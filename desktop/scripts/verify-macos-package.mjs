#!/usr/bin/env node
// Mounts the macOS .dmg, unpacks .pkg, or accepts an already-unpacked staged
// .app, then verifies the bundled hidden WKWebView host against synthetic
// loopback media only. Never shows a window and never modifies the host's
// Applications folder.

import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DESKTOP_DIR = path.resolve(__dirname, "..");
const EXPECTED_VERSION = process.env.LITCHI_EXPECTED_VERSION || "0.5.4";
const PKG_PATH = path.resolve(
  process.argv[2] ||
    process.env.LITCHI_PKG ||
    path.join(
      DESKTOP_DIR,
      "dist-macos",
      `litchi-download-${EXPECTED_VERSION}-macos-arm64-unsigned-unnotarized.dmg`
    )
);
const INPUT_IS_APP =
  fs.existsSync(PKG_PATH) &&
  fs.statSync(PKG_PATH).isDirectory() &&
  PKG_PATH.endsWith(".app");
const INPUT_IS_DMG = PKG_PATH.endsWith(".dmg");
const HEADLESS_BIN =
  process.env.WEBVIEW_HEADLESS_BIN ||
  path.join(DESKTOP_DIR, "target", "release", "webview-headless");
const FFMPEG = (() => {
  for (const candidate of [
    process.env.FFMPEG,
    path.join(os.homedir(), ".local", "bin", "ffmpeg"),
    "ffmpeg",
  ].filter(Boolean)) {
    if (spawnSync(candidate, ["-version"], { encoding: "utf8" }).status === 0) {
      return candidate;
    }
  }
  throw new Error("ffmpeg is required to generate the synthetic clip fixture");
})();

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const sha256File = (file) => {
  const hash = crypto.createHash("sha256");
  hash.update(fs.readFileSync(file));
  return hash.digest("hex");
};
const run = (cmd, args, options = {}) =>
  spawnSync(cmd, args, { encoding: "utf8", ...options });
const firstLine = (text) =>
  String(text || "")
    .split("\n")
    .map((line) => line.trim())
    .find(Boolean) || null;

function generateClip(dir) {
  fs.mkdirSync(dir, { recursive: true });
  const clipPath = path.join(dir, "clip.mp4");
  const result = run(FFMPEG, [
    "-hide_banner",
    "-loglevel",
    "error",
    "-y",
    "-f",
    "lavfi",
    "-i",
    "testsrc=size=160x120:rate=10:duration=0.5",
    "-c:v",
    "libx264",
    "-pix_fmt",
    "yuv420p",
    "-an",
    clipPath,
  ]);
  if (result.status !== 0) {
    throw new Error(`ffmpeg synthetic clip failed: ${result.stderr}`);
  }
  const bytes = fs.readFileSync(clipPath);
  return { bytes, sha256: crypto.createHash("sha256").update(bytes).digest("hex") };
}

function startFixtureServer(clipBytes) {
  const flakyCounts = new Map();
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const urlPath = (req.url || "/").split("?")[0];
      if (/^\/flaky-[^/]+\.mp4$/.test(urlPath)) {
        const count = (flakyCounts.get(urlPath) || 0) + 1;
        flakyCounts.set(urlPath, count);
        if (count === 2) {
          res.writeHead(404, { "Content-Type": "text/plain", Connection: "close" });
          if (req.method === "GET") res.end("not found");
          else res.end();
          return;
        }
        res.writeHead(200, {
          "Content-Type": "video/mp4",
          "Content-Length": clipBytes.length,
          Connection: "close",
        });
        if (req.method === "GET") res.end(clipBytes);
        else res.end();
        return;
      }
      if (urlPath === "/clip.mp4") {
        res.writeHead(200, {
          "Content-Type": "video/mp4",
          "Content-Length": clipBytes.length,
          Connection: "close",
        });
        if (req.method === "GET") res.end(clipBytes);
        else res.end();
        return;
      }
      if (urlPath === "/slow.mp4") {
        const total = 40 * 8192;
        res.writeHead(200, {
          "Content-Type": "video/mp4",
          "Content-Length": total,
          Connection: "close",
        });
        if (req.method !== "GET") {
          res.end();
          return;
        }
        let closed = false;
        res.on("close", () => {
          closed = true;
        });
        (async () => {
          const chunk = Buffer.alloc(8192);
          for (let index = 0; index < 40; index += 1) {
            if (closed || res.destroyed) return;
            res.write(chunk);
            await sleep(100);
          }
          res.end();
        })();
        return;
      }
      res.writeHead(404, { "Content-Type": "text/plain", Connection: "close" });
      res.end("not found");
    });
    server.listen(0, "127.0.0.1", () => {
      resolve({ server, port: server.address().port });
    });
  });
}

function runHiddenHost(env, timeoutMs = 120000) {
  return new Promise((resolve, reject) => {
    const child = spawn(env.HEADLESS_BIN_PATH, [], {
      cwd: env.HOST_CWD,
      env: env.ENV,
      stdio: ["ignore", "pipe", "pipe"],
    });
    let stdout = "";
    let stderr = "";
    child.stdout.on("data", (data) => {
      stdout += data.toString();
    });
    child.stderr.on("data", (data) => {
      stderr += data.toString();
    });
    const timeout = setTimeout(() => {
      child.kill("SIGKILL");
      reject(new Error(`hidden host timed out; stderr=${stderr.slice(0, 800)}`));
    }, timeoutMs);
    child.once("error", (err) => {
      clearTimeout(timeout);
      reject(err);
    });
    child.once("exit", (code, signal) => {
      clearTimeout(timeout);
      const lines = stdout
        .split(/\r?\n/)
        .filter((line) => line.startsWith("LITCHI_WEBVIEW_RESULT "));
      if (lines.length === 0) {
        reject(
          new Error(
            `no LITCHI_WEBVIEW_RESULT (code=${code}, signal=${signal}); stdout=${stdout.slice(0, 400)} stderr=${stderr.slice(0, 800)}`
          )
        );
        return;
      }
      resolve({
        exit_code: code,
        signal,
        result: JSON.parse(lines[lines.length - 1].slice("LITCHI_WEBVIEW_RESULT ".length)),
        stderr_tail: stderr.trim().split("\n").slice(-20).join("\n"),
        stdout_extra_lines: stdout
          .split(/\r?\n/)
          .filter((line) => line && !line.startsWith("LITCHI_WEBVIEW_RESULT "))
          .slice(-10),
      });
    });
  });
}

function plistValue(plist, key) {
  const result = run("plutil", ["-extract", key, "raw", "-o", "-", plist]);
  if (result.status !== 0) return null;
  return result.stdout.trim();
}

function findApp(expandedDir) {
  const result = run("find", [expandedDir, "-type", "d", "-name", "*.app"]);
  if (result.status !== 0) throw new Error(result.stderr);
  const app = firstLine(result.stdout);
  if (!app) throw new Error("no .app found in expanded package payload");
  return app;
}

function minosOf(binary) {
  const result = run("otool", ["-l", binary]);
  const match = String(result.stdout || "").match(/LC_BUILD_VERSION[\s\S]*?\bminos\s+([0-9.]+)/);
  return match ? match[1] : null;
}

function collectManifests(root) {
  const manifests = [];
  const walk = (dir) => {
    if (!fs.existsSync(dir)) return;
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) walk(full);
      else if (entry.name === "manifest.json") manifests.push(full);
    }
  };
  walk(root);
  return manifests;
}

function processesMentioning(fragment) {
  const result = run("ps", ["-axo", "pid=,command="]);
  return String(result.stdout || "")
    .split("\n")
    .map((line) => line.trim())
    .filter((line) => line && line.includes(fragment));
}

async function main() {
  if (!fs.existsSync(PKG_PATH)) throw new Error(`missing package: ${PKG_PATH}`);
  if (!fs.existsSync(HEADLESS_BIN)) {
    throw new Error(`missing hidden test host: ${HEADLESS_BIN}`);
  }
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "litchi-pkg-verify-"));
  let fixture = null;
  let mountDir = null;
  try {
    let unpackedApp;
    if (INPUT_IS_APP) {
      unpackedApp = PKG_PATH;
    } else if (INPUT_IS_DMG) {
      mountDir = path.join(tmp, "mnt");
      fs.mkdirSync(mountDir, { recursive: true });
      const attach = run("hdiutil", [
        "attach",
        "-nobrowse",
        "-readonly",
        "-mountpoint",
        mountDir,
        PKG_PATH,
      ]);
      if (attach.status !== 0) {
        throw new Error(`hdiutil attach failed: ${attach.stderr || attach.stdout}`);
      }
      unpackedApp = path.join(mountDir, "litchi-download.app");
      if (!fs.existsSync(unpackedApp)) {
        throw new Error("no litchi-download.app found at DMG root");
      }
    } else {
      const expanded = path.join(tmp, "expanded");
      const expand = run("pkgutil", ["--expand-full", PKG_PATH, expanded]);
      if (expand.status !== 0) {
        throw new Error(`pkgutil expand failed: ${expand.stderr || expand.stdout}`);
      }
      unpackedApp = findApp(expanded);
    }
    const contents = path.join(unpackedApp, "Contents");
    const plist = path.join(contents, "Info.plist");
    const appBinary = path.join(contents, "MacOS", "litchi-desktop");
    const resources = path.join(contents, "Resources");
    const pkgSignature =
      INPUT_IS_APP || INPUT_IS_DMG
        ? { stdout: "media-only input; no pkg signature checked\n", stderr: "" }
        : run("pkgutil", ["--check-signature", PKG_PATH]);
    const codesignVerify = run("codesign", ["--verify", "--deep", "--strict", "--verbose=2", unpackedApp]);
    const codesignInfo = run("codesign", ["-dv", "--verbose=4", unpackedApp]);
    const gatekeeper = run("spctl", ["--assess", "--type", "execute", "--verbose=4", unpackedApp]);

    const bundle = {
      version: plistValue(plist, "CFBundleShortVersionString"),
      build: plistValue(plist, "CFBundleVersion"),
      bundle_id: plistValue(plist, "CFBundleIdentifier"),
      min_system: plistValue(plist, "LSMinimumSystemVersion"),
      executable: firstLine(run("file", [appBinary]).stdout),
      arch: firstLine(run("lipo", ["-archs", appBinary]).stdout),
      minos: minosOf(appBinary),
      bundled_layout: {
        python: fs.existsSync(path.join(resources, "python", "bin", "python3")),
        core: fs.existsSync(path.join(resources, "core", "src", "litchi_download", "__main__.py")),
        contracts: fs.existsSync(path.join(resources, "contracts", "openapi.json")),
        yt_dlp: fs.existsSync(path.join(resources, "site-packages", "yt_dlp", "__init__.py")),
        licenses: fs.readdirSync(path.join(resources, "licenses")).sort(),
        ffmpeg_bundled: ["ffmpeg", "ffprobe"].some((name) =>
          ["python", "core", "site-packages"].some((dir) =>
            fs.existsSync(path.join(resources, dir, name))
          )
        ),
      },
      signature_status: {
        pkg_check_signature: String(`${pkgSignature.stdout}${pkgSignature.stderr}`)
          .split("\n")
          .map((line) => line.trim())
          .filter((line) => /Status:|Package /.test(line)),
        codesign_verify_exit: codesignVerify.status,
        codesign_verify: firstLine(`${codesignVerify.stdout}${codesignVerify.stderr}`),
        codesign_dv: String(codesignInfo.stderr || codesignInfo.stdout)
          .split("\n")
          .filter((line) => /Signature=|Authority=|TeamIdentifier=|Identifier=|Format=|Info\.plist=/.test(line))
          .map((line) => line.trim()),
        gatekeeper_exit: gatekeeper.status,
        gatekeeper: String(`${gatekeeper.stdout}${gatekeeper.stderr}`)
          .split("\n")
          .map((line) => line.trim())
          .filter(Boolean),
      },
    };

    // The production binary's visible window is never launched here; copy the
    // hidden test host into the unpacked app so it finds the bundled Resources
    // via the same Contents/MacOS -> Contents/Resources layout.
    const runApp = path.join(tmp, "run", "litchi-download.app");
    fs.mkdirSync(path.dirname(runApp), { recursive: true });
    const copy = run("ditto", [unpackedApp, runApp]);
    if (copy.status !== 0) throw new Error(`ditto copy failed: ${copy.stderr}`);
    const headlessInBundle = path.join(runApp, "Contents", "MacOS", "webview-headless");
    fs.copyFileSync(HEADLESS_BIN, headlessInBundle);
    fs.chmodSync(headlessInBundle, 0o755);

    const clip = generateClip(path.join(tmp, "fixture"));
    fixture = await startFixtureServer(clip.bytes);
    const home = path.join(tmp, "home");
    const temp = path.join(tmp, "tmp");
    const downloads = path.join(tmp, "downloads");
    const state = path.join(tmp, "state");
    const prepareDirs = () => {
      for (const dir of [home, temp, downloads, state]) {
        fs.rmSync(dir, { recursive: true, force: true });
      }
      fs.mkdirSync(home, { recursive: true });
      fs.mkdirSync(temp, { recursive: true });
      fs.mkdirSync(downloads, { recursive: true });
      fs.mkdirSync(state, { mode: 0o700 });
      fs.chmodSync(state, 0o700);
    };
    const cleanupLingering = () => {
      const lines = processesMentioning(tmp);
      for (const line of lines) {
        const pid = Number(line.split(/\s+/)[0]);
        if (pid > 1) {
          try {
            process.kill(pid, "SIGTERM");
          } catch {
            // process already exited
          }
        }
      }
      return lines;
    };
    const childEnv = {
      PATH: "/usr/bin:/bin",
      HOME: home,
      TMPDIR: temp,
      LANG: "en_US.UTF-8",
      LITCHI_HEADLESS_MODE: "full",
      LITCHI_HEADLESS_FIXTURE_URL: `http://127.0.0.1:${fixture.port}`,
      LITCHI_DOWNLOAD_OUTPUT_DIR: downloads,
      LITCHI_DOWNLOAD_STATE_DIR: state,
    };
    const hostRuns = [];
    let hostRun = null;
    for (let attempt = 1; attempt <= 2; attempt += 1) {
      prepareDirs();
      hostRun = await runHiddenHost({
        ENV: childEnv,
        HOST_CWD: tmp,
        HEADLESS_BIN_PATH: headlessInBundle,
      });
      hostRuns.push(hostRun);
      await sleep(300);
      if (hostRun.result && hostRun.result.ok === true) break;
      cleanupLingering();
      if (attempt < 2) await sleep(1000);
    }
    const lingering = cleanupLingering();

    const manifests = collectManifests(downloads).map((file) => {
      const manifest = JSON.parse(fs.readFileSync(file, "utf8"));
      const entries = (manifest.files || []).map((entry) => {
        const mediaPath = path.join(path.dirname(file), entry.path);
        return {
          path: entry.path,
          sizeBytes: entry.sizeBytes,
          sha256: entry.sha256,
          exists: fs.existsSync(mediaPath),
          actual_sha256: fs.existsSync(mediaPath) ? sha256File(mediaPath) : null,
        };
      });
      return {
        file,
        title: manifest.source?.title,
        platform: manifest.source?.platform,
        engine: manifest.engine,
        ffmpeg: manifest.ffmpeg,
        entries,
      };
    });
    const clipManifest = manifests.find((manifest) => manifest.title === "clip");
    const manifestOk =
      !!clipManifest &&
      clipManifest.engine?.name === "yt-dlp" &&
      clipManifest.engine?.version === "2026.12.12" &&
      clipManifest.entries.length === 1 &&
      clipManifest.entries[0].sha256 === clip.sha256 &&
      clipManifest.entries[0].sizeBytes === clip.bytes.length &&
      clipManifest.entries[0].exists &&
      clipManifest.entries[0].actual_sha256 === clip.sha256;
    const result = hostRun.result;
    const checks = {
      unpacked_ok: true,
      bundle_version: bundle.version === EXPECTED_VERSION,
      bundle_arch_arm64: bundle.arch === "arm64",
      hidden_host_ok: result.ok === true,
      health_ready: result.mode === "full" && !!result.ready_probe,
      resolve_clip: result.resolve?.title === "clip",
      download_completed:
        result.download?.badge === "已完成" &&
        String(result.download?.text || "").includes("已保存 1 个文件"),
      cancel_and_errors: result.cancel?.state?.done === true && !!result.errors?.resolve_failed,
      manifest_sha256_matches_synthetic_clip: manifestOk,
      ffmpeg_not_bundled_and_not_required_for_single_file: bundle.bundled_layout.ffmpeg_bundled === false,
      core_process_cleaned_up: lingering.length === 0,
    };
    const summary = {
      ok: Object.values(checks).every(Boolean),
      package: INPUT_IS_APP
        ? { path: PKG_PATH, kind: "staged-app", size_bytes: null, sha256: null }
        : {
            path: PKG_PATH,
            kind: INPUT_IS_DMG ? "dmg" : "pkg",
            size_bytes: fs.statSync(PKG_PATH).size,
            sha256: sha256File(PKG_PATH),
          },
      checks,
      bundle,
      hidden_launch: {
        method:
          "hidden native WKWebView test host copied into unpacked app (same shell crate/resources layout); no show/focus; PATH=/usr/bin:/bin; bundled Python/yt-dlp only",
        visible_window_shown: false,
        production_binary_visible_launch: "NOT RUN (would show a visible window)",
        exit_code: hostRun.exit_code,
        signal: hostRun.signal,
        startup_ms: result.startup_ms,
        download_ms: result.download?.elapsedMs,
        cancel_dom_ms: result.cancel?.click_to_canceled_dom_ms,
        ipc_health_samples: result.ipc_health_roundtrip?.n,
        resolve_options: result.resolve?.options?.map((option) => option.value) || [],
        download_summary: result.download?.text || null,
        core_health_in_ui: result.ready_probe?.pill || null,
        error: result.error || null,
        last_probe: result.last_probe || null,
        elapsed_ms: result.elapsed_ms || null,
        child_stderr_tail: hostRun.stderr_tail || null,
        child_stdout_extra_lines: hostRun.stdout_extra_lines || [],
        attempts: hostRuns.length,
        attempts_detail: hostRuns.map((run, index) => ({
          attempt: index + 1,
          exit_code: run.exit_code,
          signal: run.signal,
          error: run.result?.error || null,
          last_probe: run.result?.last_probe || null,
          elapsed_ms: run.result?.elapsed_ms || null,
          child_stderr_tail: run.stderr_tail || null,
        })),
      },
      manifests,
      synthetic_clip: { sha256: clip.sha256, size_bytes: clip.bytes.length },
      lingering_processes: lingering,
      notes: [
        "Synthetic clip.mp4/slow.mp4 are generated locally by ffmpeg for verification only; no third-party media was downloaded.",
        "The production litchi-desktop window is not shown in this check; the hidden host exercises the same AppState bundled-core launch and UI IPC.",
        "bundle signature and Gatekeeper status are recorded, not bypassed; unsigned/unnotarized status is an explicit preview label.",
      ],
    };
    console.log(JSON.stringify(summary, null, 2));
    if (!summary.ok) process.exitCode = 1;
  } finally {
    if (fixture) await new Promise((resolve) => fixture.server.close(resolve));
    if (mountDir) run("hdiutil", ["detach", mountDir]);
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

main().catch((error) => {
  console.error(String(error && error.stack ? error.stack : error));
  process.exit(1);
});
