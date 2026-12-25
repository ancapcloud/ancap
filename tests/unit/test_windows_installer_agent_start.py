"""Windows computer-help installer agent start and stop."""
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


def _installer_start_functions() -> str:
    text = _installer_text()
    fail_start = text.index("function Write-AncapFail")
    fail_end = text.index("function Update-AncapPath")
    start = text.index("function Invoke-AncapSchtasks")
    end = text.index('Write-Host "========================================"')
    return text[fail_start:fail_end] + "\n" + text[start:end]


def _pwsh() -> str | None:
    for name in ("pwsh", "powershell"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _write_stub(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def test_windows_installer_does_not_claim_start_without_checking():
    text = _installer_text()
    assert "schtasks /End /TN $TaskName | Out-Null" not in text
    assert "schtasks /Delete /TN $TaskName /F | Out-Null" not in text
    assert "schtasks /Create /TN $TaskName /SC ONLOGON" not in text
    assert "function Invoke-AncapSchtasks" in text
    assert "function Test-AncapAgentRunning" in text
    assert "The ANCAP agent did not start. It is not running in the background." in text
    assert "if (-not $running)" in text
    running_at = text.index('Write-Host "ANCAP agent is running in the background. You can close this window."')
    check_at = text.index("if (-not $running)")
    assert check_at < running_at
    assert "& schtasks /Query /TN `$TaskName 2>&1" in text


def test_windows_installer_agent_start_with_powershell(tmp_path):
    pwsh = _pwsh()
    if not pwsh:
        pytest.skip("PowerShell is not installed")

    stub_dir = tmp_path / "stubs"
    stub_dir.mkdir()
    dest = tmp_path / "ANCAP"
    dest.mkdir()
    (dest / "start-agent.ps1").write_text("# start\n", encoding="utf-8")
    startup = tmp_path / "Startup" / "ANCAP start-agent.cmd"
    log = tmp_path / "schtasks.log"

    stub_body_unix = """#!/bin/sh
echo "$@" >> "{log}"
cmd="$1"
if [ "$cmd" = "/Query" ] || [ "$cmd" = "/End" ] || [ "$cmd" = "/Delete" ]; then
  echo "ERROR: The system cannot find the file specified." >&2
  exit 1
fi
if [ "$cmd" = "/Create" ]; then
  echo "ERROR: Access is denied." >&2
  exit 1
fi
exit 0
""".format(log=log)
    stub_body_win = """@echo off
echo %* >> "{log}"
if /I "%~1"=="/Query" goto missing
if /I "%~1"=="/End" goto missing
if /I "%~1"=="/Delete" goto missing
if /I "%~1"=="/Create" goto denied
exit /b 0
:missing
echo ERROR: The system cannot find the file specified. 1>&2
exit /b 1
:denied
echo ERROR: Access is denied. 1>&2
exit /b 1
""".format(log=log)

    if os.name == "nt":
        _write_stub(stub_dir / "schtasks.cmd", stub_body_win)
    else:
        _write_stub(stub_dir / "schtasks", stub_body_unix)

    harness = tmp_path / "start.ps1"
    harness.write_text(
        "\n".join(
            [
                '$ErrorActionPreference = "Stop"',
                _installer_start_functions(),
                "$Dest = $args[0]",
                "$StartupFile = $args[1]",
                '$TaskName = "ANCAP start agent"',
                "$mode = $args[2]",
                "$script:AgentUp = $false",
                "function Get-CimInstance { param($ClassName) @() }",
                "function Start-Sleep { param($Seconds) }",
                "function Start-Process {",
                "  if ($mode -eq 'started') { $script:AgentUp = $true }",
                "}",
                "function Test-AncapAgentRunning { return [bool]$script:AgentUp }",
                "try {",
                "  Start-AncapAgentBackground",
                "  if ($mode -eq 'failed') { throw 'failed start was reported as success' }",
                "  Write-Output 'START_OK'",
                "  exit 0",
                "} catch {",
                "  if ($mode -eq 'failed') {",
                "    Write-Output ('START_FAILED=' + $_.Exception.Message)",
                "    exit 0",
                "  }",
                "  throw",
                "}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["PATH"] = os.pathsep.join([str(stub_dir), env.get("PATH", "")])
    env["TEMP"] = str(tmp_path)
    env["TMP"] = str(tmp_path)

    def run(mode: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [pwsh, "-NoProfile", "-File", str(harness), str(dest), str(startup), mode],
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )

    started = run("started")
    combined = started.stdout + started.stderr
    assert started.returncode == 0, combined
    assert "START_OK" in started.stdout
    assert "ERROR: The system cannot find the file specified." not in combined
    assert "ERROR: Access is denied." not in combined
    assert "ANCAP agent is running in the background. You can close this window." in started.stdout
    assert startup.is_file()
    logged = log.read_text(encoding="utf-8") if log.exists() else ""
    assert "/Create" not in logged
    assert "/Query" in logged

    failed = run("failed")
    failed_combined = failed.stdout + failed.stderr
    assert failed.returncode == 0, failed_combined
    assert "START_FAILED=" in failed.stdout
    assert "did not start" in failed.stdout
    assert "ANCAP agent is running in the background. You can close this window." not in failed.stdout
    assert "ERROR: The system cannot find the file specified." not in failed_combined
    assert "ERROR: Access is denied." not in failed_combined


def test_windows_installer_stops_agent_before_venv_and_fails_on_permission_error():
    text = _installer_text()
    step5 = text.index('Write-Host "[5/9] Installing files into $Dest"')
    step6 = text.index('Write-Host "[6/9] Creating the Python environment and installing packages"')
    stop_at = text.index("Stop-AncapAgent", step5)
    wait_at = text.index("Wait-AncapAgentStopped", step5)
    venv_call = text.index("Install-AncapPythonEnvironment $PythonArgs")
    assert step5 < stop_at < wait_at < step6 < venv_call
    assert "function Install-AncapPythonEnvironment" in text
    assert "Assert-AncapNativeSuccess \"Creating the Python environment\"" in text
    assert "Assert-AncapNativeSuccess \"Installing compute-agent packages\"" in text
    assert "The previous ANCAP agent is still running and is locking the Python environment." in text
    env_fn = text.index("function Install-AncapPythonEnvironment")
    env_end = text.index("function Install-AncapAgentAutostart")
    body = text[env_fn:env_end]
    assert body.index("Stop-AncapAgent") < body.index('"-m", "venv"')
    assert "if ($code -ne 0)" in text
    running_at = text.index('Write-Host "ANCAP agent is running in the background. You can close this window."')
    check_at = text.index("if (-not $running)")
    assert check_at < running_at


def test_windows_installer_reinstall_venv_with_powershell(tmp_path):
    pwsh = _pwsh()
    if not pwsh:
        pytest.skip("PowerShell is not installed")

    dest = tmp_path / "ANCAP"
    dest.mkdir()
    (dest / "requirements-compute-agent.txt").write_text("httpx\n", encoding="utf-8")
    log = tmp_path / "order.log"
    venv_python = dest / ".venv" / "Scripts" / "python.exe"

    functions = _installer_start_functions()
    harness = tmp_path / "venv.ps1"
    harness.write_text(
        "\n".join(
            [
                '$ErrorActionPreference = "Stop"',
                functions,
                "$Dest = $args[0]",
                '$TaskName = "ANCAP start agent"',
                "$mode = $args[1]",
                f"$log = '{log}'",
                "$script:AgentUp = $true",
                "function Get-CimInstance { param($ClassName) @() }",
                "function Start-Sleep { param($Seconds) }",
                "function Test-AncapAgentRunning { return [bool]$script:AgentUp }",
                "function Stop-AncapAgent {",
                "  Add-Content -LiteralPath $log -Value 'STOP'",
                "  $script:AgentUp = $false",
                "}",
                "function Invoke-AncapPython {",
                "  param($PythonArgs, [string[]]$CommandArgs)",
                "  Add-Content -LiteralPath $log -Value 'VENV'",
                "  if ($mode -eq 'denied') {",
                "    Write-Output \"Error: [Errno 13] Permission denied: 'python.exe'\"",
                "    $global:LASTEXITCODE = 1",
                "    return",
                "  }",
                "  $scripts = Join-Path (Join-Path $Dest '.venv') 'Scripts'",
                "  New-Item -ItemType Directory -Force -Path $scripts | Out-Null",
                "  $exe = Join-Path $scripts 'python.exe'",
                "  @(",
                "    '#!/bin/sh'",
                "    'echo PIP >> ' + $log",
                "    'exit 0'",
                "  ) | Set-Content -LiteralPath $exe -Encoding ASCII",
                "  if ($IsWindows -or $env:OS -eq 'Windows_NT') { } else { chmod +x $exe }",
                "  $global:LASTEXITCODE = 0",
                "}",
                "try {",
                "  Install-AncapPythonEnvironment @('python3')",
                "  if ($mode -eq 'denied') { throw 'permission error did not stop the install' }",
                "  Write-Output 'VENV_OK'",
                "  exit 0",
                "} catch {",
                "  if ($mode -eq 'denied') {",
                "    Write-Output ('VENV_FAILED=' + $_.Exception.Message)",
                "    exit 0",
                "  }",
                "  throw",
                "}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    def run(mode: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [pwsh, "-NoProfile", "-File", str(harness), str(dest), mode],
            check=False,
            capture_output=True,
            text=True,
        )

    denied = run("denied")
    denied_combined = denied.stdout + denied.stderr
    assert denied.returncode == 0, denied_combined
    assert "VENV_FAILED=" in denied.stdout
    assert "Creating the Python environment failed" in denied.stdout
    order = log.read_text(encoding="utf-8").splitlines()
    assert order[:2] == ["STOP", "VENV"]
    assert "PIP" not in order
    assert not venv_python.exists()

    if log.exists():
        log.write_text("", encoding="utf-8")
    ok = run("ok")
    ok_combined = ok.stdout + ok.stderr
    assert ok.returncode == 0, ok_combined
    assert "VENV_OK" in ok.stdout
    ok_order = log.read_text(encoding="utf-8").splitlines()
    assert ok_order[0] == "STOP"
    assert "VENV" in ok_order
    assert "PIP" in ok_order
    assert ok_order.index("STOP") < ok_order.index("VENV") < ok_order.index("PIP")
