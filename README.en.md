# litchi-download

English | [简体中文](README.md)

An open-source technical reference project from Litchi Universe for downloading / capture workflows: a Python core wraps **yt-dlp** (external dependency, no source copied) and exposes thin CLI, stdio MCP, and loopback-only REST + OpenAPI adapters, plus a Go capture service limited to an **explicitly authorized loopback HTTP test source on this machine**, and a Tauri 2 shell + Rust/WASM desktop frontend (no TypeScript; headless build/tests and a hidden-window native WKWebView real-IPC verification pass, **visible foreground window, real frame time, and long-run stability untested**); the AIHOT push client defaults to dry-run. res-downloader was reviewed read-only only; none of its code is used.

> ⚠️ For lawful, authorized content and technical research only. Respect target-platform terms, robots rules, and copyright law; **do not use it to bypass DRM, paywalls, CAPTCHAs, risk controls, or access controls**. The repository contains no accounts, cookies, or secrets. Automated verification uses only local loopback synthetic media and fixtures; no third-party media is downloaded.

## Current status (security hardening revision, not released)

- Version: core package `0.5.0` (`core/pyproject.toml`), source-only; **no GitHub Release, version tag, prebuilt binary, or desktop installer exists yet**.
- Implemented: Python unified core; CLI / stdio MCP / loopback-only REST + OpenAPI (11 routes); AIHOT push client (dry-run by default; MCP is dry-run only, real send is explicit CLI `--send` only); Go loopback capture service (disabled by default; data plane requires session token and validates Host/Origin; agent capture uses only operator-configured `LITCHI_CAPTURE_UPSTREAM`); agent URL network access disabled by default (yt-dlp outbound cannot be reliably constrained; MCP/REST require explicit `--allow-network`, no simple string filtering); state directory is per-user, rejects symlinks/non-owned/relative paths, writes atomically, and uses an exclusive lock for the AIHOT queue; Tauri 2 shell + Rust/WASM desktop page (link resolve, format selection, download progress and queue cancellation, empty/error states, host pagination + virtual list; headless build/tests pass and a hidden-window native WKWebView host verified real IPC + real core with synthetic media; item-164 cancellation fixed with 10-run hidden short-run 101–247ms ≤300ms); CI and Release workflow files (release preparation, never triggered).
- Not implemented / not verified: visible foreground desktop window, real rAF frame time, 4-hour/50,000-event and idle memory/CPU long-run metrics, cooperative cancellation when the server stalls with no data, desktop installers and signing (`bundle.active=false`, no `.app`/`.dmg`); real third-party extractor / capture testing; Douyin image-text notes; real online Douyin short-link resolution; Kuaishou extraction; release artifact packaging.
- Verification is local and headless / hidden-window only: synthetic media + `127.0.0.1` loopback HTTP fixtures + local Python/Go/Rust tests. **No third-party extractor has been run and no third-party media downloaded**; no platform account / cookie was used; no write request was sent to a real AIHOT instance; the desktop headless Chrome smoke mocks `__TAURI_INTERNALS__.invoke` (auxiliary regression), while the hidden native WKWebView host uses real Tauri IPC and the real Python core.

## Capabilities and tested boundaries

This project does **not** offer or promise "full platform coverage", "original quality / lossless", "watermark-free", "watermark removal", or any DRM / paywall / access-control bypass.

