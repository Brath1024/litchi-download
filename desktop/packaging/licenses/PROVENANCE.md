# Bundled third-party license provenance (macOS installer, technical preview 0.5.1)

This directory supplies license/notice texts that were missing from some Rust
crate archives, plus the license bundle published by python-build-standalone
for the bundled CPython runtime. Files were fetched from trusted upstream
repositories at the exact commits recorded by each crate's
`.cargo_vcs_info.json` (or the python-build-standalone release tag), and their
SHA-256 hashes are recorded below. No license text was invented or altered.

These files are copied into the installed app at
`Contents/Resources/licenses/` by `desktop/scripts/build-macos-installer.sh`.
Every external macOS Rust dependency in `Resources/licenses/Rust-dependencies.txt`
now has at least one non-empty license text file in
`Resources/licenses/rust-dependencies/<name>-<version>/`; the build and bundle
checks fail if any crate lacks license coverage.

## 1. Rust crates supplemented from upstream (13 crates)

The crate `Cargo.toml` files declare the licenses listed below. The crate
archives for 12 of these omitted license files; `plist` actually ships a file
spelled `LICENCE` (British spelling), which the build now copies via the
`LICENCE*` pattern and which is byte-identical to the upstream file below.

| Crate | Version | Declared license | Upstream license URL (pinned commit) | Local file | SHA-256 |
|---|---|---|---|---|---|
| alloc-stdlib | 0.3.0 | BSD-3-Clause | https://raw.githubusercontent.com/dropbox/rust-alloc-no-stdlib/0a81fd6928ea3b33c8cd484aa4575d50ffb98012/LICENSE | `rust/alloc-stdlib-0.3.0/LICENSE` | `c0c56f26d9c051cac4d200c34c84e7ae9aaa853e01a982a1df08b09931e518ae` |
| block2 | 0.6.2 | MIT | https://raw.githubusercontent.com/madsmtm/objc2/b4167b582b2f75f9a1be75495c41b765344fd03c/LICENSE.md | `rust/block2-0.6.2/LICENSE.md` | `7f976f7e9cb2d87df7230606feb932c3f21ac0e664045a775b600046ff850c54` |
| dispatch2 | 0.3.1 | Zlib OR Apache-2.0 OR MIT | https://raw.githubusercontent.com/madsmtm/objc2/8852b424193ca41602281b3d7540d7c8ed51e49a/LICENSE.md | `rust/dispatch2-0.3.1/LICENSE.md` | `7f976f7e9cb2d87df7230606feb932c3f21ac0e664045a775b600046ff850c54` |
| objc2 | 0.6.5 | MIT | https://raw.githubusercontent.com/madsmtm/objc2/d7d2fa23ceaa5e6096c923b081040e5d81b3b9df/LICENSE.md | `rust/objc2-0.6.5/LICENSE.md` | `7f976f7e9cb2d87df7230606feb932c3f21ac0e664045a775b600046ff850c54` |
| objc2-app-kit | 0.3.2 | Zlib OR Apache-2.0 OR MIT | https://raw.githubusercontent.com/madsmtm/objc2/7b1abfd750a2cacaea71d6a56ecfb83cb7de560b/LICENSE.md | `rust/objc2-app-kit-0.3.2/LICENSE.md` | `7f976f7e9cb2d87df7230606feb932c3f21ac0e664045a775b600046ff850c54` |
| objc2-core-foundation | 0.3.2 | Zlib OR Apache-2.0 OR MIT | https://raw.githubusercontent.com/madsmtm/objc2/7b1abfd750a2cacaea71d6a56ecfb83cb7de560b/LICENSE.md | `rust/objc2-core-foundation-0.3.2/LICENSE.md` | `7f976f7e9cb2d87df7230606feb932c3f21ac0e664045a775b600046ff850c54` |
| objc2-encode | 4.1.0 | MIT | https://raw.githubusercontent.com/madsmtm/objc2/8d214f5477365ffcbcbb7de058c86ed9a518efb7/LICENSE.md | `rust/objc2-encode-4.1.0/LICENSE.md` | `7f976f7e9cb2d87df7230606feb932c3f21ac0e664045a775b600046ff850c54` |
| objc2-exception-helper | 0.1.1 | Zlib OR Apache-2.0 OR MIT | https://raw.githubusercontent.com/madsmtm/objc2/8d214f5477365ffcbcbb7de058c86ed9a518efb7/LICENSE.md | `rust/objc2-exception-helper-0.1.1/LICENSE.md` | `7f976f7e9cb2d87df7230606feb932c3f21ac0e664045a775b600046ff850c54` |
| objc2-foundation | 0.3.2 | MIT | https://raw.githubusercontent.com/madsmtm/objc2/7b1abfd750a2cacaea71d6a56ecfb83cb7de560b/LICENSE.md | `rust/objc2-foundation-0.3.2/LICENSE.md` | `7f976f7e9cb2d87df7230606feb932c3f21ac0e664045a775b600046ff850c54` |
| objc2-quartz-core | 0.3.2 | Zlib OR Apache-2.0 OR MIT | https://raw.githubusercontent.com/madsmtm/objc2/7b1abfd750a2cacaea71d6a56ecfb83cb7de560b/LICENSE.md | `rust/objc2-quartz-core-0.3.2/LICENSE.md` | `7f976f7e9cb2d87df7230606feb932c3f21ac0e664045a775b600046ff850c54` |
| objc2-web-kit | 0.3.2 | Zlib OR Apache-2.0 OR MIT | https://raw.githubusercontent.com/madsmtm/objc2/7b1abfd750a2cacaea71d6a56ecfb83cb7de560b/LICENSE.md | `rust/objc2-web-kit-0.3.2/LICENSE.md` | `7f976f7e9cb2d87df7230606feb932c3f21ac0e664045a775b600046ff850c54` |
| plist | 1.11.0 | MIT | https://raw.githubusercontent.com/ebarnard/rust-plist/4c6c22204cdf655e1c5bf5ea9d59118d8fb77330/LICENCE | `rust/plist-1.11.0/LICENCE` | `5b0ae40d1a35f7ae6591a28e44771240e6a88cb03a66c9189a45b9681639b466` |
| selectors | 0.41.0 | MPL-2.0 | https://www.mozilla.org/media/MPL/2.0/index.txt | `rust/selectors-0.41.0/LICENSE-MPL-2.0.txt` | `3f3d9e0024b1921b067d6f7f88deb4a60cbe7a78e76c64e3f1d7fc3b779b9d04` |

