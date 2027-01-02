const get = id => document.getElementById(id);
const historyKey = window.__collectorTestKey || "litchi.collection.v1";
const keep = get("keep-history");
const historyState = get("history-state");
const pageSize = 40;
let sources = [];
let editing = null;
let view = "library";
let saved = null;
let assets = [];
let matches = [];
let cards = [];
let page = 0;
let exporting = false;
let damaged = false;
let opening = false;
const douyinHosts = new Set(["www.douyin.com", "douyin.com", "m.douyin.com", "v.douyin.com", "www.iesdouyin.com", "iesdouyin.com"]);

function douyinPageUrl(source, metadata) {
  for (const candidate of [metadata?.url, source]) {
    if (typeof candidate !== "string") continue;
    try {
      const parsed = new URL(candidate);
      if (parsed.protocol === "https:" && !parsed.port && !parsed.username && !parsed.password &&
          douyinHosts.has(parsed.hostname.toLowerCase())) return candidate;
    } catch {}
  }
  return "";
}

async function openDouyin(url) {
  if (opening || !url) return;
  opening = true;
  const status = get("copy-status");
  status.textContent = "正在打开抖音原视频…";
  try {
    await window.__TAURI_INTERNALS__.invoke("open_douyin_video", { url });
    status.textContent = "已在默认浏览器打开抖音原视频";
  } catch (error) {
    status.textContent = error?.message || "无法打开抖音原视频，请复制链接手动打开。";
  } finally {
    opening = false;
  }
}

function openDouyinButton(index) {
  const [source, metadata] = sources[index];
  const url = douyinPageUrl(source, metadata);
  if (!url) return null;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "secondary open-douyin";
  button.textContent = "原视频";
  button.title = "在默认浏览器打开抖音原视频页面";
  button.setAttribute("aria-label", `打开第 ${index + 1} 个来源的抖音原视频页面`);
  button.onclick = () => openDouyin(url);
  return button;
}

window.loadCollection = () => {
  try {
    saved = localStorage.getItem(historyKey);
    keep.checked = saved !== null;
    if (keep.checked) historyState.textContent = "已开启本机明文保存，取消勾选可删除历史。";
    return saved ?? "[]";
  } catch {
    historyState.textContent = "无法访问本机历史，本次仅在内存中采集。";
    keep.disabled = true;
    return "[]";
  }
};

function saveHistory() {
  if (damaged && keep.checked) return;
  try {
    if (localStorage.getItem(historyKey) !== saved) {
      keep.checked = saved !== null;
      historyState.textContent = "其他窗口已更新历史，未覆盖。请先导出本次结果，再重启应用。";
      return;
    }
    if (keep.checked) {
      const snapshot = JSON.stringify(sources);
      localStorage.setItem(historyKey, snapshot);
      saved = snapshot;
      historyState.textContent = "已在本机明文保存，含原链和标注。取消勾选将删除本机历史。";
    } else {
      localStorage.removeItem(historyKey);
      damaged = false;
      saved = null;
      historyState.textContent = "已删除本机历史，仅保留当前会话。";
    }
  } catch {
    keep.checked = saved !== null;
    historyState.textContent = "历史更新失败，旧记录可能仍在本机。请先导出，再清理存储或重试。";
  }
}
keep.addEventListener("change", saveHistory);

window.invalidHistory = () => {
  damaged = true;
  historyState.textContent = "历史数据损坏，已暂停保存。取消勾选可删除旧记录。";
};

function showView(next) {
  view = next;
  const active = view === "detail";
  get("library").hidden = active;
  get("board").hidden = view !== "board";
  document.querySelector(".library-scroll").hidden = view !== "library";
  get("detail").hidden = !active;
  get("download-detail").hidden = !active;
  for (const name of ["library", "board", "detail"]) {
    get(`${name}-tab`).setAttribute("aria-pressed", String(name === view));
  }
  get("copy-status").textContent = "";
  get("copy-manual").hidden = true;
  get("copy-manual").value = "";
  if (active) renderNote();
  else render();
}
for (const name of ["library", "board", "detail"]) {
  get(`${name}-tab`).onclick = () => showView(name);
}

function openSource(index, formatId) {
  get("sources").selectedIndex = index;
  get("sources").dispatchEvent(new Event("change"));
  if (formatId) get("format-select").value = formatId;
  showView("detail");
}

