# litchi-download

English | [简体中文](README.md)

**An open-source desktop collector and agent video-collection implementation for lawful, authorized content workflows**: a unified Python core wraps yt-dlp (an external dependency; no source copied) and exposes it through thin CLI, stdio MCP, and loopback-only REST + OpenAPI adapters, with a Tauri 2 shell + Rust/WASM desktop collector panel, a bundled standalone `litchi-mcp` and Skill, a Go capture service limited to an **explicitly authorized loopback HTTP test source on this machine**, and an AIHOT push client that defaults to dry-run.

> **Download and status**: [public v0.5.4 technical preview](https://github.com/Brath1024/litchi-download/releases/tag/v0.5.4) ([DMG](https://github.com/Brath1024/litchi-download/releases/download/v0.5.4/litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg), [SHA256SUMS](https://github.com/Brath1024/litchi-download/releases/download/v0.5.4/SHA256SUMS.txt)); macOS 11+ / Apple Silicon arm64, unsigned and unnotarized, Gatekeeper rejects it, ffmpeg is not bundled. Built locally from a clean checkout of tag commit `bbb7985`; the hosted Release verification was cancelled due to capacity and did not complete publication. Public downloads passed checksum/bundle/license checks and hidden native WKWebView 11/11; the visible production window and double-click installation were not repeated on this public package. See the [Chinese project summary and handoff](docs/PROJECT-SUMMARY.md) for size/hash, changes, usage and evidence boundaries. The [website](https://litchi-download.litchiuniverse.com/en/) and [installation page](https://litchi-download.litchiuniverse.com/en/macos/) were independently checked: their download and checksum links match this public v0.5.4 release.
>
> **Current `main` development build (2027-01-02, installer not published)**: the desktop opens directly onto the collector panel and adds batch collection, searchable library, original-link copy, tags/notes/collection board, a Douyin original-video link, opt-in local history, JSON/CSV export, and a bundled `Contents/MacOS/litchi-mcp` plus Skill. These additions were verified and installed locally as an unsigned 0.5.4 development build; they are **not in the current public v0.5.4 DMG**.

> ⚠️ For lawful, authorized content and technical research only. Respect target-platform terms, robots rules, and copyright law; **do not use it to bypass DRM, paywalls, CAPTCHAs, risk controls, or access controls**. The repository contains no accounts, cookies, or secrets. Automated verification uses only local loopback synthetic media and fixtures; no third-party media is downloaded.

## Why this exists / capability overview

- **One core, thin adapters**: CLI, stdio MCP (11 fixed tools), and loopback-only REST + OpenAPI (11 routes) call the same Python core operations and share one set of JSON contracts.
- **Strict by default**: REST is off by default and binds `127.0.0.1` only; URL resolve, formats, and download entry points are disabled by default in MCP/REST (`network_disabled`) and require the operator to pass `--allow-network` explicitly for trusted local/desktop flows; MCP `push_to_aihot` is forced to dry-run only.
- **Agent video collection (development build)**: the macOS bundle includes a standalone stdio `Contents/MacOS/litchi-mcp` process and `Contents/Resources/skills/litchi-download`, with no desktop window required. `resolve_url` supports `includeMediaUrls`, `statistics` (views/likes/comments/shares/favorites), and `structuredContent`; `health.mcp.networkEnabled` reports whether `--allow-network` was explicitly enabled. One public Douyin short link returned 3 metadata format candidates (2 watermark-free endpoint candidates, 1 watermarked); a returned view count of 0 is not inferred to be the real play count. Limited sample only, not a universal guarantee.
- **Bounded local capture**: the Go capture service is disabled by default and starts only with explicit `--enable` + an explicit loopback `http://` upstream + a session token; its data plane is a fixed-upstream restricted reverse proxy that requires the session token and validates Host/Origin. **No CA installation, no TLS interception/decryption, no system proxy modification, and no third-party traffic capture.**
- **Desktop collector (development build)**: Tauri 2 + Rust/WASM; the collector panel is visible on startup with Library, Collection board, and Source details/download tabs. Batch-paste share text/links (ordered deduplication, up to 30 sources, stop leaves failures/unprocessed items), search/filter and copy media original links (including watermark-free candidate filtering), save up to 8 tags (24 chars each) and a 1000-character note per source, group the board by tag with an Uncategorized column, open a Douyin source's original video page in the default browser from a library row, board card, or source details, opt in to plaintext local history (off by default), and export JSON/CSV with tags/notes deduplicated by resource row. These additions are not in the published installer.
- **Anonymous public-share pre-step (public share videos only)**: Douyin short links/share pages first try the anonymous public share page `_ROUTER_DATA` → `play_addr.uri` → public `aweme.snssdk.com/aweme/v1/play/` candidates (0 cookies, 0 signatures, Python standard library only; no third-party code; `moehans-official/DouyinSolver` returned 404 and was not introduced). SSR `playwm`/watermarked candidates are explicitly marked `watermark=true`; default downloads only try non-watermarked endpoint candidates (`public-play-1080p` → `720p`) and never mislabel watermarked candidates; failure/rate-limit/structure changes fall back to the explicit local cookie prompt. Disable with `LITCHI_DOUYIN_PUBLIC_SSR=0`; tested against only one public sample, with no universal or permanent availability guarantee.
- **Explicit local cookies only**: the desktop UI lets the user explicitly select a local browser (Chrome/Safari/Edge/Firefox and other yt-dlp-supported browsers) or actively pick a cookie file; it is passed locally to yt-dlp only when the user starts resolve/download. No default-browser auto-detection, and cookie contents are never read/printed/saved/uploaded/written to manifests, payloads, or logs. CLI/API use explicit `--cookies-from-browser` / `--cookies-file` or `cookiesFromBrowser` / `cookiesFile`; MCP exposes no cookie arguments. Permission/Keychain failures and fresh-cookie errors map to actionable Chinese errors (`cookies_required` / `cookies_permission_denied`).
- **Honest boundaries**: this project does **not** offer or promise "full platform coverage", "original quality / lossless", "watermark-free / watermark removal", or any protected-content bypass.

## Quick Start

Prerequisites: Python ≥ 3.11 (managed here with uv / CPython 3.12) and uv; ffmpeg / ffprobe (for audio-video merge and synthetic test media); Go ≥ 1.22 (only for the optional capture service). Tests and examples use local loopback fixtures and self-generated synthetic media only and do not access third-party sites. Each code block below starts from the repository root.

### Install (shortest path)

```bash
cd core
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python 'yt-dlp==2026.12.12'

PYTHONPATH=src .venv/bin/python -m litchi_download version   # 0.5.4
PYTHONPATH=src .venv/bin/python -m litchi_download health
PYTHONPATH=src .venv/bin/python -m litchi_download platforms --json   # offline registry + probe snapshot
```

### Self-made media quickstart (synthetic media only)

Run from the repository root. ffmpeg creates a 1-second synthetic clip, serves it over `127.0.0.1` loopback HTTP, and the CLI resolves and downloads it — no third-party site is contacted.

```bash
DEMO="$(mktemp -d)"
mkdir -p "$DEMO/out"
ffmpeg -hide_banner -loglevel error -y \
  -f lavfi -i "testsrc=size=320x240:rate=15:duration=1" \
  -f lavfi -i "sine=frequency=440:duration=1" \
  -c:v libx264 -pix_fmt yuv420p -c:a aac -shortest "$DEMO/clip.mp4"
python3 -m http.server 18765 --bind 127.0.0.1 --directory "$DEMO" >/dev/null 2>&1 &
SERVER_PID=$!
sleep 0.5
cd core
PYTHONPATH=src .venv/bin/python -m litchi_download resolve http://127.0.0.1:18765/clip.mp4
PYTHONPATH=src .venv/bin/python -m litchi_download download http://127.0.0.1:18765/clip.mp4 --output "$DEMO/out"
cd ..
kill "$SERVER_PID"
ls "$DEMO/out"   # media file + manifest.json (with SHA-256 checksums)
```

If port `18765` is busy, use another local port.

### Local regression

```bash
cd capture
test -z "$(gofmt -l .)" && go vet ./... && go test -count=1 ./... && go build -o bin/litchi-capture ./cmd/litchi-capture

cd ../core
LITCHI_CAPTURE_BIN="$PWD/../capture/bin/litchi-capture" PYTHONPATH=src .venv/bin/python -m unittest discover -s tests   # 103 local loopback/defensive regression tests
```

Isolated toolchain setup, headless build/tests, and manual run steps for the desktop are in [`desktop/README.md`](desktop/README.md).

## Architecture

```text
┌──────────────────────────────────────────────────────────────┐
│ Desktop UI: Tauri 2 shell + Rust/WASM page (desktop/)       │
│ Collector panel on startup; 9 typed IPC → core / original video / local export │
│ Token stays in host; tags/notes/board, original-link copy and export      │
└──────────────────────────────┬───────────────────────────────┘
                               │ local loopback HTTP/JSON
┌──────────────────────────────▼───────────────────────────────┐
│ Thin adapters: CLI │ stdio MCP (11 tools; bundled litchi-mcp + Skill) │
│                loopback REST + OpenAPI (11 routes)           │
│                AIHOT push client (dry-run default; MCP dry-run only) │
└──────────────────────────────┬───────────────────────────────┘
                               │ same core operations and JSON contracts
┌──────────────────────────────▼───────────────────────────────┐
│ Unified Python core (core/)                                  │
│ resolve/formats/statistics/download/jobs/cancel/platforms/capture/AIHOT/health │
│ external dependency: yt-dlp==2026.12.12 (no source copied)   │
│ per-user state dir (0700/0600, atomic writes, queue lock)    │
└──────────────────────────────┬───────────────────────────────┘
                               │ explicit user opt-in + explicit loopback HTTP upstream
┌──────────────────────────────▼───────────────────────────────┐
│ Go loopback capture service (capture/, disabled by default)  │
│ 127.0.0.1 only; fixed-upstream restricted proxy + session token │
│ no CA, no TLS interception/decryption, no system proxy, no third-party traffic │
└──────────────────────────────────────────────────────────────┘
```

Data-flow rules: every entry point reuses the same core operations without duplicating business logic; the desktop calls only the fixed loopback core; capture runs only against the loopback upstream the user explicitly authorized and configured; AIHOT is an independent optional push client and does not modify AIHOT. See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for details.

## Agent integration and desktop

### Agent integration (CLI / MCP / REST / AIHOT)

- **CLI**: `PYTHONPATH=core/src core/.venv/bin/python -m litchi_download <command>`; commands and examples are in [`docs/agent-integration.md`](docs/agent-integration.md).
- **stdio MCP**: the installed app runs `/Applications/litchi-download.app/Contents/MacOS/litchi-mcp --allow-network` directly (explicit opt-in for trusted environments; omit the flag to keep network tools disabled); source runs `python -m litchi_download mcp --output-dir <abs-dir>`. Explicitly launched by the MCP client, no network listener, 11 fixed tools with `additionalProperties: false` schemas; `resolve_url(url, includeMediaUrls?)` returns no media URLs by default and, when enabled, includes potentially temporary/sensitive `formats[].mediaUrl`; responses include both `content[0].text` and `structuredContent`, and `health.mcp.networkEnabled` reflects the flag. `push_to_aihot` is dry-run only; `sniff_start` takes no arguments and uses only the operator-configured `LITCHI_CAPTURE_UPSTREAM`. The bundled Skill is at `/Applications/litchi-download.app/Contents/Resources/skills/litchi-download`; repository copy in [`skills/litchi-download/SKILL.md`](skills/litchi-download/SKILL.md); Claude Code / Codex / Cursor configuration is in [`docs/agent-integration.md`](docs/agent-integration.md).
- **Loopback-only REST + OpenAPI**: disabled by default; requires `LITCHI_REST_TOKEN` (≥32 non-whitespace chars) + `serve --enable --port <PORT> --output-dir <abs-dir>`; binds `127.0.0.1` only, validates `Host` / `Origin`, Bearer auth on every route; `/v1/resolve`, `/v1/formats`, and `/v1/downloads` return `403 network_disabled` by default and require explicit `--allow-network` for trusted local/desktop flows. `/v1/resolve` supports explicit `includeMediaUrls` (default `false`) and optional `cookiesFromBrowser` / `cookiesFile`. OpenAPI 3.1 contract in [`contracts/openapi.json`](contracts/openapi.json) and `GET /openapi.json`.
- **AIHOT push**: `aihot push --dry-run --json < items.json` previews only by default; `--send` performs a real push, with destination and token coming only from local environment variables `LITCHI_AIHOT_BASE_URL` / `LITCHI_AIHOT_INGEST_TOKEN`; MCP `push_to_aihot` is dry-run only. See [`docs/aihot-push.md`](docs/aihot-push.md).

### Desktop (`desktop/`)

- Tauri 2 shell + Rust/WASM page; the development build exposes nine typed commands: `core_health` / `resolve_link` / `submit_download` / `cancel_job` / `queue_page` / `pick_cookie_file` / `reveal_download` / `export_resources` / `open_douyin_video`; no shell / fs / http / opener plugins, strict CSP, and `LITCHI_REST_TOKEN` stays in the host process. `open_douyin_video(url)` accepts only HTTPS Douyin allowlisted hosts (default port, no credentials) and opens the original video page in the default browser via `/usr/bin/open`.
- Calls only the fixed loopback core (`LITCHI_DESKTOP_CORE_URL`, default `http://127.0.0.1:8765`, only `http://127.0.0.1:<port>` allowed); the manually started core must explicitly add `--allow-network` before it can resolve/download URLs.
- Opens directly onto the collector panel (Library, Collection board, Source details/download). Supports batch collection (up to 30 sources, ordered deduplication, stop remaining), search/type/watermark/tag filters, original media-link copy (including watermark-free candidates), tags/notes and board grouping, one-click original video page opening for Douyin sources, opt-in local history (off by default), and JSON/CSV export (host-generated filename; no page-supplied path). Also keeps link resolution, explicit cookie source selection (anonymous by default), format selection, download progress/cancel, actionable Chinese errors and retry, Reveal in Finder, empty/error states, pagination + virtual list. Build steps, isolated toolchain, manual run, and untested items are in [`desktop/README.md`](desktop/README.md).

## Verified / unverified matrix

| Area | Verified (local / CI) | Unverified / boundaries |
|---|---|---|
| Python core + CLI | 103 local loopback/defensive regression tests pass (skipped=8; includes failure-classification, job-error, metadata statistics, and anonymous Douyin public-page fixture/watermark/fallback/cap/cancel-cleanup regressions); clean virtualenv install of `yt-dlp==2026.12.12` resolves/downloads local synthetic media and produces a manifest with SHA-256; one owner-provided public video was tested anonymously for download (1080p / 37,973,645 bytes; temporary media deleted; see `docs/douyin-public-ssr-2026-12-28.md`) | No other third-party platform extractor has been run and no other third-party media downloaded; Douyin image-text note returns `unsupported_note`; Kuaishou unsupported |
| Adapters (MCP / REST / AIHOT) | Loopback tests for 11 MCP tools and 11 REST routes, Bearer auth, Host/Origin checks, URL network disabled by default, MCP AIHOT forced dry-run; Python MCP SDK 1.30.0 verified default network disabled, explicit `--allow-network`, `structuredContent`, and one public Douyin short-link metadata response (3 format candidates; returned views 0 is not inferred as actual plays); installed bundle loopback synthetic resolve/download/SHA-256 check passed; AIHOT verified with dry-run and a local dedicated test HTTP server only | Real Douyin download, public-network / multi-client load, and a new T3 session call untested; no write request to a real AIHOT instance; Windows/Linux lock semantics untested |
| Go loopback capture | `gofmt`/`go vet`/`go test`/build pass; local loopback synthetic media + session token + Host/Origin/limits/stop-release verified | Local loopback plain `http://` only; HTTPS upstream, external targets, CONNECT, third-party traffic, Linux/Windows runtime untested; no CA, no TLS interception/decryption |
| Desktop frontend | Current development build: Rust model 11 / host 2 / loopback integration 1 / shell 4 pass; Chrome smoke covers collector panel visible on startup, batch collection, filters, tags/notes, board grouping, search, annotation retention on re-collection, Douyin original-video entry and error state, non-Douyin hiding, empty state, and pagination; hidden native WKWebView verifies tags/board, JSON/CSV write/read, history reload/restore/delete, and `open_douyin_video` validation; independent arm64 development app package acceptance 11/11 with no lingering core; the unsigned 0.5.4 development build is installed and launched locally; the owner verified a Douyin video on the latest development build (2027-01-02, limited sample only). Public v0.5.4 is an earlier downloader build; see project summary | **System clipboard, real third-party live batch collection, long-running stability, real rAF frame time, 4-hour/50,000-event and idle memory/CPU, WebKit XPC memory, and cooperative cancellation with a fully stalled server untested**; unsigned/unnotarized and rejected by Gatekeeper, no real double-click install; ffmpeg not bundled; Linux/Windows desktop GUI unverified |
| Platform registry (15) | Read-only yt-dlp `2026.12.12` support registry + 2026-12-27 compliance probe snapshot (`metadata_found` 6, `metadata_missing` 4, `skipped_robots` 5) | **Not proof of platform availability or coverage**; no extractor run, no login/Cookie used, no risk-control/paywall/region bypass; see [`docs/platform-coverage.md`](docs/platform-coverage.md) |
| CI / Release | GitHub Actions CI (`test` + `desktop`) passes on current `main`: Go format/vet/test/build, ruff, JSON contracts, Python tests, Rust fmt/model/host/loopback integration/WASM/shell compile checks; v0.5.4 is public as a GitHub prerelease with `litchi-download-0.5.4-macos-arm64-unsigned-unnotarized.dmg` and `SHA256SUMS.txt` | The release workflow is triggered only by `v*` tags and includes a gate, CI, an arm64 unsigned build with hidden WebView verification, independent asset recheck, and prerelease publication; it is explicitly unsigned/unnotarized for macOS arm64 and may be blocked by the system, with no Gatekeeper bypass guidance; signing/notarization, long-running visible foreground stability, and Windows/Linux desktop remain unverified |

## Security limitations

- No interception: no CA installation, no TLS interception/decryption, no system proxy modification, no third-party traffic capture; no bundled accounts/Cookies/secrets; no automatic default-browser cookie reading — only a user-selected local browser or cookie file is passed to local yt-dlp on an explicit resolve/download, and cookie contents are never read/printed/saved/uploaded/manifested/logged.
- Loopback only: MCP has no listener; REST is off by default and binds `127.0.0.1` only; the state directory is per-user (`0700`/`0600`), rejects symlinks, non-owned directories, and relative paths, and uses atomic writes; the AIHOT queue holds an exclusive file lock to reject concurrent writers.
- Minimal exposure: download output root is fixed by server startup parameters/env; APIs accept no arbitrary commands, file paths, or capture upstreams; logs record no tokens, query strings, request headers, or bodies.
- Original links and exports: media URLs are omitted unless `includeMediaUrls` is explicitly set and may contain temporary authorization parameters; desktop exports and opt-in local history store plaintext links on this machine (history is off by default). Do not share them publicly.
- Boundary reminder: once `--allow-network` is enabled explicitly, yt-dlp can still reach arbitrary `http`/`https` targets; this switch is for trusted local/desktop flows, not a sandbox; a compromised process under the same local account is outside the token protection model.

For the full security model, vulnerability reporting entry, and out-of-scope items, see [`SECURITY.md`](SECURITY.md).

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — architecture, compliance boundaries, contracts, stage status
- [`docs/PROJECT-SUMMARY.md`](docs/PROJECT-SUMMARY.md) — public v0.5.4 release status and current `main` development handoff
- [`docs/agent-integration.md`](docs/agent-integration.md) — Claude Code / Codex / Cursor MCP configuration, CLI and REST usage
- [`docs/platform-coverage.md`](docs/platform-coverage.md) — 15-platform registry, compliance probe evidence, Douyin boundaries and untested items
- [`docs/aihot-push.md`](docs/aihot-push.md) — AIHOT push environment variables, queue / state machine and limits
- [`docs/RELEASE-CHECKLIST.md`](docs/RELEASE-CHECKLIST.md) — historical v0.5.0 release-preparation checklist
- [`docs/macos-release-signing.md`](docs/macos-release-signing.md) — unsigned/unnotarized macOS arm64 technical-preview prerelease flow and safe-configuration checklist, fail-closed gates, CPython nested-signing/license/clean-macOS assessment (future signing path NOT RUN due to missing credentials)
- [`docs/DEVELOPMENT-LOG.md`](docs/DEVELOPMENT-LOG.md) — P0–P6, desktop, and security-hardening development/verification log
- [`desktop/README.md`](desktop/README.md) — Tauri 2 shell + Rust/WASM page, bridge permissions, build and tested/untested boundaries
- [`skills/litchi-download/SKILL.md`](skills/litchi-download/SKILL.md) — agent usage skill
- [`SECURITY.md`](SECURITY.md) — security policy, boundaries, and vulnerability reporting

## Upstream and license

- This project: Apache License 2.0, see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
- Upstream references: yt-dlp (The Unlicense, installed and called only as a pinned external dependency `2026.12.12`; no source copied); res-downloader (Apache-2.0, read-only research only; no code used).
