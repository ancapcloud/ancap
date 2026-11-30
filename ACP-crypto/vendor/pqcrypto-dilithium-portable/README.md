# ANCAP portable legacy Dilithium compatibility fork

Private local fork of `pqcrypto-dilithium` 0.5.0, upstream commit
`2ba2d2a859c38270c9c1cd3adff8c02a1a9b0719`. Original wrapper license:
MIT OR Apache-2.0, author Thom Wiggers and rustpq contributors; see the original
`UPSTREAM_README.md` and `Cargo.toml.orig`. Each retained PQClean implementation
keeps its own upstream LICENSE and source notices.

RUSTSEC-2026-0593 describes non-conforming verification in the AVX2 backend and
recommends disabling that feature. This fork includes only the unchanged CLEAN
implementations. AVX2/AArch64 implementation directories are absent; both build
and Rust guards reject vector-backend features or enabling cfg flags. The public
Rust API, key sizes and pre-standard Dilithium signature format are preserved.
This is not a migration to standardized ML-DSA.

`PROVENANCE.json` records the registry archive checksum, verified against the
previous published lockfile. `UPSTREAM_PORTABLE_SHA256.json` records all retained
C/header/license hashes, independently compared with that verified archive.
Tests reject modified or additional portable sources. The Rust build compiles
only those portable directories. Existing wallet/keystore/signature compatibility
tests remain required.

The new package name and version metadata identify a local fork, not a patched
upstream release. Registry vulnerability scanners do not assess local fork code;
the mitigation relies on excluding the affected implementation and enforcing the
portable build, not on interpreting a zero-advisory registry result as proof.
Replace with a separately reviewed maintained compatible implementation when
available. Advisory: https://rustsec.org/advisories/RUSTSEC-2026-0593.html