| Capability | Status | Tested / untested |
|---|---|---|
| Resolve / formats / download (yt-dlp wrapper) | Available via CLI / Python API; **disabled by default in MCP / REST** (`network_disabled`), enabled only with explicit `--allow-network` for trusted local/desktop flows | Only loopback synthetic `clip.mp4` and ffmpeg synthetic merge; real platform extractors untested |
| Platform registry (15) | `platforms --json` registry + 2026-12-27 compliance probe snapshot | Read-only yt-dlp `2026.12.12` source registry + robots-gated single anonymous page probe; `metadata_found` 6, `metadata_missing` 4, `skipped_robots` 5; **not proof of platform availability or coverage** |
| Douyin | Share text / canonical `/video/<id>` / short-link safe normalization (reads `Location` only); image-text note returns `unsupported_note` | Offline fixtures and robots checks only; real short-link online resolution, media CDN direct links, and `DouyinIE` extraction untested |
| Kuaishou | Unsupported (no extractor in yt-dlp `2026.12.12`); plan recorded only | Not implemented, untested |
| Other platforms (Bilibili, Xiaohongshu, Weibo, Xigua, Youku, iQiyi, Tencent Video, YouTube, TikTok, X, Instagram, Vimeo, Twitch) | Registry and probe snapshot only | No extractor run, no media downloaded, no login / VIP / risk-control / region restriction bypassed |
| Local loopback capture (Go) | Optional, **disabled by default** | Requires `--enable` + explicit loopback `http://` upstream + session token; control and data planes both require the session token, and the data plane validates Host/Origin; fixed-upstream restricted reverse proxy; agent endpoints accept no upstream parameter and use only `LITCHI_CAPTURE_UPSTREAM`; verified with local loopback synthetic media only; **no CA installed, no TLS interception/decryption, no system proxy modification, no external target or third-party traffic capture** |
| AIHOT push | CLI / Python API **dry-run by default**; **MCP is dry-run only** (rejects `dryRun=false`) | Only dry-run and local dedicated test HTTP server; no write request to a real AIHOT instance; real push remains explicit CLI manual `--send` plus local environment variables |
| Desktop UI | Tauri 2 shell + Rust→WASM page, **headless build/tests and hidden native WKWebView real-IPC verification pass** (not packaged/signed) | Model/host/real-core integration, WASM/release build, headless Chrome (mocked IPC), hidden-window native WKWebView 3-run real flow and, after the item-164 fix, 10 runs (resolve/format/download/cancel/error/duplicate-cancel/10k queue) and short-run samples (startup ~0.43–0.78s, IPC p50 3ms, paging 7–15ms, main-process RSS ~100–127MB, **cancel click→DOM 101–247ms n=10 ≤300ms**); **visible foreground window, real rAF frame time, WebKit XPC memory, 4-hour/50k events and stalled-server cancellation untested** |

## Quick start

Prerequisites: Python ≥ 3.11 (managed here with uv / CPython 3.12), uv; Go ≥ 1.22 (to build the optional capture service); ffmpeg / ffprobe (for audio-video merge and synthetic fixtures, optional). Tests use local loopback fixtures only and do not access third-party sites.

```bash
cd core
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python 'yt-dlp==2026.12.12'

export PYTHONPATH=src
.venv/bin/python -m litchi_download version            # 0.5.0
.venv/bin/python -m litchi_download health
.venv/bin/python -m litchi_download platforms --json   # offline registry + probe snapshot
.venv/bin/python -m unittest discover -s tests         # 60 local loopback/defensive regression tests
```

Build the optional Go capture service (binary output is gitignored):

```bash
cd capture
go vet ./... && go test -count=1 ./...
go build -o bin/litchi-capture ./cmd/litchi-capture
```

Entry points and boundaries:

