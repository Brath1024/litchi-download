#!/usr/bin/env node
// Runs the hidden-window native Tauri WebView host against the real Python core
// and a local synthetic-media fixture server. No window is shown or focused.

import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import readline from "node:readline";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DESKTOP_DIR = path.resolve(__dirname, "..");
const REPO_ROOT = path.resolve(DESKTOP_DIR, "..");
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "litchi-webview-headless-"));
const BIN =
  process.env.WEBVIEW_HEADLESS_BIN ||
  path.join(DESKTOP_DIR, "target", "debug", "webview-headless");
const CORE_PYTHON =
  process.env.LITCHI_CORE_PYTHON ||
  path.join(REPO_ROOT, "core", ".venv", "bin", "python");
const FFMPEG = (() => {
  const candidates = [
    process.env.FFMPEG,
    path.join(os.homedir(), ".local", "bin", "ffmpeg"),
    "ffmpeg",
  ].filter(Boolean);
  for (const candidate of candidates) {
    const result = spawnSync(candidate, ["-version"], { encoding: "utf8" });
    if (result.status === 0) return candidate;
  }
  throw new Error("ffmpeg is required to generate the synthetic clip fixture");
})();

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const percentile = (sorted, pct) => {
  if (sorted.length === 0) return null;
  return sorted[Math.round((sorted.length - 1) * pct)];
};
const stats = (samples) => {
  const sorted = [...samples].sort((a, b) => a - b);
  return {
    n: samples.length,
    samples_ms: samples,
    min_ms: sorted[0] ?? null,
    p50_ms: percentile(sorted, 0.5),
    p95_ms: percentile(sorted, 0.95),
    max_ms: sorted[sorted.length - 1] ?? null,
  };
};

