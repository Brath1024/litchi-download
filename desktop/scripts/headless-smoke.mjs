#!/usr/bin/env node
// Headless Chrome smoke test for the built Rust/WASM page with a mocked Tauri bridge.
// Uses only Node built-ins; no visible window is opened.

import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DESKTOP_DIR = path.resolve(__dirname, "..");
const DIST_DIR = path.join(DESKTOP_DIR, "ui", "dist");
const CHROME =
  process.env.CHROME_BIN ||
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const CSP =
  "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' ipc: http://ipc.localhost; object-src 'none'; base-uri 'none'; frame-ancestors 'none'";

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function fail(message) {
  throw new Error(`ASSERTION FAILED: ${message}`);
}

function assert(condition, message) {
  if (!condition) fail(message);
}

function startStaticServer() {
  return new Promise((resolve) => {
    const server = http.createServer((req, res) => {
      const urlPath = (req.url || "/").split("?")[0];
      const relative = urlPath === "/" ? "index.html" : urlPath.replace(/^\/+/, "");
      const file = path.join(DIST_DIR, relative);
      if (!file.startsWith(DIST_DIR) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
        res.writeHead(404, { "Content-Type": "text/plain" });
        res.end("not found");
        return;
      }
      const ext = path.extname(file);
      const types = {
        ".html": "text/html; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".wasm": "application/wasm",
      };
      res.writeHead(200, {
        "Content-Type": types[ext] || "application/octet-stream",
        "Cache-Control": "no-store",
        "Content-Security-Policy": CSP,
      });
      fs.createReadStream(file).pipe(res);
    });
    server.listen(0, "127.0.0.1", () => {
      resolve({ server, port: server.address().port });
    });
  });
}

const MOCK_BRIDGE = String.raw`
(() => {
  const iso = () => new Date().toISOString();
  const pad = (i) => String(i).padStart(5, "0");
  const makeTask = (i, status = "queued", progress = 0, extra = {}) => {
    const id = extra.id || "job-" + pad(i);
    return {
      id,
      kind: "download",
      status,
      progress,
      error: extra.error ?? null,
      createdAt: iso(),
      updatedAt: iso(),
      payload: {
        url: extra.url || "http://127.0.0.1:8000/clip-" + i + ".mp4",
        outputDir: "/tmp/litchi/job-" + pad(i),
        formatSelector: extra.formatSelector || "bestvideo*+bestaudio/best",
        ...(extra.manifest ? { manifest: extra.manifest } : {}),
      },
    };
  };
  const state = {
    jobs: [],
    total: 0,
    revision: 0,
    failQueue: false,
    failResolve: false,
    failSubmit: false,
    revealError: null,
    openError: null,
    resolveError: null,
    pickCookieFile: "/tmp/cookies.txt",
    nextId: 1,
    calls: [],
  };
  const clone = (v) => JSON.parse(JSON.stringify(v));
  const setJobs = (jobs) => {
    state.jobs = jobs;
    state.total = jobs.length;
    state.revision += 1;
  };
  const addJob = (job) => {
    state.jobs.unshift(job);
    state.total = state.jobs.length;
    state.revision += 1;
  };
  const updateJob = (id, changes) => {
    const job = state.jobs.find((j) => j.id === id);
    if (!job) return null;
    Object.assign(job, changes);
    job.updatedAt = iso();
    state.revision += 1;
    return job;
  };
  const mock = {
    state,
    makeTask,
    setJobs,
    addJob,
    updateJob,
    setQueue(n) {
      const statuses = ["queued", "running", "succeeded", "failed", "canceled"];
      const jobs = [];
      for (let i = 0; i < n; i += 1) {
        const status = statuses[i % statuses.length];
        const progress = status === "succeeded" ? 1 : status === "running" ? 0.5 : 0;
        jobs.push(
          makeTask(i, status, progress, {
            error: status === "failed" ? "fixture failure" : undefined,
          })
        );
      }
      setJobs(jobs);
    },
    resolveFixture(url) {
      const result = {
        schemaVersion: "1.0",
        platform: "generic",
        extractor: "Generic",
        id: "clip",
        title: "Synthetic Clip",
        url,
        originalUrl: url,
        uploader: "fixture",
        durationSeconds: 12,
        uploadDate: null,
        thumbnailUrl: null,
        isLive: false,
        formats: [
          {
            formatId: "137",
            mediaUrl: "https://example.test/clip.mp4?sig=a%2Bb&part=1&part=2",
            ext: "mp4",
            width: 1920,
            height: 1080,
            fps: 30,
            videoCodec: "avc1",
            audioCodec: "none",
            hasVideo: true,
            hasAudio: false,
            filesizeBytes: 1048576,
            bitrateKbps: 1200.5,
            protocol: "https",
            watermark: false,
          },
          {
            formatId: "140",
            mediaUrl: "https://example.test/audio.m4a",
            ext: "m4a",
            width: null,
            height: null,
            fps: null,
            videoCodec: "none",
            audioCodec: "mp4a",
            hasVideo: false,
            hasAudio: true,
            filesizeBytes: 131072,
            bitrateKbps: 128,
            protocol: "https",
          },
        ],
        subtitles: [],
        fetchedAt: iso(),
        engine: { name: "yt-dlp", version: "2026.12.12" },
      };
      if (String(url).includes("douyin.com")) {
        result.platform = "douyin";
        result.extractor = "DouyinPublicSSR";
        result.title = "抖音测试视频";
        result.formats = [{ ...result.formats[0], mediaUrl: "https://example.test/douyin.mp4" }];
      }
      return result;
    },
  };
  window.__mock = mock;
  window.__TAURI_INTERNALS__ = {
    invoke: async (cmd, args = {}) => {
        state.calls.push({ cmd, args: clone(args) });
        if (cmd === "export_resources") {
          if (state.failExport) throw { message: "导出失败，请重试" };
          return "fixture." + args.format;
        }
        if (cmd === "core_health") {
          return { status: "ok", name: "litchi-download", version: "0.5.4", stage: "P5-aihot-push" };
        }
        if (cmd === "resolve_link") {
          await new Promise((r) => setTimeout(r, args.url.endsWith("/delayed") ? 180 : 5));
          if (state.resolveError) {
            throw state.resolveError;
          }
          if (state.failResolve || String(args.url).includes("fail")) {
            throw { code: "resolve_failed", message: "fixture resolve failure" };
          }
          const result = mock.resolveFixture(args.url);
          if (args.url.includes("/batch/")) {
            result.formats[0].mediaUrl = args.url + "?part=a%2Bb";
            result.formats[0].watermark = args.url.endsWith("/marked");
          }
          return result;
        }
        if (cmd === "pick_cookie_file") {
          return state.pickCookieFile;
        }
        if (cmd === "submit_download") {
          if (state.failSubmit) throw { code: "network_error", message: "fixture submit failure" };
          const job = makeTask(state.nextId, "queued", 0, {
            url: args.url,
            formatSelector: args.format || "bestvideo*+bestaudio/best",
          });
          state.nextId += 1;
          addJob(job);
          return clone(job);
        }
        if (cmd === "cancel_job") {
          const job = updateJob(args.jobId, { status: "canceled", progress: 0.1 });
          if (!job) throw { code: "not_found", message: "job not found" };
          return clone(job);
        }
        if (cmd === "reveal_download") {
          if (state.revealError) throw state.revealError;
          const job = state.jobs.find((item) => item.id === args.jobId);
          if (!job) throw { code: "not_found", message: "未找到该下载任务，请刷新下载队列后重试。" };
          return null;
        }
        if (cmd === "open_douyin_video") {
          if (state.openError) throw state.openError;
          return null;
        }
        if (cmd === "queue_page") {
          if (state.failQueue) throw { code: "core_unavailable", message: "fixture queue failure" };
          const offset = args.offset;
          const limit = args.limit;
          return {
            offset,
            limit,
            total: state.total,
            items: clone(state.jobs.slice(offset, offset + limit)),
            revision: state.revision,
          };
        }
        throw { code: "bridge_error", message: "unknown command " + cmd };
    },
  };
})();
`;