function renderNote() {
  const entry = sources[get("sources").selectedIndex];
  const metadata = entry?.[1];
  const note = get("detail-note");
  note.textContent = metadata
    ? [metadata.tags.join(" · "), metadata.note].filter(Boolean).join("\n")
    : "暂无采集来源。粘贴上方链接开始采集后，可在这里查看原始链接与下载。";
  note.hidden = !note.textContent;
  const open = get("open-douyin");
  const url = entry ? douyinPageUrl(entry[0], metadata) : "";
  open.hidden = !url;
  open.disabled = !url;
  open.onclick = url ? () => openDouyin(url) : null;
}
get("sources").addEventListener("change", renderNote);

function allTags() {
  return [...new Set(sources.flatMap(([, metadata]) => metadata.tags))].sort((left, right) => left.localeCompare(right, "zh"));
}

function parseTags(text) {
  return [...new Set(text.split(/[,，、]/).map(tag => tag.trim()).filter(Boolean))];
}

const editor = get("annotation");
function editSource(index) {
  const [source, metadata] = sources[index];
  editing = source;
  get("annotation-source").textContent = metadata.title || source;
  get("tags").value = metadata.tags.join("，");
  get("note").value = metadata.note;
  get("annotation-error").hidden = true;
  get("annotation-storage").textContent = keep.checked ? "随本机历史保存" : "仅本次会话，开启历史可保留";
  const suggestions = get("tag-suggestions");
  suggestions.replaceChildren();
  for (const tag of allTags()) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "secondary";
    button.textContent = tag;
    button.onclick = () => {
      const current = new Set(parseTags(get("tags").value));
      if (current.has(tag)) current.delete(tag);
      else current.add(tag);
      get("tags").value = [...current].join("，");
    };
    suggestions.append(button);
  }
  if (editor.showModal) editor.showModal();
  else editor.setAttribute("open", "");
  get("tags").focus();
}
get("edit-source").onclick = () => editSource(get("sources").selectedIndex);

function closeEditor() {
  if (editor.close) editor.close();
  else editor.removeAttribute("open");
  editing = null;
  get("annotation-form").reset();
  get("tag-suggestions").replaceChildren();
  get("annotation-source").textContent = "";
}
get("cancel-annotation").onclick = closeEditor;
editor.oncancel = event => {
  event.preventDefault();
  closeEditor();
};
get("annotation-form").onsubmit = event => {
  event.preventDefault();
  const entry = sources.find(([source]) => source === editing);
  const tags = parseTags(get("tags").value);
  const error = get("annotation-error");
  if (!entry || tags.length > 8 || tags.some(tag => [...tag].length > 24)) {
    error.textContent = entry ? "最多 8 个标签，每个标签不能超过 24 字。" : "此来源已移出采集记录，请取消后重新采集。";
    error.hidden = false;
    return;
  }
  entry[1].tags = tags;
  entry[1].note = get("note").value.trim();
  closeEditor();
  refreshAssets(false);
};

function annotateButton(index) {
  const button = document.createElement("button");
  button.className = "secondary annotate";
  button.textContent = "标注";
  button.setAttribute("aria-label", `编辑第 ${index + 1} 个来源的标签与备注`);
  button.onclick = () => editSource(index);
  return button;
}

function flatten([source, metadata], index) {
  const base = {
    index, source, title: metadata.title || metadata.id || source,
    platform: metadata.platform, author: metadata.uploader || "", fetchedAt: metadata.fetchedAt,
    tags: metadata.tags, note: metadata.note,
  };
  const rows = [];
  for (const format of metadata.formats) {
    if (!format.mediaUrl) continue;
    const type = format.hasVideo || format.height ? "视频" : format.hasAudio ? "音频" : "其他";
    const mark = format.watermark === false ? "无水印候选" : format.watermark === true
      ? "带水印" : type === "音频" ? "—" : "水印未知";
    const resolution = format.height ? `${format.height}p` : "";
    rows.push({ ...base, type, mark, resolution, format: format.ext || "",
      formatId: format.formatId, url: format.mediaUrl });
  }
  if (/^https?:\/\//i.test(metadata.thumbnailUrl || "")) {
    rows.push({ ...base, type: "封面", mark: "—", resolution: "", format: "", formatId: "", url: metadata.thumbnailUrl });
  }
  return rows;
}

