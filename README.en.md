# litchi-download

English | [简体中文](README.md)

**An open-source technical reference implementation for lawful, authorized content workflows**: a unified Python core wraps yt-dlp (an external dependency; no source copied) and exposes it through thin CLI, stdio MCP, and loopback-only REST + OpenAPI adapters, with a Tauri 2 shell + Rust/WASM desktop frontend, a Go capture service limited to an **explicitly authorized loopback HTTP test source on this machine**, and an AIHOT push client that defaults to dry-run.

> **Technical preview (0.5.4, release candidate, unpublished)**: builds on 0.5.3 with user-facing flow fixes: after download completion the UI shows the save location with a "Reveal in Finder" entry; failure, cookie-required, access-denied, cancel, and network errors map to actionable Chinese messages; failed downloads and failed resolves can be retried without re-pasting the URL; resolve/download in-progress states are explicit; and release packaging retries transient `hdiutil create ... Resource busy` a bounded number of times without relaxing validation. The final unsigned/unnotarized candidate DMG was built locally and launched from an isolated install directory (36,831,239 bytes, SHA-256 `7a4b60648d737780790600903889672d99f182873fe28dfe27de1ccb3196e406`); visible first launch, 404 resolve retry, resolve/download, Finder reveal, batch queue, cancel, offline recovery/retry, duplicate downloads, and `⌘Q` cleanup passed. Playback was verified on a same-version candidate with one synthetic file and one approved public sample (1080p / 37,973,645 bytes; temporary media deleted); the final DMG repeated all visible main paths without downloading the public media again. **No tag was created, nothing was published, and `/Applications` was not replaced; real frame time, long-run stability, and Windows/Linux GUI remain untested.**

> ⚠️ For lawful, authorized content and technical research only. Respect target-platform terms, robots rules, and copyright law; **do not use it to bypass DRM, paywalls, CAPTCHAs, risk controls, or access controls**. The repository contains no accounts, cookies, or secrets. Automated verification uses only local loopback synthetic media and fixtures; no third-party media is downloaded.

## Why this exists / capability overview

- **One core, thin adapters**: CLI, stdio MCP (11 fixed tools), and loopback-only REST + OpenAPI (11 routes) call the same Python core operations and share one set of JSON contracts.
- **Strict by default**: REST is off by default and binds `127.0.0.1` only; URL resolve, formats, and download entry points are disabled by default in MCP/REST (`network_disabled`) and require the operator to pass `--allow-network` explicitly for trusted local/desktop flows; MCP `push_to_aihot` is forced to dry-run only.
- **Bounded local capture**: the Go capture service is disabled by default and starts only with explicit `--enable` + an explicit loopback `http://` upstream + a session token; its data plane is a fixed-upstream restricted reverse proxy that requires the session token and validates Host/Origin. **No CA installation, no TLS interception/decryption, no system proxy modification, and no third-party traffic capture.**
- **Same-stack desktop**: a Tauri 2 shell + a page written in Rust and compiled to WASM (no TypeScript / React), calling only the fixed loopback core through seven typed IPC commands.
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
LITCHI_CAPTURE_BIN="$PWD/../capture/bin/litchi-capture" PYTHONPATH=src .venv/bin/python -m unittest discover -s tests   # 60 local loopback/defensive regression tests
```

Isolated toolchain setup, headless build/tests, and manual run steps for the desktop are in [`desktop/README.md`](desktop/README.md).

## Architecture

```text
┌──────────────────────────────────────────────────────────────┐
│ Desktop UI: Tauri 2 shell + Rust/WASM page (desktop/)       │
│ 7 typed IPC commands → fixed loopback core (Bearer token stays in host) │
└──────────────────────────────┬───────────────────────────────┘
                               │ local loopback HTTP/JSON
┌──────────────────────────────▼───────────────────────────────┐
│ Thin adapters: CLI │ stdio MCP (11 tools) │ loopback REST + OpenAPI (11 routes) │
│                AIHOT push client (dry-run default; MCP dry-run only) │
└──────────────────────────────┬───────────────────────────────┘
                               │ same core operations and JSON contracts