Notes:

- `objc2` repository `LICENSE.md` states that `objc2`, `block2`,
  `objc2-foundation`, and `objc2-encode` are MIT, and the other crates are
  trio-licensed `Zlib OR Apache-2.0 OR MIT`. The same upstream text is included
  verbatim for every objc2-family crate. It also contains the upstream note
  that these crates are derived from Apple SDKs and mentions the Xcode license;
  that note is preserved unmodified for transparency (legal review item, not a
  missing license text).
- `selectors` has no LICENSE file in the pinned Servo/stylo commit tree (checked
  via GitHub tree API); its `Cargo.toml` declares `MPL-2.0`, and the official
  Mozilla MPL-2.0 text is supplied above. Source availability is documented in
  `SOURCE-OFFERS.md`.
- All Rust dependency versions are pinned by `desktop/Cargo.lock` (copied as
  `Resources/licenses/Rust-Cargo.lock.txt`); declared license identifiers and
  all crate versions are in `Resources/licenses/Rust-dependencies.txt`.

## 2. Bundled CPython runtime (python-build-standalone 20261026)

- Runtime origin: uv-managed CPython 3.12.16 arm64 (`BUILD` file content
  `20261026`), corresponding to python-build-standalone upstream release tag
  `20261026` (commit `fa506e0858ac9f2cc5b289c137b888a2aa24d1ee`).