async function connectChrome() {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "litchi-desktop-headless-"));
  const child = spawn(
    CHROME,
    [
      "--headless=new",
      "--disable-gpu",
      "--no-first-run",
      "--no-default-browser-check",
      "--disable-background-networking",
      "--disable-extensions",
      "--disable-sync",
      "--window-size=1100,900",
      "--remote-debugging-port=0",
      `--user-data-dir=${profile}`,
      "about:blank",
    ],
    { stdio: ["ignore", "ignore", "pipe"] }
  );
  let stderr = "";
  child.stderr.on("data", (chunk) => {
    stderr += chunk.toString();
  });
  const portFile = path.join(profile, "DevToolsActivePort");
  let port = null;
  for (let i = 0; i < 200; i += 1) {
    if (fs.existsSync(portFile)) {
      const lines = fs.readFileSync(portFile, "utf8").trim().split("\n");
      if (lines[0]) {
        port = Number(lines[0]);
        break;
      }
    }
    if (child.exitCode !== null) break;
    await sleep(50);
  }
  if (!port) {
    child.kill("SIGKILL");
    throw new Error(`Chrome headless did not start: ${stderr.slice(0, 500)}`);
  }
  let target = null;
  for (let i = 0; i < 100; i += 1) {
    try {
      const response = await fetch(`http://127.0.0.1:${port}/json/list`);
      const list = await response.json();
      target = list.find((item) => item.type === "page");
      if (target) break;
    } catch {
      // retry
    }
    await sleep(50);
  }
  if (!target) {
    child.kill("SIGKILL");
    throw new Error("no Chrome page target found");
  }
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener("open", resolve, { once: true });
    ws.addEventListener("error", reject, { once: true });
  });
  let nextId = 0;
  const pending = new Map();
  ws.addEventListener("message", (event) => {
    const message = JSON.parse(event.data);
    if (message.id && pending.has(message.id)) {
      const { resolve, reject } = pending.get(message.id);
      pending.delete(message.id);
      if (message.error) reject(new Error(message.error.message));
      else resolve(message.result);
    }
  });
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const id = ++nextId;
      pending.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });
  return {
    send,
    close: async () => {
      try {
        ws.close();
      } catch {
        // ignore
      }
      child.kill("SIGTERM");
      await new Promise((resolve) => {
        if (child.exitCode !== null) return resolve();
        const timer = setTimeout(() => {
          child.kill("SIGKILL");
          resolve();
        }, 1500);
        child.once("exit", () => {
          clearTimeout(timer);
          resolve();
        });
      });
      fs.rmSync(profile, { recursive: true, force: true });
    },
  };
}

