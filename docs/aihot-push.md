# AIHOT 推送（P5）

`litchi-download` 把解析出的元数据推送到「荔枝AI热点」（AIHOT）的外部推送接口：

```
POST {LITCHI_AIHOT_BASE_URL}/api/ingest/items
Authorization: Bearer <LITCHI_AIHOT_INGEST_TOKEN>
Content-Type: application/json

{"sourceId": "litchi-download", "sourceName": "litchi-download",
 "items": [{"title": "...", "url": "https://...", "publishedAt": "...", "author": "..."}]}
```

本项目 **只做推送客户端**，不改 AIHOT 代码、`.env`、信源或数据库；不读取或打印任何真实 token。

## 入口

- **CLI**：`python -m litchi_download aihot push [--dry-run] [--json] [--send]`，items JSON 从 stdin 读取（数组或 `{"items": [...]}`）。
- **stdio MCP**：工具 `push_to_aihot`，参数只有 `items` 与可选的 `dryRun`（只能为 `true`，默认 `true`）；**MCP 强制仅 dry-run**，传 `dryRun=false` 返回 `aihot_dry_run_only` 且不读环境/不写队列/不联网。
- **Python API**：`litchi_download.aihot.push(items, dry_run=True)` 或 `litchi_download.operations.aihot_push(items, dry_run=True)`（显式 `dry_run=False` 才实推）。
- P4 的 REST 路由与 OpenAPI 未增加推送路由；P5 不新增网络监听。

**默认不实推**：CLI 不带 `--send`、MCP 总是、Python API 不显式 `dry_run=False` 时都只做 dry-run（校验、映射、分批并输出 payload 预览），不读 token、不访问网络、不写队列。MCP 不能触发实推；实推只保留显式 CLI 人工 `--send` 或显式 Python API。

## 固定映射与边界

- `sourceId`、`sourceName` 固定为 `litchi-download`，调用方不能覆盖。
- 目的地由本机环境变量 `LITCHI_AIHOT_BASE_URL` 固定配置（仅 scheme+host+port 的 origin，不接受路径、查询、片段或 URL 凭据）；CLI/MCP/Python API 参数里没有 base URL / token / queue 路径字段，Agent 不能自选目的地。
- 每条 item 只接受 `title`、`url`（必填）与可选 `publishedAt`、`author`，其余字段拒绝；`title` ≤500、`url` 仅 `http/https` 且无凭据/控制字符 ≤2048、`publishedAt` ≤64、`author` ≤200。
- 每批最多 50 条，超过自动拆分；单次 push 最多 500 条。

## 环境变量（只在本机配置）

| 变量 | 默认 | 说明 |
|---|---|---|
| `LITCHI_AIHOT_BASE_URL` | 无（实推必填） | AIHOT 站点 origin，例如 `http://127.0.0.1:3000` |
| `LITCHI_AIHOT_INGEST_TOKEN` | 无（实推必填） | AIHOT 的 `INGEST_TOKEN`，≥16 个非空白字符；只放环境变量 |
| `LITCHI_AIHOT_RATE_LIMIT` | `10` | 每 60 秒最多请求次数（1–60；重试也计入） |
| `LITCHI_AIHOT_MAX_RETRIES` | `2` | 对 429/5xx/未发出的连接失败的单批重试上限（0–5） |
| `LITCHI_AIHOT_BACKOFF_MS` | `500` | 重试退避基数（毫秒，0–10000，指数增长，单次等待上限 5 秒） |
| `LITCHI_AIHOT_TIMEOUT_S` | `10` | 单次 HTTP 超时（1–60 秒） |
| `LITCHI_DOWNLOAD_STATE_DIR` | 系统临时目录 `litchi-download-<uid>` | 本地状态目录（`0700`）；仅接受绝对路径，拒绝符号链接、非目录、非当前用户所有；队列文件 `aihot-queue.json` 权限 `0600`，原子写入，读取使用 `O_NOFOLLOW`；同目录独占锁 `aihot-queue.lock` |

Token 不进入命令行参数、MCP 参数、持久队列、日志或响应；请求不跟随任何重定向（3xx 直接拒绝），因此 `Authorization` 不会发给跳转目标。

## 持久队列与状态机