┌──────────────────────────────▼───────────────────────────────┐
│ Unified Python core (core/)                                  │
│ resolve/formats/download/jobs/cancel/platforms/capture/AIHOT/health │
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
- **stdio MCP**: `python -m litchi_download mcp --output-dir <abs-dir>`; explicitly launched by the MCP client, no network listener, 11 fixed tools with `additionalProperties: false` schemas; URL network tools are disabled by default (enabled only with explicit `--allow-network`), `push_to_aihot` is dry-run only, and `sniff_start` takes no arguments and uses only the operator-configured `LITCHI_CAPTURE_UPSTREAM`. Claude Code / Codex / Cursor configuration is in [`docs/agent-integration.md`](docs/agent-integration.md); the agent skill is in [`skills/litchi-download/SKILL.md`](skills/litchi-download/SKILL.md).
- **Loopback-only REST + OpenAPI**: disabled by default; requires `LITCHI_REST_TOKEN` (≥32 non-whitespace chars) + `serve --enable --port <PORT> --output-dir <abs-dir>`; binds `127.0.0.1` only, validates `Host` / `Origin`, Bearer auth on every route; `/v1/resolve`, `/v1/formats`, and `/v1/downloads` return `403 network_disabled` by default and require explicit `--allow-network` for trusted local/desktop flows. OpenAPI 3.1 contract in [`contracts/openapi.json`](contracts/openapi.json) and `GET /openapi.json`.
- **AIHOT push**: `aihot push --dry-run --json < items.json` previews only by default; `--send` performs a real push, with destination and token coming only from local environment variables `LITCHI_AIHOT_BASE_URL` / `LITCHI_AIHOT_INGEST_TOKEN`; MCP `push_to_aihot` is dry-run only. See [`docs/aihot-push.md`](docs/aihot-push.md).

### Desktop (`desktop/`)

- Tauri 2 shell + Rust/WASM page; the production host exposes only seven typed commands: `core_health` / `resolve_link` / `submit_download` / `cancel_job` / `queue_page` / `pick_cookie_file` / `reveal_download`; no shell / fs / http / opener plugins, strict CSP, and `LITCHI_REST_TOKEN` stays in the host process.
- Calls only the fixed loopback core (`LITCHI_DESKTOP_CORE_URL`, default `http://127.0.0.1:8765`, only `http://127.0.0.1:<port>` allowed); the manually started core must explicitly add `--allow-network` before it can resolve/download URLs.
- Implements link resolution, explicit cookie source selection, format selection, explicit resolve/download in-progress states, download progress with queue cancellation, actionable Chinese error messages, one-click retry for failed downloads/resolves, Reveal in Finder after completion, empty/error states, and host pagination + virtual list; headless build/tests and hidden-window native WKWebView real-IPC verification pass (**no visible window is shown**). Build steps, isolated toolchain, manual run (which does show an app window), and untested items are in [`desktop/README.md`](desktop/README.md).

## Verified / unverified matrix

| Area | Verified (local / CI) | Unverified / boundaries |
|---|---|---|
| Python core + CLI | 102 local loopback/defensive regression tests pass (skipped=8; includes failure-classification, job-error, and anonymous Douyin public-page fixture regressions); clean virtualenv install of `yt-dlp==2026.12.12` resolves/downloads local synthetic media and produces a manifest with SHA-256; one owner-provided public video was tested anonymously (1080p / 37,973,645 bytes; temporary media deleted; see `docs/douyin-public-ssr-2026-12-28.md`) | No other third-party platform extractor has been run and no other third-party media downloaded; Douyin image-text note returns `unsupported_note`; Kuaishou unsupported |
| Adapters (MCP / REST / AIHOT) | Loopback tests for 11 MCP tools and 11 REST routes, Bearer auth, Host/Origin checks, URL network disabled by default, MCP AIHOT forced dry-run; AIHOT verified with dry-run and a local dedicated test HTTP server only | Public-network / multi-client load tests and official SDK interop untested; no write request to a real AIHOT instance; Windows/Linux lock semantics untested |
| Go loopback capture | `gofmt`/`go vet`/`go test`/build pass; local loopback synthetic media + session token + Host/Origin/limits/stop-release verified | Local loopback plain `http://` only; HTTPS upstream, external targets, CONNECT, third-party traffic, Linux/Windows runtime untested; no CA, no TLS interception/decryption |
| Desktop frontend | model 9 / host 2 / loopback integration 1 / shell 3 pass; hidden native WKWebView 0.5.4 history 3/3 (542.7ms p50 startup, 217–376ms download, 124–235ms cancel) and final candidate DMG 11/11 (1073.28ms hidden startup, 123ms download, 233ms cancel, failure retry, no lingering core); the final DMG's visible foreground run exercised first launch, invalid input, resolve, download, Finder reveal, batch queue, cancel, offline recovery/retry, two independent duplicate downloads, and 404 resolve retry; app and bundled core both exit after `⌘Q`; QuickTime played one synthetic file and one approved public sample on a same-version functional candidate | **Real rAF frame time, 4-hour/50,000-event and idle memory/CPU, WebKit XPC memory, and cooperative cancellation with a fully stalled server untested**; unsigned/unnotarized, rejected by Gatekeeper, unpublished, no real double-click install; ffmpeg not bundled; Linux/Windows desktop GUI unverified |
| Platform registry (15) | Read-only yt-dlp `2026.12.12` support registry + 2026-12-27 compliance probe snapshot (`metadata_found` 6, `metadata_missing` 4, `skipped_robots` 5) | **Not proof of platform availability or coverage**; no extractor run, no login/Cookie used, no risk-control/paywall/region bypass; see [`docs/platform-coverage.md`](docs/platform-coverage.md) |
| CI / Release | Candidate-branch GitHub Actions CI (`test` + `desktop`) passed: Go format/vet/test/build, ruff, JSON contracts, 60 Python tests, Rust fmt/model/host/loopback integration/WASM/shell compile checks; PR #2 adds credential-free gate/prerelease negative tests, unsigned pruned pkg build and hidden WebView 11/11 verification, clean-macOS compatibility/license/hash checks and static workflow assertions (latest branch CI results follow PR #2 checks) | Release workflow is triggered only by `v*` tags and **has never been triggered**; it is now a GitHub prerelease flow: gate (version/tag, tag commit merged into main, idempotent skip on existing Release, stale draft fails) → CI → arm64 `build-macos` (no Secrets; `--unsigned-prerelease` build + `verify-macos-prerelease.sh` + hidden WKWebView first-launch/resolve/synthetic-media/cancel verification; uploads `.pkg`/`SHA256SUMS.txt`) → `verify-macos-artifact` (independent hash/unsigned-label/bundle-compatibility/license recheck) → `release` (draft prerelease→download-verify assets→publish; deletes draft on failure; prevents early source-only releases/duplicates); explicitly labeled unsigned/unnotarized, macOS arm64, system may block, no Gatekeeper bypass guidance; no tag, no Release, no published artifacts; package not uploaded; macOS build/hidden verification not in PR CI; Windows not covered |

