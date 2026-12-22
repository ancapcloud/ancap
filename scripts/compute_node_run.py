"""Hidden Windows startup for a compute-node profile. Run with pythonw."""

from __future__ import annotations

import argparse
import binascii
import ctypes
import ctypes.wintypes
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

PROFILES = ("Local", "Server")


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", ctypes.wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def profile_dir() -> Path:
    return Path(os.environ["LOCALAPPDATA"]) / "ANCAP" / "Compute"


def unprotect_powershell_secure_string(hex_blob: str) -> str:
    raw = binascii.unhexlify(hex_blob.strip())
    blob_in = DATA_BLOB(
        len(raw),
        ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char)),
    )
    blob_out = DATA_BLOB()
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    if not crypt32.CryptUnprotectData(
        ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
    ):
        raise OSError("DPAPI decrypt failed")
    try:
        data = ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)
    return data.decode("utf-16-le").rstrip("\x00")


def load_profile(profile: str) -> dict:
    if profile not in PROFILES:
        raise ValueError("Unknown profile")
    path = profile_dir() / f"{profile}.dpapi"
    cfg = json.loads(unprotect_powershell_secure_string(path.read_text(encoding="ascii")))
    token = unprotect_powershell_secure_string(cfg["token"])
    if not token or len(token) < 30:
        raise ValueError("Invalid node token")
    cfg["token"] = token
    return cfg


def apply_env(profile: str, cfg: dict) -> None:
    os.environ["ANCAP_API"] = str(cfg["api"])
    os.environ["ANCAP_NODE_ID"] = str(cfg["node"])
    os.environ["ANCAP_NODE_TOKEN"] = str(cfg["token"])
    os.environ["ANCAP_ISOLATED"] = "1"
    os.environ["ANCAP_SERVER_CPU"] = "1" if profile == "Server" else "0"
    os.environ["ANCAP_QWEN"] = "1" if profile == "Local" and cfg.get("qwen") else "0"
    os.environ["ANCAP_PC_PROVIDER"] = (
        "1" if profile == "Local" and cfg.get("provider") is True else "0"
    )
    os.environ["ANCAP_AI_TRIAL"] = "1" if cfg.get("trial") else "0"


def attach_log(profile: str) -> None:
    folder = profile_dir()
    folder.mkdir(parents=True, exist_ok=True)
    log = open(folder / f"{profile}.log", "a", encoding="utf-8", buffering=1)
    sys.stdout = log
    sys.stderr = log
    print(f"{datetime.now(timezone.utc).isoformat()} start {profile}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=PROFILES, required=True)
    args = parser.parse_args(argv)
    attach_log(args.profile)
    try:
        apply_env(args.profile, load_profile(args.profile))
        from scripts.compute_agent import main as agent_main

        agent_main()
        return 0
    except Exception as exc:
        print(f"{datetime.now(timezone.utc).isoformat()} failed: {type(exc).__name__}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
