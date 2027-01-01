import init from "./app.js";
import "./library.js";

const resources = document.getElementById("resources");
const status = document.getElementById("copy-status");
const manual = document.getElementById("copy-manual");
let copyRequest = 0;

const input = document.getElementById("url-input");
input.addEventListener("keydown", event => {
  if (event.key === "Enter" && (event.metaKey || event.ctrlKey) && !event.isComposing) {
    event.preventDefault();
    if (!event.repeat) document.getElementById("resolve-btn").click();
  }
});

async function copyLinks(links) {
  if (!links.length) return;
  const request = ++copyRequest;
  const anchor = resources.firstElementChild;
  const urls = [...new Set(links)];
  const text = urls.join("\n");
  manual.hidden = true;
  manual.value = "";
  status.textContent = "正在复制…";
  const current = () => request === copyRequest && anchor?.isConnected;
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    if (!current()) return;
    manual.value = text;
    manual.hidden = false;
    manual.focus();
    manual.select();
    let copied = false;
    try {
      copied = document.execCommand("copy");
    } catch {
      copied = false;
    }
    if (!copied) {
      status.textContent = "剪贴板不可用，已选中链接，请按 ⌘C 或 Ctrl+C";
      return;
    }
    manual.hidden = true;
    manual.value = "";
  }
  if (current()) status.textContent = `已复制 ${urls.length} 条链接`;
}

resources.addEventListener("click", event => {
  const button = event.target.closest("button");
  if (button) copyLinks([button.parentElement.querySelector("input").value]);
});
document.getElementById("copy-media").addEventListener("click", () => {
  copyLinks([...resources.querySelectorAll(".media input")].map(field => field.value));
});
window.copyCollectedLinks = copyLinks;

init().catch((error) => {
  const pill = document.getElementById("core-pill");
  if (pill) {
    pill.className = "pill error";
    pill.textContent = "页面初始化失败";
  }
  const detail = document.getElementById("core-detail");
  if (detail) {
    detail.textContent = String(error && error.message ? error.message : error);
  }
});