function renderBoard() {
  const board = get("board");
  const position = [board.scrollLeft, board.scrollTop];
  const columns = new Map();
  for (const index of cards) {
    const tags = sources[index][1].tags;
    for (const tag of tags.length ? tags : [null]) {
      if (!columns.has(tag)) columns.set(tag, []);
      columns.get(tag).push(index);
    }
  }
  board.replaceChildren();
  if (!cards.length) board.textContent = sources.length
    ? "没有匹配的采集来源，请调整筛选条件。"
    : "暂无采集内容。粘贴上方链接开始采集后，可按标签查看来源卡片，标签与备注会同步展示。";
  for (const [tag, indices] of columns) {
    if (get("asset-tag").value && get("asset-tag").value !== (tag ? `tag:${tag}` : "untagged")) continue;
    const column = document.createElement("section");
    const heading = document.createElement("h3");
    heading.textContent = tag ? `#${tag}` : "未归类";
    const count = document.createElement("span");
    count.className = "count";
    count.textContent = indices.length;
    heading.append(count);
    column.append(heading);
    for (const index of indices) {
      const [source, metadata] = sources[index];
      const card = document.createElement("article");
      const title = document.createElement("button");
      title.className = "asset-title";
      title.textContent = metadata.title || metadata.id || source;
      title.title = title.textContent;
      title.onclick = () => openSource(index);
      const info = document.createElement("small");
      info.textContent = [metadata.platform, metadata.uploader, `来源 ${index + 1}`].filter(Boolean).join(" · ");
      card.append(title, info);
      if (metadata.note) {
        const note = document.createElement("p");
        note.textContent = metadata.note;
        note.title = metadata.note;
        card.append(note);
      }
      const footer = document.createElement("footer");
      const other = document.createElement("span");
      other.textContent = metadata.tags.filter(value => value !== tag).map(value => `#${value}`).join(" ");
      const open = openDouyinButton(index);
      footer.append(other, ...(open ? [open] : []), annotateButton(index));
      card.append(footer);
      column.append(card);
    }
    board.append(column);
  }
  board.scrollLeft = position[0];
  board.scrollTop = position[1];
}

function render() {
  const pages = Math.ceil(matches.length / pageSize);
  page = Math.max(0, Math.min(page, pages - 1));
  const body = get("asset-rows");
  const scroll = body.closest(".library-scroll");
  const top = scroll.scrollTop;
  body.replaceChildren();
  const rows = view === "board" ? [] : matches.slice(page * pageSize, (page + 1) * pageSize);
  for (const asset of rows) {
    const row = body.insertRow();
    const cell = row.insertCell();
    const title = document.createElement("button");
    title.className = "asset-title";
    title.textContent = asset.title;
    title.title = asset.title;
    title.onclick = () => openSource(asset.index, asset.formatId);
    const subtitle = document.createElement("small");
    subtitle.textContent = [`#${asset.index + 1}`, asset.platform, asset.author].filter(Boolean).join(" · ");
    cell.append(title, subtitle);
    if (asset.tags.length || asset.note) {
      const line = document.createElement("div");
      line.className = "annotation-preview";
      line.textContent = [...asset.tags.map(tag => `#${tag}`), asset.note].filter(Boolean).join(" · ");
      line.title = line.textContent;
      cell.append(line);
    }
    const format = row.insertCell();
    format.textContent = [asset.type, asset.resolution, asset.format, asset.formatId].filter(Boolean).join(" · ");
    format.title = asset.formatId;
    const mark = row.insertCell();
    mark.textContent = asset.mark;
    if (asset.mark === "无水印候选") mark.className = "clean";
    const copy = document.createElement("button");
    copy.className = "secondary";
    copy.textContent = "复制";
    copy.setAttribute("aria-label", `复制${asset.title} ${format.textContent}原链`);
    copy.onclick = () => window.copyCollectedLinks([asset.url]);
    const actions = row.insertCell();
    const open = openDouyinButton(asset.index);
    if (open) actions.append(open);
    actions.append(annotateButton(asset.index), copy);
  }
  get("asset-count").textContent = assets.length;
  get("no-assets").hidden = matches.length > 0;
  get("no-assets").textContent = !sources.length
    ? "暂无采集内容。粘贴上方链接开始采集后，资源会出现在这里。"
    : assets.length ? "没有匹配项，请调整筛选条件。" : "未取得媒体原链，可在来源详情查看作品页。";
  get("board-count").textContent = sources.length;
  if (view === "board") renderBoard();
  else get("board").replaceChildren();
  get("asset-total").textContent = view === "board" ? `${cards.length} 个来源 · ${matches.length} 条资源`
    : `${matches.length} 条${pages > 1 ? ` · ${page + 1}/${pages} 页` : ""}`;
  get("prev-page").hidden = get("next-page").hidden = view === "board" || pages <= 1;
  get("prev-page").disabled = page === 0;
  get("next-page").disabled = page + 1 >= pages;
  get("copy-filtered").disabled = !matches.length;
  get("export-json").disabled = get("export-csv").disabled = exporting || !matches.length;
  scroll.scrollTop = top;
}