function generateClip() {
  const clipPath = path.join(TMP, "clip.mp4");
  const result = spawnSync(
    FFMPEG,
    [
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
    ],
    { encoding: "utf8" }
  );
  if (result.status !== 0) {
    throw new Error(`ffmpeg synthetic clip failed: ${result.stderr}`);
  }
  return fs.readFileSync(clipPath);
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

function startCore(token) {
  return new Promise((resolve, reject) => {
    const outDir = path.join(TMP, "downloads");
    const stateDir = path.join(TMP, "state");
    fs.mkdirSync(outDir, { recursive: true });
    fs.mkdirSync(stateDir, { recursive: true });
    const env = { ...process.env };
    env.PYTHONPATH = path.join(REPO_ROOT, "core", "src");
    env.LITCHI_REST_TOKEN = token;
    env.LITCHI_DOWNLOAD_STATE_DIR = stateDir;
    delete env.LITCHI_AIHOT_BASE_URL;
    delete env.LITCHI_AIHOT_INGEST_TOKEN;
    const child = spawn(
      CORE_PYTHON,
      [
        "-m",
        "litchi_download",
        "serve",
        "--enable",
        "--allow-network",
        "--port",
        "0",
        "--output-dir",
        outDir,
      ],
      { cwd: REPO_ROOT, env, stdio: ["ignore", "pipe", "pipe"] }
    );
    let stderr = "";
    child.stderr.on("data", (data) => {
      stderr += data.toString();
    });
    const timer = setTimeout(() => {
      child.kill("SIGKILL");
      reject(new Error(`core server did not start; stderr=${stderr.slice(0, 500)}`));
    }, 15000);
    const lines = readline.createInterface({ input: child.stdout });
    lines.on("line", (line) => {
      try {
        const ready = JSON.parse(line);
        if (ready.event === "ready") {
          clearTimeout(timer);
          resolve({ child, port: ready.port, outputDir: outDir, stderr: () => stderr });
        }
      } catch {
        // ignore non-JSON banner
      }
    });
    child.once("exit", (code) => {
      clearTimeout(timer);
      reject(new Error(`core server exited early (${code}); stderr=${stderr.slice(0, 500)}`));
    });
  });
}

function runHost(env, mode) {
  return new Promise((resolve, reject) => {
    const started = Date.now();
    const child = spawn(BIN, [], {
      cwd: DESKTOP_DIR,
      env: { ...env, LITCHI_HEADLESS_MODE: mode },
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
      reject(new Error(`webview host timed out in ${mode} mode; stderr=${stderr.slice(0, 800)}`));
    }, 100000);
    child.once("exit", (code) => {
      clearTimeout(timeout);
      const wallMs = Date.now() - started;
      const marker = stdout
        .split(/\r?\n/)
        .filter((line) => line.startsWith("LITCHI_WEBVIEW_RESULT "));
      if (marker.length === 0) {
        reject(
          new Error(
            `no LITCHI_WEBVIEW_RESULT in ${mode} mode (exit=${code}); stdout=${stdout.slice(0, 400)} stderr=${stderr.slice(0, 500)}`
          )
        );
        return;
      }
      const result = JSON.parse(marker[marker.length - 1].slice("LITCHI_WEBVIEW_RESULT ".length));
      resolve({
        exit_code: code,
        wall_ms: wallMs,
        result,
        stderr_tail: stderr.trim().split("\n").slice(-3).join("\n"),
      });
    });
    child.once("error", reject);
  });
}

async function main() {
  for (const file of [BIN, CORE_PYTHON]) {
    if (!fs.existsSync(file)) throw new Error(`missing required file: ${file}`);
  }
  if (!fs.existsSync(path.join(DESKTOP_DIR, "ui", "dist", "index.html"))) {
    throw new Error("ui/dist missing; run desktop/scripts/build-ui.sh first");
  }
  const clipBytes = generateClip();
  const fixture = await startFixtureServer(clipBytes);
  const token = crypto.randomBytes(32).toString("hex");
  const core = await startCore(token);
  let coreExited = false;
  core.child.once("exit", () => {
    coreExited = true;
  });
  try {
    const env = {
      ...process.env,
      LITCHI_REST_TOKEN: token,
      LITCHI_DESKTOP_CORE_URL: `http://127.0.0.1:${core.port}`,
      LITCHI_HEADLESS_FIXTURE_URL: `http://127.0.0.1:${fixture.port}`,
    };
    delete env.LITCHI_AIHOT_BASE_URL;
    delete env.LITCHI_AIHOT_INGEST_TOKEN;

    const startupRuns = [];
    for (let index = 0; index < 3; index += 1) {
      const run = await runHost(env, "startup");
      if (!run.result.ok) throw new Error(`startup probe failed: ${JSON.stringify(run.result)}`);
      startupRuns.push({
        startup_ms: run.result.startup_ms,
        wall_ms: run.wall_ms,
        rss_ready_kb: run.result.rss_ready_kb,
        probe: run.result.probe,
      });
    }
    const fullRunCount = Math.min(
      20,
      Math.max(1, Number(process.env.LITCHI_WEBVIEW_FULL_RUNS || 3))
    );
    const fullRuns = [];
    for (let index = 0; index < fullRunCount; index += 1) {
      const run = await runHost(env, "full");
      if (!run.result.ok) {
        throw new Error(
          `full hidden-webview verification failed (run ${index + 1}): ${JSON.stringify(run.result)} stderr=${run.stderr_tail}`
        );
      }
      fullRuns.push({ wall_ms: run.wall_ms, result: run.result });
    }
    const flatten = (arrays) => arrays.flatMap((items) => items);
    const results = fullRuns.map((run) => run.result);
    const cancelSamples = results
      .map((result) => result.cancel.click_to_canceled_dom_ms)
      .filter((value) => typeof value === "number");
    const cancelCoreSamples = results
      .map((result) => result.cancel.breakdown?.click_to_core_terminal_ms)
      .filter((value) => typeof value === "number");
    const cancelIpcSamples = results
      .map((result) => result.cancel.breakdown?.ipc?.duration_ms)
      .filter((value) => typeof value === "number");
    const cancelHostCacheSamples = results
      .map((result) => result.cancel.breakdown?.core_terminal_to_host_cache_ms)
      .filter((value) => typeof value === "number");
    const cancelHostToDomSamples = results
      .map((result) => result.cancel.breakdown?.host_cache_to_dom_ms)
      .filter((value) => typeof value === "number");
    const cancelIpcResultStatuses = results
      .map((result) => result.cancel.breakdown?.ipc?.result_status)
      .filter((value) => typeof value === "string");
    const progressIntervals = flatten(
      results.map((result) => result.progress.intervals.samples || [])
    );
    const ipcSamples = flatten(
      results.map((result) => result.ipc_health_roundtrip.samples || [])
    );
    const pagingSamples = flatten(
      results.map((result) => (result.paging || []).map((item) => item.elapsed_ms))
    );
    const syncScrollSamples = flatten(
      results.map((result) => result.sync_scroll_render.samples || [])
    );
    const hiddenTimerSamples = flatten(
      results.map((result) =>
        result.paging_hidden_timer_delay
          ? [
              result.paging_hidden_timer_delay.start_ms,
              result.paging_hidden_timer_delay.end_ms,
            ]
          : []
      )
    );
    const rafFrames = results.map((result) => result.paging_raf?.frames ?? 0);
    const summary = {
      ok: true,
      host: {
        binary: path.relative(REPO_ROOT, BIN),
        mode: "Tauri 2 hidden window (visible:false, focus:false, activationPolicy=Accessory)",
        native_webview: "macOS WKWebView (real Tauri IPC, no show/focus)",
        core_health: `python loopback REST on 127.0.0.1:${core.port}`,
        fixture: `loopback http://127.0.0.1:${fixture.port} synthetic clip.mp4 + slow.mp4`,
        full_runs: fullRunCount,
      },
      startup: {
        runs: startupRuns,
        startup_ms: stats(startupRuns.map((run) => run.startup_ms)),
        wall_ms: stats(startupRuns.map((run) => run.wall_ms)),
        rss_ready_kb: startupRuns.map((run) => run.rss_ready_kb),
        full_run_startup_ms: stats(results.map((result) => result.startup_ms)),
      },
      aggregates: {
        full_wall_ms: stats(fullRuns.map((run) => run.wall_ms)),
        download_complete_ms: stats(results.map((result) => result.download.elapsedMs)),
        progress_refresh_intervals_ms: stats(progressIntervals),
        cancel_click_to_dom_ms: stats(cancelSamples),
        cancel_click_to_core_terminal_ms: stats(cancelCoreSamples),
        cancel_ipc_duration_ms: stats(cancelIpcSamples),
        cancel_core_to_host_cache_ms: stats(cancelHostCacheSamples),
        cancel_host_cache_to_dom_ms: stats(cancelHostToDomSamples),
        cancel_ipc_result_statuses: cancelIpcResultStatuses,
        ipc_health_roundtrip_ms: stats(ipcSamples),
        paging_load_ms: stats(pagingSamples),
        sync_scroll_render_ms: stats(syncScrollSamples),
        paging_hidden_timer0_ms: stats(hiddenTimerSamples),
        rss_ready_kb: stats(results.map((result) => result.rss_kb.ready)),
        rss_after_10k_kb: stats(results.map((result) => result.rss_kb.after_10k)),
        rss_end_kb: stats(results.map((result) => result.rss_kb.end)),
        paging_raf_frames: rafFrames,
        paging_raf_available: rafFrames.some((frames) => frames > 0),
      },
      full_runs: fullRuns,
      notes: [
        "All timings are short-run local samples on this machine with a hidden WKWebView; they are not the full ARCHITECTURE §5.4 acceptance metrics.",
        "RSS is for the app process only (ps rss); macOS WebKit WebContent XPC process memory is not included.",
        "requestAnimationFrame is suspended by WebKit for the hidden view (paging_raf_frames=0), so real frame time is NOT measured; sync_scroll_render_ms is only the synchronous scroll handler + DOM rebuild cost on cached pages.",
        "Hidden WKWebView can still exhibit timer throttling/latency differences vs a foreground window; cancel/refresh/paging numbers must be read with that limitation.",
        "4-hour/50,000-event stability and long-run idle memory/CPU remain unverified.",
        "No visible window was shown.",
      ],
    };
    console.log(JSON.stringify(summary, null, 3));
  } finally {
    if (!coreExited) {
      core.child.kill("SIGTERM");
      await sleep(300);
      if (!coreExited) core.child.kill("SIGKILL");
    }
    await new Promise((resolve) => fixture.server.close(resolve));
    fs.rmSync(TMP, { recursive: true, force: true });
  }
}

main().catch((error) => {
  console.error(String(error && error.stack ? error.stack : error));
  try {
    fs.rmSync(TMP, { recursive: true, force: true });
  } catch {
    // ignore cleanup failure
  }
  process.exit(1);
});