- Upstream release asset:
  `cpython-3.12.16+20261026-aarch64-apple-darwin-install_only.tar.gz`,
  25,172,086 bytes, SHA-256
  `fbf4afef53c2a6b72bb741bc06d5671a9dfaf87bd84e5aa73ac9b3d0d589f14e`
  (GitHub release asset digest at tag 20261026).
- Upstream license bundle at commit
  `fa506e0858ac9f2cc5b289c137b888a2aa24d1ee`
  (`https://github.com/astral-sh/python-build-standalone/tree/fa506e0858ac9f2cc5b289c137b888a2aa24d1ee`),
  copied under `cpython-3.12.16-python-build-standalone-20261026/`:
  `LICENSE`, `LICENSE.cpython.txt`, `LICENSE.openssl-3.txt`,
  `LICENSE.sqlite.txt`, `LICENSE.expat.txt`, `LICENSE.libffi.txt`,
  `LICENSE.liblzma.txt`, `LICENSE.bzip2.txt`, `LICENSE.zlib.txt`,
  `LICENSE.zlib-ng.txt`, `LICENSE.zstd.txt`, `LICENSE.bdb.txt`,
  `LICENSE.mpdecimal.txt`, `LICENSE.ncurses.txt`, `LICENSE.libedit.txt`,
  `LICENSE.libuuid.txt`, `LICENSE.libX11.txt`, `LICENSE.libXau.txt`,
  `LICENSE.libxcb.txt`, `LICENSE.tcl.txt`, `LICENSE.tix.txt`, and
  `python-licenses.rst` (full upstream license descriptions).
- The installed app also keeps CPython's own runtime license text at
  `Resources/licenses/CPython-3.12.16-LICENSE.txt` and
  `Resources/python/lib/python3.12/LICENSE.txt` (SHA-256
  `3b2f81fe21d181c499c59a256c8e1968455d6689d269aa85373bfb6af41da3bf`).
  The bundled runtime links only system macOS libraries dynamically; statically
  built components (e.g. OpenSSL 3.5.9, SQLite 3.53.1, expat, libffi, lzma,
  bzip2, mpdecimal) are covered by the upstream license bundle above.
- The app build removes Tcl/Tk, pip/venv, headers and unused `libpython`
  dylib; the full upstream license bundle is included regardless for
  completeness and attribution.

## 3. yt-dlp 2026.12.12

- Installed from PyPI as pinned external dependency `yt-dlp==2026.12.12`
  with `--no-deps` (no optional extras or runtime dependencies installed;
  `Resources/site-packages/` contains only `yt_dlp` and its `.dist-info`).
- `yt_dlp-2026.12.12.dist-info/METADATA` declares
  `License-Expression: Unlicense` and `License-File: LICENSE`.
- License text is copied to
  `Resources/licenses/yt-dlp-2026.12.12-UNLICENSE.txt` (SHA-256
  `7e12e5df4bae12cb21581ba157ced20e1986a0508dd10d0e8a4ab9a4cf94e85c`);
  upstream: https://github.com/yt-dlp/yt-dlp (The Unlicense).
- Optional extras listed in metadata (`curl-cffi`, `certifi`, `mutagen`,
  `pycryptodomex`, `requests`, `urllib3`, `websockets`, `yt-dlp-ejs`, etc.) are
  not installed and not bundled.

## 4. Other bundled/project components

- Project `litchi-download`: Apache-2.0 (`LICENSE` copied to
  `Resources/licenses/litchi-download-LICENSE.txt`; `NOTICE` copied to
  `Resources/licenses/litchi-download-NOTICE.txt`).
- `res-downloader`: Apache-2.0, only read for research; no code copied or
  bundled.
- `ffmpeg` / `ffprobe`: not bundled; no ffmpeg binaries or libraries are
  present in the package (single-file download works without them; stream
  merging requires a user-installed ffmpeg on PATH).
- Go capture service: not bundled in the macOS app; `go list -m all` contains
  only this module (no third-party Go modules).