- **CLI**: `PYTHONPATH=core/src core/.venv/bin/python -m litchi_download <command>`; see [`docs/agent-integration.md`](docs/agent-integration.md) for commands and examples.
- **stdio MCP**: `python -m litchi_download mcp --output-dir <abs-dir>`; explicitly launched by the client, no network listener, 11 fixed tools with `additionalProperties: false` schemas; URL network tools are disabled by default (enabled only with explicit `--allow-network`), `push_to_aihot` is dry-run only, and `sniff_start` takes no arguments and requires `LITCHI_CAPTURE_UPSTREAM`.
- **Loopback-only REST + OpenAPI**: disabled by default; requires `LITCHI_REST_TOKEN` (≥32 non-whitespace chars) + `serve --enable --port <PORT> --output-dir <abs-dir>`; binds `127.0.0.1` only, validates `Host` / `Origin`, Bearer auth on every route; `/v1/resolve`, `/v1/formats`, and `/v1/downloads` return 403 `network_disabled` unless the trusted local/desktop flow explicitly adds `--allow-network`. OpenAPI 3.1 contract in [`contracts/openapi.json`](contracts/openapi.json) and `GET /openapi.json`.
- **Loopback capture**: `sniff start --upstream http://127.0.0.1:<port>` (local self-owned / explicitly authorized test source only; disabled by default); agent endpoints (MCP/REST) can only start the operator-configured `LITCHI_CAPTURE_UPSTREAM` loopback upstream and reject when unset; the data plane requires `Authorization: Bearer <session token>` and validates Host/Origin; no CA required, no HTTPS upstream supported.
- **AIHOT push**: `aihot push --dry-run --json < items.json` previews only by default; `--send` performs a real push (explicit human CLI path), with destination and token coming only from `LITCHI_AIHOT_BASE_URL` / `LITCHI_AIHOT_INGEST_TOKEN`; MCP `push_to_aihot` is dry-run only. See [`docs/aihot-push.md`](docs/aihot-push.md).
- **Desktop**: `desktop/` is a Tauri 2 shell (five typed commands: `core_health` / `resolve_link` / `submit_download` / `cancel_job` / `queue_page`) + Rust/WASM page, calling only the fixed loopback core; requires `LITCHI_REST_TOKEN` (≥32 chars) and optional `LITCHI_DESKTOP_CORE_URL` (only `http://127.0.0.1:<port>`, default `http://127.0.0.1:8765`); the manually started core must explicitly add `--allow-network` before it can resolve/download URLs. Build/verification commands and untested items are in [`desktop/README.md`](desktop/README.md).

Security constraints: no CA installation, no system proxy modification, no forwarding of client Cookie / Authorization, no query string / token / request body logging; REST is disabled by default and loopback-only; download output root is fixed by server startup parameters, and the API accepts no arbitrary commands, arbitrary file paths, or arbitrary capture upstreams; the state directory is per-user by default (`0700`, files `0600`), rejects symlinks/non-owned/relative paths, writes atomically, rejects state-file symlinks, and the AIHOT queue holds an exclusive file lock to reject concurrent writers. See [`SECURITY.md`](SECURITY.md) and [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — architecture, compliance boundaries, contracts, stage status
- [`docs/agent-integration.md`](docs/agent-integration.md) — Claude Code / Codex / Cursor MCP configuration, CLI and REST usage
- [`docs/platform-coverage.md`](docs/platform-coverage.md) — 15-platform registry, compliance probe evidence, Douyin boundaries and untested items
- [`docs/aihot-push.md`](docs/aihot-push.md) — AIHOT push environment variables, queue / state machine and limits
- [`docs/RELEASE-CHECKLIST.md`](docs/RELEASE-CHECKLIST.md) — release checklist, gaps, and completion order (security hardening revision, not released)
- [`docs/DEVELOPMENT-LOG.md`](docs/DEVELOPMENT-LOG.md) — P0–P6 and desktop development/verification log
- [`desktop/README.md`](desktop/README.md) — Tauri 2 shell + Rust/WASM page, bridge permissions, build and tested/untested boundaries
- [`skills/litchi-download/SKILL.md`](skills/litchi-download/SKILL.md) — agent usage skill
- [`SECURITY.md`](SECURITY.md) — security boundaries and vulnerability reporting

## Upstream and license

- This project: Apache License 2.0, see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
- Upstream references: yt-dlp (The Unlicense, installed and called only as a pinned external dependency `2026.12.12`, no source copied); res-downloader (Apache-2.0, read-only research only, no code used).