async function main() {
  if (!fs.existsSync(path.join(DIST_DIR, "index.html")) || !fs.existsSync(path.join(DIST_DIR, "app_bg.wasm"))) {
    throw new Error(`UI dist missing at ${DIST_DIR}; run scripts/build-ui.sh first`);
  }
  if (!fs.existsSync(CHROME)) {
    throw new Error(`Chrome binary not found: ${CHROME}`);
  }
  const { server, port: staticPort } = await startStaticServer();
  const cdp = await connectChrome();
  const results = {};
  try {
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await cdp.send("Page.addScriptToEvaluateOnNewDocument", { source: MOCK_BRIDGE });
    const evaluate = async (expression) => {
      const response = await cdp.send("Runtime.evaluate", {
        expression,
        awaitPromise: true,
        returnByValue: true,
      });
      if (response.exceptionDetails) {
        const description =
          response.exceptionDetails.exception?.description ||
          response.exceptionDetails.text ||
          "evaluate failed";
        throw new Error(description);
      }
      return response.result?.value;
    };
    const waitFor = async (expression, label, timeout = 6000) => {
      const start = Date.now();
      while (Date.now() - start < timeout) {
        if (await evaluate(expression)) return Date.now() - start;
        await sleep(30);
      }
      throw new Error(`timed out waiting for ${label}: ${expression}`);
    };

    await cdp.send("Page.navigate", { url: `http://127.0.0.1:${staticPort}/index.html` });
    await waitFor(`document.readyState === "complete" && !!window.__TAURI_INTERNALS__`, "page load");
    await waitFor(
      `document.getElementById("core-pill").textContent.includes("核心已连接 · v0.5.4")`,
      "health pill"
    );
    results.initial = await evaluate(`({
      pill: document.getElementById("core-pill").textContent,
      detail: document.getElementById("core-detail").textContent,
      queueEmptyVisible: !document.getElementById("queue-empty").hidden,
      queueScrollHidden: document.getElementById("queue-scroll").hidden,
      resolveEmptyVisible: !document.getElementById("resolve-empty").hidden,
      collectionVisible: !document.getElementById("collection").hidden,
      noAssetsText: document.getElementById("no-assets").textContent,
      metaHidden: document.getElementById("meta-card").hidden,
      cookieDefault: document.getElementById("cookie-browser-select").value,
      cookieOptions: Array.from(document.getElementById("cookie-browser-select").options).map(o => o.value),
      cookieFileLabel: document.getElementById("cookie-file-label").textContent,
      cookieClearHidden: document.getElementById("cookie-file-clear-btn").hidden
    })`);
    assert(results.initial.queueEmptyVisible, "queue empty state not visible");
    assert(results.initial.queueScrollHidden, "queue scroll should be hidden when empty");
    assert(results.initial.resolveEmptyVisible, "resolve empty state not visible");
    assert(results.initial.collectionVisible && results.initial.noAssetsText.includes("暂无采集内容"), "collection panel should be visible before first collection");
    assert(results.initial.metaHidden, "meta card should start hidden");
    assert(results.initial.cookieDefault === "", "cookie source must default to anonymous");
    for (const browser of ["chrome", "safari", "edge", "firefox"]) {
      assert(results.initial.cookieOptions.includes(browser), `missing cookie browser option: ${browser}`);
    }
    assert(results.initial.cookieFileLabel === "未选择文件", "cookie file label should start empty");
    assert(results.initial.cookieClearHidden, "cookie clear button should start hidden");

    // Empty input error state.
    await evaluate(`(() => {
      const input = document.getElementById("url-input");
      input.value = "   ";
      document.getElementById("resolve-form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      return true;
    })()`);
    await waitFor(
      `!document.getElementById("resolve-error").hidden && document.getElementById("resolve-error").textContent.includes("链接格式无效")`,
      "empty input error"
    );
    results.emptyInputError = await evaluate(`document.getElementById("resolve-error").textContent`);
    assert(await evaluate(`document.getElementById("resolve-empty").hidden`), "empty state should hide on error");

    // Invalid scheme error state.
    await evaluate(`(() => {
      document.getElementById("url-input").value = "ftp://example.com/a.mp4";
      document.getElementById("resolve-form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      return true;
    })()`);
    await waitFor(
      `document.getElementById("resolve-error").textContent.includes("链接格式无效")`,
      "invalid scheme error"
    );

    // Core resolve failure error state.
    await evaluate(`(() => {
      document.getElementById("url-input").value = "http://127.0.0.1:8000/fail.mp4";
      document.getElementById("resolve-form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      return true;
    })()`);
    await waitFor(
      `!document.getElementById("resolve-error").hidden && document.getElementById("resolve-error").textContent.includes("解析失败")`,
      "resolve failure error"
    );
    assert(await evaluate(`document.getElementById("meta-card").hidden`), "meta card must stay hidden on resolve error");

    // Cookie-required error maps to actionable Chinese prompt, not generic download_failed.
    await evaluate(`window.__mock.state.resolveError = {
      code: "cookies_required",
      message: "该链接需要本机浏览器的新鲜 Cookie 才能解析或下载。请在「Cookie 来源」中显式选择本机浏览器或 cookie 文件后重试。"
    }; true`);
    await evaluate(`(() => {
      document.getElementById("url-input").value = "http://127.0.0.1:8000/clip.mp4?cookie-required";
      document.getElementById("resolve-form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      return true;
    })()`);
    await waitFor(
      `!document.getElementById("resolve-error").hidden && document.getElementById("resolve-error").textContent.includes("显式选择")`,
      "cookie required error"
    );
    results.cookieError = await evaluate(`document.getElementById("resolve-error").textContent`);
    assert(results.cookieError.includes("显式选择"), "cookie required error must include actionable guidance");
    assert(await evaluate(`document.getElementById("meta-card").hidden`), "meta card must stay hidden on cookie error");
    await evaluate(`window.__mock.state.resolveError = null; true`);

    // Explicit browser source is only forwarded on user resolve requests.
    const callsBeforeBrowser = await evaluate(`window.__mock.state.calls.filter(c => c.cmd === "resolve_link").length`);
    await evaluate(`(() => {
      const browser = document.getElementById("cookie-browser-select");
      browser.value = "chrome";
      browser.dispatchEvent(new Event("change", { bubbles: true }));
      document.getElementById("url-input").value = "http://127.0.0.1:8000/clip.mp4?browser-source";
      document.getElementById("resolve-form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      return true;
    })()`);
    await waitFor(`!document.getElementById("meta-card").hidden`, "browser cookie resolve");
    const browserCall = await evaluate(`window.__mock.state.calls.filter(c => c.cmd === "resolve_link")[${callsBeforeBrowser}]?.args || null`);
    assert(browserCall && browserCall.cookiesFromBrowser === "chrome", "browser cookie source not forwarded");
    assert(!("cookiesFile" in browserCall), "unexpected cookie file arg");
    const anonymousCalls = await evaluate(`window.__mock.state.calls.filter(c => c.cmd === "resolve_link").slice(0, ${callsBeforeBrowser})`);
    assert(
      anonymousCalls.every((call) => !("cookiesFromBrowser" in call.args) && !("cookiesFile" in call.args)),
      "anonymous calls leaked cookie args before selection"
    );
    await evaluate(`(() => {
      const browser = document.getElementById("cookie-browser-select");
      browser.value = "";
      browser.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    })()`);

    // User-selected cookie file is shown by basename only and never printed in full.
    await evaluate(`document.getElementById("cookie-file-btn").click(); true`);
    await waitFor(
      `document.getElementById("cookie-file-label").textContent.includes("已选文件：cookies.txt") && !document.getElementById("cookie-file-clear-btn").hidden`,
      "cookie file picker label"
    );
    results.cookieFileLabel = await evaluate(`document.getElementById("cookie-file-label").textContent`);
    const callsBeforeFile = await evaluate(`window.__mock.state.calls.filter(c => c.cmd === "resolve_link").length`);
    await evaluate(`(() => {
      document.getElementById("url-input").value = "http://127.0.0.1:8000/clip.mp4?file-source";
      document.getElementById("resolve-form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      return true;
    })()`);
    await waitFor(`!document.getElementById("meta-card").hidden`, "file cookie resolve");
    const fileCall = await evaluate(`window.__mock.state.calls.filter(c => c.cmd === "resolve_link")[${callsBeforeFile}]?.args || null`);
    assert(fileCall && fileCall.cookiesFile === "/tmp/cookies.txt", "cookie file source not forwarded");
    assert(!("cookiesFromBrowser" in fileCall), "unexpected browser arg");
    assert(!(await evaluate(`document.body.innerText.includes("/tmp/cookies.txt")`)), "full cookie path must not be rendered");
    await evaluate(`document.getElementById("cookie-file-clear-btn").click(); true`);
    await waitFor(
      `document.getElementById("cookie-file-label").textContent === "未选择文件" && document.getElementById("cookie-file-clear-btn").hidden`,
      "cookie file clear"
    );
    await evaluate(`document.getElementById("cookie-file-btn").click(); true`);
    await waitFor(
      `document.getElementById("cookie-file-label").textContent.includes("已选文件：cookies.txt")`,
      "cookie file re-picked"
    );
    await evaluate(`(() => {
      const browser = document.getElementById("cookie-browser-select");
      browser.value = "safari";
      browser.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    })()`);
    await waitFor(
      `document.getElementById("cookie-file-label").textContent === "未选择文件" && document.getElementById("cookie-file-clear-btn").hidden`,
      "browser selection clears cookie file"
    );
    await evaluate(`(() => {
      const browser = document.getElementById("cookie-browser-select");
      browser.value = "";
      browser.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    })()`);

    // Successful resolve + format selection + submit.
    await evaluate(`(() => {
      document.getElementById("url-input").value = "http://127.0.0.1:8000/clip.mp4";
      document.getElementById("resolve-form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      return true;
    })()`);
    await waitFor(`!document.getElementById("meta-card").hidden`, "meta card");
    results.meta = await evaluate(`({
      title: document.getElementById("meta-title").textContent,
      meta: document.getElementById("meta-meta").textContent,
      options: Array.from(document.getElementById("format-select").options).map(o => ({ value: o.value, text: o.textContent })),
      errorHidden: document.getElementById("resolve-error").hidden,
      resolveEmptyHidden: document.getElementById("resolve-empty").hidden
    })`);
    assert(results.meta.title === "Synthetic Clip", "metadata title mismatch");
    assert(results.meta.options.length === 3, "expected default + 2 formats");
    assert(results.meta.options[1].value === "137" && results.meta.options[1].text.includes("1920x1080"), "format 137 label mismatch");
    assert(results.meta.options[1].text.includes("1.0 MB"), "format size label mismatch");
    assert(results.meta.options[1].text.includes("无水印候选"), "format watermark=false label missing");
    results.collection = await evaluate(`(async () => {
      const sources = document.querySelector("#sources");
      const change = index => {
        sources.selectedIndex = index;
        sources.dispatchEvent(new Event("change"));
      };
      change(1);
      const previous = document.querySelector("#resources input").value;
      change(0);
      const copied = [];
      Object.defineProperty(navigator, "clipboard", { configurable: true, value: {
        writeText: async text => { copied.push(text); }
      }});
      document.querySelector("#resources .media button").click();
      await Promise.resolve();
      const duplicate = document.querySelector("#resources .media").cloneNode(true);
      document.querySelector("#resources").append(duplicate);
      document.querySelector("#copy-media").click();
      await Promise.resolve();
      duplicate.remove();
      const feedback = document.querySelector("#copy-status").textContent;
      navigator.clipboard.writeText = async () => { throw new Error("denied"); };
      document.execCommand = () => false;
      document.querySelector("#copy-media").click();
      await Promise.resolve();
      const manual = document.querySelector("#copy-manual");
      const fallback = !manual.hidden && manual.value === copied[1] && manual.selectionEnd === manual.value.length;
      delete navigator.clipboard;
      delete document.execCommand;
      return { count: sources.length, previous, copied, feedback, fallback };
    })()`);
    const collection = results.collection;
    assert(collection.count === 3 && collection.previous.endsWith("?file-source"), "session sources lost");
    assert(collection.copied[0] === "https://example.test/clip.mp4?sig=a%2Bb&part=1&part=2", "raw media URL changed");
    assert(collection.copied[1] === collection.copied[0] + "\nhttps://example.test/audio.m4a", "batch copy mismatch");
    assert(collection.feedback.includes("已复制 2") && collection.fallback, "clipboard feedback or fallback failed");
    await evaluate(`(() => {
      const select = document.getElementById("format-select");
      select.value = "140";
      const browser = document.getElementById("cookie-browser-select");
      browser.value = "chrome";
      browser.dispatchEvent(new Event("change", { bubbles: true }));
      document.getElementById("download-btn").click();
      return true;
    })()`);
    await waitFor(
      `!document.getElementById("download-status").hidden && document.getElementById("download-status").textContent.includes("已加入下载队列")`,
      "submit status"
    );
    await waitFor(`document.getElementById("queue-count").textContent === "1"`, "queue count 1");
    await waitFor(`document.querySelectorAll("#queue-rows .queue-row").length === 1`, "one queue row");
    results.submit = await evaluate(`(() => {
      const call = window.__mock.state.calls.find(c => c.cmd === "submit_download");
      return { args: call.args, badge: document.querySelector(".badge").textContent, statusText: document.getElementById("download-status").textContent };
    })()`);
    assert(results.submit.args.format === "140", "selected format was not forwarded");
    assert(results.submit.args.cookiesFromBrowser === "chrome", "browser cookie source not forwarded on download");
    assert(!("cookiesFile" in results.submit.args), "unexpected cookie file arg on download");
    assert(results.submit.badge === "排队中", "expected queued badge");
    assert(!results.submit.args.url.includes("fail"), "unexpected url");
    await evaluate(`(() => {
      const browser = document.getElementById("cookie-browser-select");
      browser.value = "";
      browser.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    })()`);

    // Progress refresh + cancel.
    await evaluate(`window.__mock.updateJob("job-00001", { status: "running", progress: 0.42 }); true`);
    await waitFor(`document.querySelector(".badge").textContent === "下载中"`, "running badge");
    await waitFor(`document.querySelector(".row-percent").textContent === "42%"`, "progress 42%");
    await evaluate(`window.__heldCancel = document.querySelector(".cancel-btn");
      window.__heldCancel.dispatchEvent(new Event("pointerdown", { bubbles: true })); true`);
    await evaluate(`window.__mock.updateJob("job-00001", { status: "running", progress: 0.5 }); true`);
    await sleep(450);
    assert(
      (await evaluate(`document.querySelector(".cancel-btn") === window.__heldCancel`)) === true,
      "pointerdown should pause queue DOM rebuild"
    );
    await evaluate(`window.dispatchEvent(new Event("pointerup")); true`);
    await waitFor(`document.querySelector(".row-percent").textContent === "50%"`, "progress resumes after pointerup");
    results.pointerHoldPreservedCancel = true;
    const cancelStart = Date.now();
    await evaluate(`document.querySelector(".cancel-btn").click(); true`);
    await waitFor(
      `window.__mock.state.calls.some(c => c.cmd === "cancel_job" && c.args.jobId === "job-00001")`,
      "cancel_job call"
    );
    await waitFor(`document.querySelector(".badge").textContent === "已取消"`, "canceled badge");
    results.cancelFeedbackMs = Date.now() - cancelStart;
    assert((await evaluate(`document.querySelectorAll(".cancel-btn").length`)) === 0, "cancel button should disappear");

    // Failed and succeeded terminal states.
    await evaluate(`(() => {
      const okJob = window.__mock.makeTask(90, "succeeded", 1, {
        manifest: {
          schemaVersion: "1.0", taskId: "job-00090", status: "succeeded",
          source: { title: "Done Clip", platform: "generic", durationSeconds: 1 },
          outputDir: "/tmp/litchi/job-00090",
          files: [{ path: "clip.mp4", kind: "media", sizeBytes: 123, sha256: "0".repeat(64) }],
          engine: { name: "yt-dlp", version: "2026.12.12" },
          ffmpeg: { available: true, version: "4.4", mergeRequested: false, mergeOutputFormat: "mp4" },
          createdAt: new Date().toISOString()
        }
      });
      const failedJob = window.__mock.makeTask(91, "failed", 0.2, {
        error: "media_unavailable: 目标内容不存在、已删除或当前不可访问（HTTP 404）。请检查链接是否仍能在浏览器打开。"
      });
      window.__mock.addJob(okJob);
      window.__mock.addJob(failedJob);
      return true;
    })()`);
    await waitFor(`document.getElementById("queue-count").textContent === "3"`, "queue count 3");
    await waitFor(`document.querySelectorAll("#queue-rows .queue-row").length === 3`, "three rows");
    results.terminalStates = await evaluate(`Array.from(document.querySelectorAll("#queue-rows .queue-row")).map(row => ({
      text: row.textContent,
      badge: row.querySelector(".badge")?.textContent,
      error: row.querySelector(".row-sub.error-text")?.textContent || null
    }))`);
    assert(
      results.terminalStates.some((r) => r.badge === "失败" && r.error.includes("目标内容不存在") && !r.error.includes("HTTP Error")),
      "failed state not rendered as actionable Chinese"
    );
    assert(
      results.terminalStates.some((r) => r.badge === "已完成" && r.text.includes("已保存 1 个文件 · /tmp/litchi/job-00090") && r.text.includes("在访达中显示")),
      "succeeded manifest state not rendered"
    );
    assert(
      results.terminalStates.some((r) => r.badge === "失败" && r.text.includes("重试下载")),
      "failed row missing retry button"
    );

    // Reveal in Finder and retry failed download without re-resolving.
    await evaluate(`Array.from(document.querySelectorAll("#queue-rows .queue-row")).find(r => r.querySelector(".badge")?.textContent === "已完成").querySelector(".reveal-btn").click(); true`);
    await waitFor(
      `window.__mock.state.calls.some(c => c.cmd === "reveal_download" && c.args.jobId === "job-00090")`,
      "reveal_download call"
    );
    await waitFor(
      `document.getElementById("download-status").textContent.includes("已在访达中显示保存位置")`,
      "reveal notice"
    );
    await evaluate(`Array.from(document.querySelectorAll("#queue-rows .queue-row")).find(r => r.querySelector(".badge")?.textContent === "失败").querySelector(".retry-btn").click(); true`);
    await waitFor(`document.getElementById("queue-count").textContent === "4"`, "retry queue count 4");
    const retryCall = await evaluate(`window.__mock.state.calls.filter(c => c.cmd === "submit_download").slice(-1)[0]`);
    assert(retryCall.args.url === "http://127.0.0.1:8000/clip-91.mp4", "retry did not reuse failed job URL");
    assert(retryCall.args.format === "bestvideo*+bestaudio/best", "retry did not reuse failed job format");
    assert(!("cookiesFromBrowser" in retryCall.args), "anonymous retry leaked cookie source");
    await waitFor(
      `document.getElementById("download-status").textContent.includes("已重新加入下载队列")`,
      "retry notice"
    );

    // Negative: reveal error must survive successful queue polls.
    await evaluate(`window.__mock.state.revealError = { code: "output_missing", message: "下载文件或保存位置已不存在，可能已被移动或删除。" }; true`);
    const revealPollBefore = await evaluate(`window.__mock.state.calls.filter(c => c.cmd === "queue_page").length`);
    await evaluate(`Array.from(document.querySelectorAll("#queue-rows .queue-row")).find(r => r.querySelector(".badge")?.textContent === "已完成").querySelector(".reveal-btn").click(); true`);
    await waitFor(
      `!document.getElementById("queue-error").hidden && document.getElementById("queue-error").textContent.includes("保存位置已不存在")`,
      "reveal action error"
    );
    await waitFor(
      `window.__mock.state.calls.filter(c => c.cmd === "queue_page").length >= ${revealPollBefore + 2}`,
      "queue poll after reveal error",
      3000
    );
    results.revealErrorPersisted = await evaluate(`({
      hidden: document.getElementById("queue-error").hidden,
      text: document.getElementById("queue-error").textContent
    })`);
    assert(
      !results.revealErrorPersisted.hidden && results.revealErrorPersisted.text.includes("保存位置已不存在"),
      "reveal error was cleared by queue polling"
    );
    await evaluate(`window.__mock.state.revealError = null; true`);
    await evaluate(`Array.from(document.querySelectorAll("#queue-rows .queue-row")).find(r => r.querySelector(".badge")?.textContent === "已完成").querySelector(".reveal-btn").click(); true`);
    await waitFor(
      `document.getElementById("download-status").textContent.includes("已在访达中显示保存位置") && document.getElementById("queue-error").hidden`,
      "reveal recovery"
    );

    // Negative: retry submit error must survive successful queue polls.
    await evaluate(`window.__mock.state.failSubmit = true; true`);
    const retryPollBefore = await evaluate(`window.__mock.state.calls.filter(c => c.cmd === "queue_page").length`);
    await evaluate(`Array.from(document.querySelectorAll("#queue-rows .queue-row")).find(r => r.querySelector(".badge")?.textContent === "失败").querySelector(".retry-btn").click(); true`);
    await waitFor(
      `!document.getElementById("queue-error").hidden && document.getElementById("queue-error").textContent.includes("网络连接失败")`,
      "retry action error"
    );
    await waitFor(
      `window.__mock.state.calls.filter(c => c.cmd === "queue_page").length >= ${retryPollBefore + 2}`,
      "queue poll after retry error",
      3000
    );
    results.retryErrorPersisted = await evaluate(`({
      hidden: document.getElementById("queue-error").hidden,
      text: document.getElementById("queue-error").textContent,
      retryText: Array.from(document.querySelectorAll("#queue-rows .queue-row")).find(r => r.querySelector(".badge")?.textContent === "失败")?.querySelector(".retry-btn")?.textContent || null
    })`);
    assert(
      !results.retryErrorPersisted.hidden &&
        results.retryErrorPersisted.text.includes("网络连接失败") &&
        results.retryErrorPersisted.retryText === "重试下载",
      "retry error was cleared by queue polling"
    );
    await evaluate(`window.__mock.state.failSubmit = false; true`);
    await evaluate(`Array.from(document.querySelectorAll("#queue-rows .queue-row")).find(r => r.querySelector(".badge")?.textContent === "失败").querySelector(".retry-btn").click(); true`);
    await waitFor(
      `document.getElementById("queue-count").textContent === "5" && document.getElementById("queue-error").hidden && document.getElementById("download-status").textContent.includes("已重新加入下载队列")`,
      "retry recovery"
    );

    // Queue fetch error state and recovery.
    await evaluate(`window.__mock.state.failQueue = true; true`);
    await waitFor(
      `!document.getElementById("queue-error").hidden && document.getElementById("queue-error").textContent.includes("无法连接到本机核心服务")`,
      "queue error state"
    );
    results.queueError = await evaluate(`document.getElementById("queue-error").textContent`);
    await evaluate(`window.__mock.state.failQueue = false; true`);
    await waitFor(`document.getElementById("queue-error").hidden`, "queue error recovery");

    // 10k-row virtual list: only viewport rows exist in DOM and paging remains bounded.
    await evaluate(`window.__mock.setQueue(10000); true`);
    await waitFor(`document.getElementById("queue-count").textContent === "10000"`, "10k queue total", 8000);
    await waitFor(`document.querySelectorAll("#queue-rows .queue-row:not(.placeholder)").length > 0`, "10k first page loaded");
    const topState = await evaluate(`({
      domRows: document.querySelectorAll("#queue-rows .queue-row").length,
      spacerHeight: document.getElementById("queue-spacer").style.height,
      firstIndex: Number(document.querySelector("#queue-rows .queue-row")?.dataset.index || -1)
    })`);
    results.virtualTop = topState;
    assert(topState.domRows <= 17, `too many DOM rows at top: ${topState.domRows}`);
    assert(topState.spacerHeight === "640000px", `unexpected spacer height: ${topState.spacerHeight}`);

    const scrollResult = await evaluate(`(async () => {
      const scroll = document.getElementById("queue-scroll");
      const start = performance.now();
      scroll.scrollTop = 5000 * 64;
      scroll.dispatchEvent(new Event("scroll"));
      const deadline = start + 4000;
      while (performance.now() < deadline) {
        const first = document.querySelector("#queue-rows .queue-row:not(.placeholder)");
        if (first && Number(first.dataset.index) >= 4990) {
          break;
        }
        await new Promise(r => setTimeout(r, 10));
      }
      const rows = Array.from(document.querySelectorAll("#queue-rows .queue-row"));
      const calls = window.__mock.state.calls.filter(c => c.cmd === "queue_page");
      return {
        elapsedMs: performance.now() - start,
        domRows: rows.length,
        firstIndex: Number(rows[0]?.dataset.index || -1),
        lastIndex: Number(rows[rows.length - 1]?.dataset.index || -1),
        placeholders: document.querySelectorAll("#queue-rows .placeholder").length,
        queuePageCalls: calls.length,
        lastQueuePageOffset: calls.length ? calls[calls.length - 1].args.offset : null
      };
    })()`);
    results.virtualScroll = scrollResult;
    assert(scrollResult.domRows <= 17, `too many DOM rows after scroll: ${scrollResult.domRows}`);
    assert(scrollResult.firstIndex >= 4990 && scrollResult.firstIndex <= 5000, `unexpected first index: ${scrollResult.firstIndex}`);
    assert(scrollResult.lastIndex < 5040, `unexpected last index: ${scrollResult.lastIndex}`);
    assert(scrollResult.placeholders === 0, "visible rows still loading");
    assert(await evaluate(`(() => {
      document.querySelector("#clear-sources").click();
      return !document.querySelector("#collection").hidden && !document.querySelector("#sources").length
        && document.querySelector("#no-assets").textContent.includes("暂无采集内容")
        && !document.querySelector("#resources input") && !document.querySelector("#copy-manual").value;
    })()`), "clear retained collected URLs");
    results.batch = await evaluate(`(async () => {
      const get = id => document.getElementById(id);
      const input = get("url-input");
      const start = get("resolve-btn");
      const done = async () => {
        const deadline = performance.now() + 4000;
        while (start.disabled && performance.now() < deadline) await new Promise(resolve => setTimeout(resolve, 10));
        if (start.disabled) throw new Error("batch did not settle");
      };
      const base = "https://example.test/batch/";
      const calls = () => window.__mock.state.calls.filter(call => call.cmd === "resolve_link").length;
      const before = calls();
      input.value = ["分享 " + base + "one 打开", base + "one", base + "fail", base + "marked"].join("\\n");
      input.dispatchEvent(new KeyboardEvent("keydown", {key: "Enter", metaKey: true}));
      get("resolve-form").dispatchEvent(new Event("submit", {cancelable: true}));
      await done();
      const count = calls() - before;
      const remaining = input.value;
      const summary = get("batch-summary").textContent;
      const copied = [];
      Object.defineProperty(navigator, "clipboard", {configurable: true, value: {
        writeText: async text => { copied.push(text); }
      }});
      get("copy-clean").click();
      get("copy-session").click();
      await Promise.resolve();
      delete navigator.clipboard;
      get("resolve-retry-btn").click();
      await done();
      const retried = calls() - before - count;
      input.value = [base + "delayed", base + "two", base + "three"].join("\\n");
      start.click();
      get("stop-batch").click();
      await done();
      const earlyStop = calls() === before + 4 && input.value.split("\\n").length === 3;
      start.click();
      const deadline = performance.now() + 2000;
      while (calls() < before + 5 && performance.now() < deadline) await new Promise(resolve => setTimeout(resolve, 5));
      get("stop-batch").click();
      await done();
      const stopped = get("batch-summary").textContent;
      const kept = input.value;
      const afterStop = calls() - before;
      get("sources").selectedIndex = 1;
      get("sources").dispatchEvent(new Event("change"));
      start.click();
      await done();
      const resumed = get("sources").length;
      const allCalls = calls();
      input.value = Array.from({length:31}, (_, index) => base + index).join("\\n");
      start.click();
      const limited = calls() === allCalls && get("resolve-error").textContent.includes("30");
      return {count, remaining, summary, copied, retried, earlyStop, stopped, kept, afterStop, resumed, limited};
    })()`);
    const batch = results.batch;
    assert(batch.count === 3 && batch.remaining.endsWith("/batch/fail") && batch.summary.includes("成功 2 · 失败 1"), "batch dedup/partial failure");
    assert(batch.copied[0] === "https://example.test/batch/one?part=a%2Bb", "wrong watermark filter");
    assert(batch.copied[1].split("\n").length === 3 && batch.copied[1].includes("/marked?"), "session copy lost formats or repeated audio");
    assert(batch.earlyStop, "stopping before dispatch lost a source or sent a request");
    assert(batch.retried === 1 && batch.afterStop === 5 && batch.stopped.includes("未处理 2"), "retry or stop sent unexpected requests");
    assert(batch.kept === "https://example.test/batch/two\nhttps://example.test/batch/three" && batch.resumed === 5, "resume lost pending items");
    assert(batch.limited, "oversized batch was not rejected before dispatch");
    results.library = await evaluate(`(async () => {
      const get = id => document.getElementById(id);
      const set = (id, value) => {
        get(id).value = value;
        get(id).dispatchEvent(new Event("input"));
      };
      const count = () => get("asset-rows").rows.length;
      const privateByDefault = localStorage.length === 0;
      get("keep-history").click();
      const saved = JSON.parse(localStorage.getItem(localStorage.key(0)));
      set("asset-type", "音频");
      const audio = count();
      set("asset-mark", "无水印候选");
      const empty = count() === 0 && get("export-csv").disabled && get("copy-filtered").disabled;
      set("asset-type", "视频");
      const clean = count();
      set("asset-search", "/batch/one");
      get("asset-rows").querySelector(".annotate").click();
      const save = get("annotation-form").querySelector('[type="submit"]');
      get("tags").value = "1,2,3,4,5,6,7,8,9";
      save.click();
      const bounded = !get("annotation-error").hidden && get("annotation").open;
      get("tags").value = " 待剪辑，素材,待剪辑";
      get("note").value = "保留开头\\n<原始片段>";
      save.click();
      get("export-json").click();
      await new Promise(resolve => setTimeout(resolve, 10));
      const exported = window.__mock.state.calls.find(call => call.cmd === "export_resources").args;
      window.__mock.state.failExport = true;
      get("export-csv").click();
      await new Promise(resolve => setTimeout(resolve, 10));
      const failed = get("export-state").textContent.includes("失败") && !get("export-csv").disabled;
      get("asset-rows").querySelector("button").click();
      const detail = !get("download-detail").hidden && document.querySelector("#resources input").value.endsWith("/one")
        && get("format-select").value === "137";
      get("library-tab").click();
      get("reset-filter").click();
      get("board-tab").click();
      const board = get("board").querySelectorAll("article").length === 6 && get("board").children.length === 3;
      set("asset-tag", "tag:素材");
      const grouped = get("asset-total").textContent === "1 个来源 · 2 条资源" && get("board").querySelectorAll("article").length === 1;
      get("board").querySelector(".annotate").click();
      get("note").value = "取消修改";
      get("cancel-annotation").click();
      get("reset-filter").click();
      set("asset-search", "保留开头");
      const shared = get("asset-total").textContent === "1 个来源 · 2 条资源" && get("board").querySelectorAll("article").length === 2;
      return { privateByDefault, saved: saved.length, audio, empty, clean, exported, failed, detail, bounded, board, grouped, shared };
    })()`);
    const library = results.library;
    assert(library.privateByDefault && library.saved === 5 && library.audio === 5 && library.empty && library.clean === 4, "history or library filters");
    assert(library.exported.rows.length === 1 && library.exported.rows[0].url.endsWith("/one?part=a%2Bb") && library.failed && library.detail, "filtered export and detail");
    assert(library.bounded && library.board && library.grouped && library.shared, "annotation or board grouping mismatch");
    assert(library.exported.rows[0].tags.join(",") === "待剪辑,素材" && library.exported.rows[0].note === "保留开头\n<原始片段>", "annotations missing from export");
    await cdp.send("Page.reload");
    await waitFor(`document.getElementById("history-state")?.textContent.includes("已恢复 5")`, "history restore");
    assert(await evaluate(`!window.__mock.state.calls.some(call => call.cmd === "resolve_link") && document.querySelectorAll("#asset-rows tr").length === 10`), "restore performed network requests or lost formats");
    await evaluate(`document.getElementById("url-input").value = "https://example.test/batch/one"; document.getElementById("resolve-btn").click(); true`);
    await waitFor(`!document.getElementById("resolve-btn").disabled && document.querySelector("#asset-rows .annotation-preview")?.textContent.includes("保留开头")`, "refresh preserves source annotations");
    assert(await evaluate(`(() => {
      document.querySelector("#asset-rows .annotate").click();
      const tags = document.getElementById("tags");
      if (tags.value !== "待剪辑，素材") return false;
      tags.value = document.getElementById("note").value = "";
      document.querySelector("#annotation-form [type=submit]").click();
      return !document.querySelector(".annotation-preview") && document.getElementById("asset-tag").length === 2;
    })()`), "clearing annotations failed");
    await evaluate(`(() => {
      const old = window.__mock.resolveFixture("https://example.test/legacy");
      old.formats = [];
      localStorage.setItem(localStorage.key(0), JSON.stringify([[old.url, old]]));
      return true;
    })()`);
    await cdp.send("Page.reload");
    await waitFor(`document.getElementById("history-state")?.textContent.includes("已恢复 1")`, "legacy history");
    assert(await evaluate(`(() => {
      document.getElementById("board-tab").click();
      const board = document.getElementById("board");
      board.querySelector(".annotate").click();
      document.getElementById("tags").value = "待补链";
      document.querySelector("#annotation-form [type=submit]").click();
      const valid = board.textContent.includes("待补链") && document.getElementById("export-json").disabled;
      document.getElementById("library-tab").click();
      return valid;
    })()`), "legacy source without media cannot be annotated");
    await evaluate(`document.getElementById("url-input").value = Array.from({length:30}, (_,index) => "https://example.test/batch/" + index).join("\\n"); document.getElementById("resolve-btn").click(); true`);
    await waitFor(`document.getElementById("batch-summary").textContent.includes("成功 30")`, "full batch");
    assert(await evaluate(`(() => {
      const get = id => document.getElementById(id);
      if (get("asset-count").textContent !== "60" || get("asset-rows").rows.length !== 40) return false;
      get("next-page").click();
      if (get("asset-rows").rows.length !== 20) return false;
      get("clear-sources").click();
      if (localStorage.getItem("litchi.collection.v1") !== "[]") return false;
      get("keep-history").click();
      return localStorage.getItem("litchi.collection.v1") === null;
    })()`), "pagination or history deletion failed");
    assert(await evaluate(`(() => {
      const original = Storage.prototype.setItem;
      Storage.prototype.setItem = () => { throw new DOMException("quota", "QuotaExceededError"); };
      document.getElementById("keep-history").click();
      Storage.prototype.setItem = original;
      return !document.getElementById("keep-history").checked && document.getElementById("history-state").textContent.includes("失败");
    })()`), "storage failure reported success");
    await evaluate(`localStorage.setItem(["litchi", "collection", "v1"].join("."), "broken"); true`);
    await cdp.send("Page.reload");
    await waitFor(`document.getElementById("history-state")?.textContent.includes("损坏")`, "damaged history");
    await evaluate(`document.getElementById("url-input").value = "https://example.test/clip"; document.getElementById("resolve-btn").click(); true`);
    await waitFor(`document.getElementById("asset-count").textContent === "2"`, "collect after storage corruption");
    assert(await evaluate(`localStorage.getItem(localStorage.key(0)) === "broken"`), "corrupted history overwritten without consent");
    await evaluate(`document.getElementById("keep-history").click(); true`);
    await evaluate(`document.getElementById("clear-sources").click(); true`);
    await waitFor(`document.getElementById("asset-count").textContent === "0"`, "clear before douyin");
    await evaluate(`(() => {
      document.getElementById("url-input").value = "https://www.douyin.com/video/7723604881277629297";
      document.getElementById("resolve-form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      return true;
    })()`);
    await waitFor(`document.getElementById("asset-count").textContent === "1"`, "douyin resolve");
    await waitFor(`!document.getElementById("resolve-btn").disabled`, "douyin resolve settled");
    results.douyin = await evaluate(`(async () => {
      const get = id => document.getElementById(id);
      const openCalls = () => window.__mock.state.calls.filter(call => call.cmd === "open_douyin_video");
      const rowButton = document.querySelector("#asset-rows .open-douyin");
      if (!rowButton) return { missing: true };
      const beforeRow = openCalls().length;
      rowButton.click();
      await new Promise(resolve => setTimeout(resolve, 20));
      const rowCount = openCalls().length - beforeRow;
      const rowUrl = openCalls().at(-1)?.args.url || "";
      const rowStatus = get("copy-status").textContent;
      document.querySelector("#asset-rows .asset-title").click();
      const detail = { hidden: get("open-douyin").hidden, disabled: get("open-douyin").disabled };
      const beforeDetail = openCalls().length;
      get("open-douyin").click();
      await new Promise(resolve => setTimeout(resolve, 20));
      const detailCount = openCalls().length - beforeDetail;
      window.__mock.state.openError = { code: "open_failed", message: "无法在默认浏览器打开抖音原视频，请复制链接手动打开。" };
      get("open-douyin").click();
      await new Promise(resolve => setTimeout(resolve, 20));
      const errorStatus = get("copy-status").textContent;
      window.__mock.state.openError = null;
      get("board-tab").click();
      const boardButton = get("board").querySelector(".open-douyin");
      const beforeBoard = openCalls().length;
      boardButton.click();
      await new Promise(resolve => setTimeout(resolve, 20));
      const boardCount = openCalls().length - beforeBoard;
      return { rowCount, rowUrl, rowStatus, detail, detailCount, errorStatus, boardButton: !!boardButton, boardCount };
    })()`);
    assert(
      results.douyin.rowCount === 1 &&
        results.douyin.rowUrl === "https://www.douyin.com/video/7723604881277629297" &&
        results.douyin.rowStatus.includes("已在默认浏览器打开抖音原视频"),
      "douyin row open entry failed"
    );
    assert(
      !results.douyin.detail.hidden && !results.douyin.detail.disabled &&
        results.douyin.detailCount === 1 && results.douyin.boardButton && results.douyin.boardCount === 1,
      "douyin detail/board open entry failed"
    );
    assert(
      results.douyin.errorStatus.includes("无法在默认浏览器打开抖音原视频"),
      "douyin open error was not shown"
    );
    await evaluate(`document.getElementById("clear-sources").click(); true`);
    await waitFor(`document.getElementById("asset-count").textContent === "0"`, "clear after douyin");
    await evaluate(`(() => {
      document.getElementById("url-input").value = "https://example.test/clip.mp4";
      document.getElementById("resolve-form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
      return true;
    })()`);
    await waitFor(`document.getElementById("asset-count").textContent === "2"`, "generic resolve");
    results.genericOpen = await evaluate(`(() => {
      const hasRowButton = !!document.querySelector("#asset-rows .open-douyin");
      document.querySelector("#asset-rows .asset-title").click();
      return {
        hasRowButton,
        detailHidden: document.getElementById("open-douyin").hidden,
        detailDisabled: document.getElementById("open-douyin").disabled
      };
    })()`);
    assert(
      !results.genericOpen.hasRowButton && results.genericOpen.detailHidden && results.genericOpen.detailDisabled,
      "non-Douyin source exposed the Douyin open entry"
    );
    results.pageErrors = await evaluate(`window.__errors || []`);

    console.log(JSON.stringify({ ok: true, results }, null, 2));
  } finally {
    await cdp.close();
    await new Promise((resolve) => server.close(resolve));
  }
}

main().catch((error) => {
  console.error(String(error && error.stack ? error.stack : error));
  process.exit(1);
});
