import subprocess
import sys
from pathlib import Path

import pytest

from scripts import compute_node_run as runner


def _write_profile(path: Path, token: str = "t" * 32) -> None:
    script = f"""
$cfg = @{{
  api = 'https://example.test'
  node = '11111111-1111-1111-1111-111111111111'
  token = (ConvertFrom-SecureString (ConvertTo-SecureString '{token}' -AsPlainText -Force))
  trial = $false
  qwen = $true
  provider = $true
}}
$secret = ConvertTo-SecureString -String ($cfg | ConvertTo-Json -Compress) -AsPlainText -Force
ConvertFrom-SecureString $secret | Set-Content -LiteralPath '{path}' -Encoding ASCII
"""
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", script],
        check=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI")
def test_load_profile_and_env(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    folder = tmp_path / "ANCAP" / "Compute"
    folder.mkdir(parents=True)
    _write_profile(folder / "Local.dpapi")
    cfg = runner.load_profile("Local")
    assert cfg["api"] == "https://example.test"
    assert cfg["node"] == "11111111-1111-1111-1111-111111111111"
    assert cfg["token"] == "t" * 32
    runner.apply_env("Local", cfg)
    assert runner.os.environ["ANCAP_QWEN"] == "1"
    assert runner.os.environ["ANCAP_PC_PROVIDER"] == "1"
    assert runner.os.environ["ANCAP_SERVER_CPU"] == "0"
    runner.apply_env("Server", cfg)
    assert runner.os.environ["ANCAP_QWEN"] == "0"
    assert runner.os.environ["ANCAP_SERVER_CPU"] == "1"


def test_unknown_profile():
    try:
        runner.load_profile("Other")
    except ValueError as exc:
        assert "Unknown profile" in str(exc)
    else:
        raise AssertionError("expected ValueError")