## Security limitations

- No interception: no CA installation, no TLS interception/decryption, no system proxy modification, no third-party traffic capture; no bundled accounts/Cookies/secrets; no automatic default-browser cookie reading — only a user-selected local browser or cookie file is passed to local yt-dlp on an explicit resolve/download, and cookie contents are never read/printed/saved/uploaded/manifested/logged.
- Loopback only: MCP has no listener; REST is off by default and binds `127.0.0.1` only; the state directory is per-user (`0700`/`0600`), rejects symlinks, non-owned directories, and relative paths, and uses atomic writes; the AIHOT queue holds an exclusive file lock to reject concurrent writers.
- Minimal exposure: download output root is fixed by server startup parameters/env; APIs accept no arbitrary commands, file paths, or capture upstreams; logs record no tokens, query strings, request headers, or bodies.
- Boundary reminder: once `--allow-network` is enabled explicitly, yt-dlp can still reach arbitrary `http`/`https` targets; this switch is for trusted local/desktop flows, not a sandbox; a compromised process under the same local account is outside the token protection model.

For the full security model, vulnerability reporting entry, and out-of-scope items, see [`SECURITY.md`](SECURITY.md).

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — architecture, compliance boundaries, contracts, stage status
- [`docs/agent-integration.md`](docs/agent-integration.md) — Claude Code / Codex / Cursor MCP configuration, CLI and REST usage
- [`docs/platform-coverage.md`](docs/platform-coverage.md) — 15-platform registry, compliance probe evidence, Douyin boundaries and untested items
- [`docs/aihot-push.md`](docs/aihot-push.md) — AIHOT push environment variables, queue / state machine and limits
- [`docs/RELEASE-CHECKLIST.md`](docs/RELEASE-CHECKLIST.md) — release checklist, gaps, and completion order (technical preview, not released)
- [`docs/macos-release-signing.md`](docs/macos-release-signing.md) — unsigned/unnotarized macOS arm64 technical-preview prerelease flow and safe-configuration checklist, fail-closed gates, CPython nested-signing/license/clean-macOS assessment (future signing path NOT RUN due to missing credentials)
- [`docs/DEVELOPMENT-LOG.md`](docs/DEVELOPMENT-LOG.md) — P0–P6, desktop, and security-hardening development/verification log
- [`desktop/README.md`](desktop/README.md) — Tauri 2 shell + Rust/WASM page, bridge permissions, build and tested/untested boundaries
- [`skills/litchi-download/SKILL.md`](skills/litchi-download/SKILL.md) — agent usage skill
- [`SECURITY.md`](SECURITY.md) — security policy, boundaries, and vulnerability reporting

## Upstream and license

- This project: Apache License 2.0, see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
- Upstream references: yt-dlp (The Unlicense, installed and called only as a pinned external dependency `2026.12.12`; no source copied); res-downloader (Apache-2.0, read-only research only; no code used).