本地队列只保存待发送/未知结果批次（映射后的 items、尝试次数、最近错误码）和最近 60 秒请求时间戳；不保存 token、base URL 或响应体。队列上限 100 批 / 1000 条，超限报 `queue_full`；文件损坏/符号链接报 `queue_corrupt`（不会自动删除，需人工处理）。实推从校验环境到队列读写全程持有独占文件锁（`LOCK_EX|LOCK_NB`，POSIX `flock`）；同一状态目录已有写者时立即返回 `queue_busy` 且不发请求/不改队列；dry-run 不取锁不写状态。

- **成功**：HTTP 200 且响应为 `{"ok": true, "created": <非负整数>}`，批次移出队列。
- **忙 / 暂时失败（有界重试）**：
  - `429`：读取 `Retry-After`；等待 ≤5 秒时在重试上限内退避重试，否则批次留在队列（`pending`），返回 `retryAfterSeconds`。
  - 连接被拒绝 / DNS 失败 / TLS 握手失败（确定未发出）：在重试上限内重试，仍未发出则留在 `pending`，不会误标未知。
  - `5xx`：在重试上限内退避重试；重试耗尽后提交结果不确定，标记为 `unknown`。
  - 每次重试都写入本地 60 秒滑动窗口并消耗一次请求额度；达到 `LITCHI_AIHOT_RATE_LIMIT` 后不再发请求，剩余批次留在 `pending`。
- **未知提交状态 `unknown`**：请求可能已到达服务端但结果不确定——超时/连接中断、重试耗尽的 5xx、HTTP 200 但响应体不是合法 `{ok:true, created:int}`。批次保留在队列并标记 `unknown`，**之后的 push 不会自动重放**；结果中的 `unknown[]` 与 `queue.unknownBatches/unknownItems` 会明确列出。需要人工核对 AIHOT 后台后手动处理本地队列文件。
- **明确拒绝（不重试）**：`401/403`（token 被拒）、`409`（AIHOT 中该信源被暂停）保持 `pending` 并停止本轮；`400/413/422` 标记 `failed` 并移出队列；`3xx` 拒绝跟随并保持 `pending`。
- **顶层状态**：`dry_run`、`succeeded`、`partial`（本轮有成功但仍有 pending/unknown/failed）、`unknown`（无成功且存在未知提交）、`rate_limited`、`pending`（未发出/受限/鉴权/暂停）、`failed`。`summary` 给出 `created`、`requestsAttempted`、成功/失败/待发/未知批次数。

## 在 AIHOT 侧查看与公开

AIHOT 第一次收到某个 `sourceId` 时会自动创建一个 `external` 信源，**默认不公开**（参与方式为 `isolated`：不进入公开列表、精选、今天、热点与推送）。要让这些内容出现在站上，必须由管理员在 AIHOT 后台把该信源的参与方式改为 `editorial`；本项目不会自动修改，也不会调用 AIHOT 管理接口。`external` 信源的条目仍遵循 AIHOT 的旧文不刷屏规则（超过 48 小时的旧文归档、不进入“今天”、不推送）。

## 本地验证（不向真实 AIHOT 发写请求）

所有验证只使用 dry-run 与 `core/tests/test_aihot.py` 里的本机专用测试 HTTP 服务（绑定 `127.0.0.1` 随机端口、合成假 token）；不读取真实 token、不访问真实 AIHOT。

```bash
cd <repo>/core
# 1) dry-run（无需任何环境变量）
printf '%s\n' '[{"title":"示例","url":"https://example.com/a","publishedAt":"2026-12-28T08:00:00+08:00","author":"demo"}]' \
  | PYTHONPATH=src .venv/bin/python -m litchi_download aihot push --dry-run --json
# 2) 回归测试（含本地测试 HTTP 服务、队列、重试、未知状态、重定向、CLI/MCP/Python API）
PYTHONPATH=src .venv/bin/python -m unittest tests.test_aihot -v
```

## 未验证 / 限制

- 未向真实 AIHOT 实例发出任何写请求；真实 `INGEST_TOKEN` 与本机 AIHOT `.env` 未被读取或修改。
- 队列并发写已用独占文件锁拒绝（单机 POSIX advisory lock；测试验证第二个持有者返回 `queue_busy` 且不发请求）；未验证多机/NFS/Windows 锁语义与高并发竞争压力。
- 仅在本机回环测试 HTTP 服务上验证限流、重试、未知状态与重定向拒绝；未验证公网/反向代理/网关错误页等外部部署差异。