function filter(reset = true) {
  const query = get("asset-search").value.trim().toLowerCase();
  const type = get("asset-type").value;
  const mark = get("asset-mark").value;
  const tag = get("asset-tag").value;
  const includes = value => value?.toLowerCase().includes(query);
  const eligible = sources.map(([source, metadata]) => {
    const tagged = !tag || (tag === "untagged" ? !metadata.tags.length : metadata.tags.includes(tag.slice(4)));
    const found = !query || [source, metadata.title, metadata.id, metadata.uploader, metadata.platform,
      metadata.note, ...metadata.tags].some(includes);
    return { tagged, found };
  });
  matches = assets.filter(asset => eligible[asset.index].tagged && (!type || type === asset.type)
    && (!mark || mark === asset.mark) && (eligible[asset.index].found || includes(asset.url) || includes(asset.formatId)));
  const matched = new Set(matches.map(asset => asset.index));
  cards = eligible.flatMap(({ tagged, found }, index) =>
    matched.has(index) || (!type && !mark && tagged && found) ? [index] : []);
  if (reset) {
    page = 0;
    document.querySelector(".library-scroll").scrollTop = 0;
    get("board").scrollLeft = get("board").scrollTop = 0;
  }
  render();
}

for (const id of ["asset-search", "asset-type", "asset-mark", "asset-tag"]) {
  get(id).addEventListener("input", () => filter());
}
get("reset-filter").onclick = () => {
  get("asset-search").value = get("asset-type").value = get("asset-mark").value = get("asset-tag").value = "";
  filter();
};
get("prev-page").onclick = () => { page--; render(); document.querySelector(".library-scroll").scrollTop = 0; };
get("next-page").onclick = () => { page++; render(); document.querySelector(".library-scroll").scrollTop = 0; };
get("copy-filtered").onclick = () => window.copyCollectedLinks(matches.map(asset => asset.url));

async function exportMatches(format) {
  if (exporting || !matches.length) return;
  const rows = matches.map(({ index, ...resource }) => resource);
  exporting = true;
  get("export-json").disabled = get("export-csv").disabled = true;
  const status = get("export-state");
  status.textContent = `正在导出 ${rows.length} 条资源…`;
  try {
    const name = await window.__TAURI_INTERNALS__.invoke("export_resources", { rows, format });
    status.textContent = `已导出 ${rows.length} 条至系统下载目录：${name}`;
  } catch (error) {
    status.textContent = error?.message || "导出失败，请检查系统下载目录后重试。";
  } finally {
    exporting = false;
    get("export-json").disabled = get("export-csv").disabled = !matches.length;
  }
}
get("export-json").onclick = () => exportMatches("json");
get("export-csv").onclick = () => exportMatches("csv");

function refreshAssets(restoring) {
  if (restoring && !damaged && sources.length) {
    historyState.textContent = `已恢复 ${sources.length} 个来源。历史原链可能过期；取消勾选删除本机历史。`;
  } else if (keep.checked) {
    saveHistory();
  }
  assets = sources.flatMap(flatten);
  const tagFilter = get("asset-tag");
  const selected = tagFilter.value;
  tagFilter.replaceChildren(new Option("全部标签", ""), new Option("未归类", "untagged"));
  for (const tag of allTags()) tagFilter.add(new Option(tag, `tag:${tag}`));
  tagFilter.value = selected;
  if (tagFilter.selectedIndex < 0) tagFilter.value = "";
  renderNote();
  if (!sources.length) {
    get("reset-filter").click();
    showView("library");
    get("export-state").textContent = "";
  } else {
    filter(false);
  }
}

window.updateCollection = (json, restoring) => {
  const previous = new Map(restoring ? JSON.parse(saved) : sources);
  sources = JSON.parse(json);
  for (const [source, metadata] of sources) {
    const old = previous.get(source);
    metadata.tags = old?.tags ?? [];
    metadata.note = old?.note ?? "";
    if (!Array.isArray(metadata.tags) || metadata.tags.length > 8 ||
        metadata.tags.some(tag => typeof tag !== "string" || !tag.trim() || [...tag].length > 24) ||
        typeof metadata.note !== "string" || metadata.note.length > 1000) {
      metadata.tags = [];
      metadata.note = "";
      window.invalidHistory();
    }
  }
  refreshAssets(restoring);
};
