"""Keep the legacy PQC mitigation tied to verified, unchanged portable sources."""
import hashlib
import json
from pathlib import Path
import tomllib

ROOT = Path(__file__).resolve().parents[2]
VENDOR = ROOT / "ACP-crypto/vendor/pqcrypto-dilithium-portable"


def test_portable_sources_match_verified_registry_archive():
    provenance = json.loads((VENDOR / "PROVENANCE.json").read_text())
    assert provenance["registry_archive_sha256"] == "685de0fa68c6786559d5fcdaa414f0cd68ef3f5d162f61823bd7424cd276726f"
    hashes = json.loads((VENDOR / "UPSTREAM_PORTABLE_SHA256.json").read_text())
    files = {p.relative_to(VENDOR).as_posix(): p for p in VENDOR.rglob("*")
             if p.is_file() and (p.suffix in (".c", ".h") or p.name == "LICENSE")}
    assert set(files) == set(hashes)
    for name, source in files.items():
        assert hashlib.sha256(source.read_bytes()).hexdigest() == hashes[name], name
    assert {p.name for p in (VENDOR / "pqclean/crypto_sign").glob("*/*")} == {"clean"}


def test_workspace_resolves_fixed_curve_and_portable_dilithium():
    manifest = tomllib.loads((ROOT / "ACP-crypto/acp-crypto/Cargo.toml").read_text())
    pqc = manifest["dependencies"]["pqcrypto-dilithium"]
    assert pqc["package"] == "ancap-pqcrypto-dilithium-portable"
    assert pqc["default-features"] is False
    assert pqc["features"] == ["std"]
    packages = tomllib.loads((ROOT / "ACP-crypto/Cargo.lock").read_text())["package"]
    assert not any(p["name"] == "pqcrypto-dilithium" for p in packages)
    curves = [p for p in packages if p["name"] == "curve25519-dalek"]
    assert curves
    assert all(tuple(map(int, p["version"].split(".")[:2])) >= (5, 1) for p in curves)
