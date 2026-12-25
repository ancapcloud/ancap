"""Windows computer-help installer Python discovery."""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

INSTALLER = Path(__file__).resolve().parents[2] / "scripts" / "computer_help" / "install_client.ps1"


def _installer_text() -> str:
    return INSTALLER.read_text(encoding="utf-8")


def _installer_functions() -> str:
    text = _installer_text()
    start = text.index("function Write-AncapFail")
    end = text.index("function Test-AncapDocker")
    return text[start:end]


def _pwsh() -> str | None:
    for name in ("pwsh", "powershell"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _write_stub(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def test_windows_installer_does_not_index_python_args_as_a_string():
    text = _installer_text()
    assert "& $PythonArgs[0]" not in text
    assert "Invoke-AncapPython $PythonArgs" in text
    assert "function Test-AncapPythonRuntime" in text
    assert "sys.version_info >= (3, 8)" in text
    assert 'return @("python")' not in text
    assert "Microsoft Store alias did not provide a real Python runtime" in text
    assert 'Get-Command python -ErrorAction SilentlyContinue) {\n    return @("python")' not in text


def test_windows_installer_python_discovery_with_powershell(tmp_path):
    pwsh = _pwsh()
    if not pwsh:
        pytest.skip("PowerShell is not installed")

    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    if os.name == "nt":
        _write_stub(
            stub_dir / "py.cmd",
            "@echo No suitable Python runtime found 1>&2\r\n@exit /b 103\r\n",
        )
        _write_stub(
            stub_dir / "python.cmd",
            "@echo Python was not found 1>&2\r\n@exit /b 9009\r\n",
        )
    else:
        _write_stub(
            stub_dir / "py",
            "#!/bin/sh\necho 'No suitable Python runtime found' >&2\nexit 103\n",
        )
        _write_stub(
            stub_dir / "python",
            "#!/bin/sh\necho 'Python was not found' >&2\nexit 9009\n",
        )

    empty_local = tmp_path / "local"
    empty_pf = tmp_path / "pf"
    empty_local.mkdir()
    empty_pf.mkdir()
    real_python = shutil.which("python3") or shutil.which("python")
    assert real_python, "A real Python 3 is required for this test"

    harness = tmp_path / "discover.ps1"
    harness.write_text(
        "\n".join(
            [
                '$ErrorActionPreference = "Stop"',
                _installer_functions(),
                "$mode = $args[0]",
                "if ($mode -eq 'missing') {",
                "  $found = Get-AncapPythonArgs",
                "  if ($found) { throw 'stub Python was accepted' }",
                "  Write-Output 'MISSING_OK'",
                "  exit 0",
                "}",
                "if ($mode -eq 'unwrap') {",
                "  function Legacy-Return { return @('python') }",
                "  $legacy = Legacy-Return",
                "  if (-not ($legacy -is [string]) -or $legacy[0] -ne 'p') { throw 'expected PowerShell to unwrap a one-item python result' }",
                "  Invoke-AncapPython 'python3' @('-c', 'print(123)')",
                "  if ($LASTEXITCODE -ne 0) { throw 'string python args were not invoked as a command' }",
                "  Write-Output 'UNWRAP_OK'",
                "  exit 0",
                "}",
                "$found = Get-AncapPythonArgs",
                "if (-not $found) { throw 'real Python 3 was not discovered' }",
                "$argv = @(ConvertTo-AncapPythonArgList $found)",
                "if ($argv.Count -lt 1 -or $argv[0].Length -lt 2) { throw 'discovered Python command was not usable' }",
                "Invoke-AncapPython $found @('-c', 'import sys; raise SystemExit(0 if sys.version_info >= (3, 8) else 1)')",
                "if ($LASTEXITCODE -ne 0) { throw 'discovered Python did not run' }",
                "Write-Output ('FOUND=' + $argv[0])",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    def run(mode: str, path: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["PATH"] = path
        env["TEMP"] = str(tmp_path)
        env["TMP"] = str(tmp_path)
        env["LOCALAPPDATA"] = str(empty_local)
        env["ProgramFiles"] = str(empty_pf)
        env["ProgramFiles(x86)"] = str(empty_pf)
        return subprocess.run(
            [pwsh, "-NoProfile", "-File", str(harness), mode],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )

    missing = run("missing", str(stub_dir))
    assert missing.returncode == 0, missing.stderr + missing.stdout
    assert "MISSING_OK" in missing.stdout

    unwrap_path = os.pathsep.join([str(Path(real_python).parent), str(stub_dir), os.environ.get("PATH", "")])
    unwrap = run("unwrap", unwrap_path)
    assert unwrap.returncode == 0, unwrap.stderr + unwrap.stdout
    assert "UNWRAP_OK" in unwrap.stdout
    assert "123" in unwrap.stdout

    real_path = os.pathsep.join([str(stub_dir), str(Path(real_python).parent), os.environ.get("PATH", "")])
    found = run("real", real_path)
    assert found.returncode == 0, found.stderr + found.stdout
    assert "FOUND=" in found.stdout
    discovered = found.stdout.strip().split("FOUND=", 1)[1].splitlines()[0]
    assert Path(discovered).name.lower() not in {"py", "py.exe", "python", "python.exe"} or Path(discovered).exists()
    probe = subprocess.run(
        [discovered, "-c", "import sys; raise SystemExit(0 if sys.version_info >= (3, 8) else 1)"],
        check=False,
        capture_output=True,
        text=True,
    )
    if probe.returncode != 0:
        # py.exe needs a prefix; discovery may return the launcher path only when paired.
        argv_probe = subprocess.run(
            [pwsh, "-NoProfile", "-Command", f"& '{discovered}' -3 -c \"import sys; raise SystemExit(0 if sys.version_info >= (3, 8) else 1)\""],
            check=False,
            capture_output=True,
            text=True,
        )
        assert argv_probe.returncode == 0, found.stdout + probe.stderr + argv_probe.stderr
