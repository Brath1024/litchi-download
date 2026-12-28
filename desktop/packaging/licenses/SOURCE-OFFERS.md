# MPL-2.0 corresponding source availability

This app bundle includes unmodified binaries compiled from the following
Mozilla Public License 2.0 (MPL-2.0) crates pinned by `Cargo.lock`. The
corresponding source code for each MPL-2.0-covered crate is available from the
public crate archive and the pinned upstream commit listed below, at no charge,
for as long as this distribution is available. The license text is included in
the app under `Resources/licenses/rust-dependencies/<name>-<version>/`; for
`selectors` the official MPL-2.0 text is also supplied at
`Resources/licenses/rust-dependencies/selectors-0.41.0/LICENSE-MPL-2.0.txt`.

| Crate | Version | Cargo.lock SHA-256 | Source archive (crates.io) | Upstream repository / pinned commit |
|---|---|---|---|---|
| cssparser | 0.38.0 | `11119743ad110e8c1bdccd930d7f5c30c99e5fc76a7b63ec9807e84eef0c5f59` | https://static.crates.io/crates/cssparser/cssparser-0.38.0.crate | https://github.com/servo/rust-cssparser/tree/d128a90e1203fc4afb959420d6dc5e24f77a3191 |
| cssparser-macros | 0.7.1 | `d045de693cb712d0b22c6a64be5b953f67b3ce00ab5ad3dd5d8b441886ab8e1a` | https://static.crates.io/crates/cssparser-macros/cssparser-macros-0.7.1.crate | https://github.com/servo/rust-cssparser/tree/d128a90e1203fc4afb959420d6dc5e24f77a3191/macros |
| dtoa-short | 0.3.5 | `cd1511a7b6a56299bd043a9c167a6d2bfb37bf84a6dfceaba651168adfb43c87` | https://static.crates.io/crates/dtoa-short/dtoa-short-0.3.5.crate | https://github.com/upsuper/dtoa-short/tree/2d905cdb8b2e08163dc0d015f529877fe657b4ef |
| option-ext | 0.2.0 | `04744f49eae99ab78e0d5c0b603ab218f515ea8cfe5a456d7629ad883a3b6e7d` | https://static.crates.io/crates/option-ext/option-ext-0.2.0.crate | https://github.com/soc/option-ext/tree/272f22fc9ea1ac6b08f01704af52c4ac338df4e2 |
| selectors | 0.41.0 | `8322aebea94a6cc288ff884e8a49bdbceef60206c400c6c46d22e62fc4fd91a6` | https://static.crates.io/crates/selectors/selectors-0.41.0.crate | https://github.com/servo/stylo/tree/34d25f741765a0bdb894f8271852e633299352d8/selectors |

- These crate sources are used unmodified; no litchi-download patches are
  applied to the MPL-2.0 crates (only the generic Cargo lockfile/build process).
- The pinned commit for each crate is recorded in the crate archive's
  `.cargo_vcs_info.json`; the Cargo.lock checksums above match the exact crate
  archives used to build this package.
- MPL-2.0 license text for `selectors` was supplied from
  https://www.mozilla.org/media/MPL/2.0/index.txt (the Servo/stylo commit tree
  at the pinned commit has no standalone LICENSE file for `selectors`; its
  `Cargo.toml` declares `license = "MPL-2.0"`). Other MPL-2.0 crate archives
  already shipped their own license files, which are copied unchanged.
- File names, versions and license identifiers for all 218 external macOS Rust
  crates are recorded in `Resources/licenses/Rust-dependencies.txt`; source
  provenance for the 13 crates whose archives lacked license files and for the
  CPython runtime is in `Resources/licenses/PROVENANCE.md`.
