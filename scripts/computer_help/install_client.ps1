# Full ANCAP client install for Windows.
# User-started. Shows the plan first. No credential harvesting. No hidden persistence.
param(
  [string]$Api = $(if ($env:ANCAP_INSTALL_API) { $env:ANCAP_INSTALL_API } else { "" }),
  [string]$Code = $(if ($env:ANCAP_INSTALL_CODE) { $env:ANCAP_INSTALL_CODE } else { "" }),
  [string]$Token = $(if ($env:ANCAP_INSTALL_TOKEN) { $env:ANCAP_INSTALL_TOKEN } else { "" }),
  [string[]]$Sources = @(),
  [string]$Confirm = "",
  [string]$EnableAutostart = "",
  [switch]$DryRun,
  [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$Dest = Join-Path $env:LOCALAPPDATA "ANCAP"
$StartupFile = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup\ANCAP start-agent.cmd"
$TaskName = "ANCAP start agent"

function Write-AncapFail([string]$Message) {
  Write-Host "ANCAP install failed: $Message"
  throw $Message
}

function Update-AncapPath {
  $machine = [System.Environment]::GetEnvironmentVariable("Path", "Machine")
  $user = [System.Environment]::GetEnvironmentVariable("Path", "User")
  $env:Path = "$machine;$user;$env:LOCALAPPDATA\Programs\Python\Python312;$env:LOCALAPPDATA\Programs\Python\Python312\Scripts;$env:ProgramFiles\Docker\Docker\resources\bin;$env:LOCALAPPDATA\Programs\Ollama"
}

function Get-AncapAgentApi {
  if ($Api -match "127\.0\.0\.1|localhost|\[::1\]") {
    return $Api.TrimEnd("/").Replace("/v1", "")
  }
  return "https://ancap.cloud"
}

function Get-AncapNodeName {
  $raw = [string]$env:COMPUTERNAME
  $clean = ($raw -replace "[^A-Za-z0-9._-]", "")
  if ($clean.Length -gt 64) { $clean = $clean.Substring(0, 64) }
  if (-not $clean) { return "ancap-computer" }
  return $clean
}

function Install-AncapWinget([string]$Id) {
  if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { return $false }
  try {
    & winget install -e --id $Id --accept-package-agreements --accept-source-agreements --disable-interactivity
    Update-AncapPath
    return $true
  } catch {
    return $false
  }
}

function ConvertTo-AncapPythonArgList($Value) {
  # Windows PowerShell 5.1 unwraps a one-item function result to a string.
  # Indexing that string yields the first character, which caused: The term 'p' is not recognized.
  if ($null -eq $Value) { return @() }
  if ($Value -is [string]) {
    if ([string]::IsNullOrWhiteSpace($Value)) { return @() }
    return [string[]]@($Value)
  }
  $items = New-Object System.Collections.Generic.List[string]
  foreach ($item in @($Value)) {
    if ($null -eq $item) { continue }
    $text = [string]$item
    if ([string]::IsNullOrWhiteSpace($text)) { continue }
    [void]$items.Add($text)
  }
  return [string[]]$items.ToArray()
}

function Resolve-AncapCommandPath([string]$Name) {
  $cmd = Get-Command $Name -ErrorAction SilentlyContinue
  if (-not $cmd) { return $null }
  if ($cmd.Source) { return [string]$cmd.Source }
  if ($cmd.Path) { return [string]$cmd.Path }
  return $Name
}

function Test-AncapPythonRuntime([string]$Exe, [string[]]$PrefixArgs) {
  if ([string]::IsNullOrWhiteSpace($Exe)) { return $false }
  $prefix = @()
  if ($PrefixArgs) { $prefix = @($PrefixArgs) }
  $probe = "import sys; raise SystemExit(0 if sys.version_info >= (3, 8) else 1)"
  $previous = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  $global:LASTEXITCODE = 1
  try {
    $null = & $Exe @prefix -c $probe 2>&1
    return ($LASTEXITCODE -eq 0)
  } catch {
    return $false
  } finally {
    $ErrorActionPreference = $previous
  }
}

function New-AncapPythonArgs([string]$Exe, [string[]]$PrefixArgs) {
  $list = New-Object System.Collections.Generic.List[string]
  [void]$list.Add($Exe)
  if ($PrefixArgs) {
    foreach ($item in @($PrefixArgs)) {
      if (-not [string]::IsNullOrWhiteSpace([string]$item)) { [void]$list.Add([string]$item) }
    }
  }
  # Leading comma keeps a one-item result as an array across the function return.
  return ,([string[]]$list.ToArray())
}

function Add-AncapPythonCandidate($Bucket, [string]$Exe, [string[]]$PrefixArgs) {
  if ([string]::IsNullOrWhiteSpace($Exe)) { return }
  $prefix = @()
  if ($PrefixArgs) { $prefix = @($PrefixArgs) }
  [void]$Bucket.Add(@{ Exe = $Exe; Prefix = $prefix })
}

function Get-AncapPythonArgs {
  Update-AncapPath
  $candidates = New-Object System.Collections.Generic.List[object]

  $py = Resolve-AncapCommandPath "py"
  if ($py) {
    Add-AncapPythonCandidate $candidates $py @("-3.12")
    Add-AncapPythonCandidate $candidates $py @("-3")
  }

  foreach ($name in @("python3.12", "python3", "python")) {
    $resolved = Resolve-AncapCommandPath $name
    if ($resolved) { Add-AncapPythonCandidate $candidates $resolved @() }
  }

  $roots = New-Object System.Collections.Generic.List[string]
  if ($env:LOCALAPPDATA) { [void]$roots.Add((Join-Path $env:LOCALAPPDATA "Programs\Python")) }
  if ($env:ProgramFiles) { [void]$roots.Add([string]$env:ProgramFiles) }
  $programFilesX86 = ${env:ProgramFiles(x86)}
  if ($programFilesX86) { [void]$roots.Add([string]$programFilesX86) }

  foreach ($root in $roots) {
    if (-not $root -or -not (Test-Path -LiteralPath $root)) { continue }
    $preferred = Join-Path $root "Python312\python.exe"
    if (Test-Path -LiteralPath $preferred) { Add-AncapPythonCandidate $candidates $preferred @() }
    Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue |
      Where-Object { $_.Name -like "Python3*" } |
      Sort-Object Name -Descending |
      ForEach-Object {
        $exe = Join-Path $_.FullName "python.exe"
        if (Test-Path -LiteralPath $exe) { Add-AncapPythonCandidate $candidates $exe @() }
      }
  }

  foreach ($candidate in $candidates) {
    $exe = [string]$candidate.Exe
    $prefix = @($candidate.Prefix)
    if (Test-AncapPythonRuntime $exe $prefix) {
      return New-AncapPythonArgs $exe $prefix
    }
  }
  return $null
}

function Invoke-AncapPython {
  param(
    [Parameter(Mandatory = $true)]$PythonArgs,
    [Parameter(Mandatory = $true)][string[]]$CommandArgs
  )
  $argv = @(ConvertTo-AncapPythonArgList $PythonArgs)
  if ($argv.Count -lt 1 -or ([string]$argv[0]).Length -lt 2) {
    Write-AncapFail "Python 3 is not available on this computer. Install Python 3 from python.org, then run this command again."
  }
  $exe = [string]$argv[0]
  $prefix = @()
  if ($argv.Count -gt 1) { $prefix = @($argv[1..($argv.Count - 1)]) }
  & $exe @prefix @CommandArgs
}

function Install-AncapPython {
  $current = Get-AncapPythonArgs
  if ($current) { return $current }
  Write-Host "Python 3 is missing. Installing Python 3.12."
  [void](Install-AncapWinget "Python.Python.3.12")
  $current = Get-AncapPythonArgs
  if ($current) { return $current }
  $installer = Join-Path $env:TEMP "python-3.12-amd64.exe"
  try {
    Invoke-WebRequest -UseBasicParsing -Uri "https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe" -OutFile $installer
    Start-Process -FilePath $installer -ArgumentList "/quiet InstallAllUsers=0 PrependPath=1 Include_pip=1" -Wait
  } catch { }
  Update-AncapPath
  $current = Get-AncapPythonArgs
  if (-not $current) {
    Write-AncapFail "Python 3 is not available on this computer. The py launcher or Microsoft Store alias did not provide a real Python runtime, and automatic install did not succeed. Install Python 3 from python.org, then run this command again."
  }
  return $current
}

function Test-AncapDocker {
  Update-AncapPath
  if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { return $false }
  try {
    & docker info | Out-Null
    return ($LASTEXITCODE -eq 0)
  } catch {
    return $false
  }
}

function Install-AncapDocker {
  if (Test-AncapDocker) { return $true }
  Write-Host "Docker is missing or not running. Installing Docker Desktop."
  [void](Install-AncapWinget "Docker.DockerDesktop")
  $desktop = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
  if (-not (Test-Path -LiteralPath $desktop)) {
    $installer = Join-Path $env:TEMP "DockerDesktopInstaller.exe"
    try {
      Invoke-WebRequest -UseBasicParsing -Uri "https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe" -OutFile $installer
      Start-Process -FilePath $installer -ArgumentList @("install", "--quiet", "--accept-license") -Wait
    } catch { }
    Update-AncapPath
  }
  if (Test-Path -LiteralPath $desktop) {
    Start-Process -FilePath $desktop | Out-Null
  }
  for ($i = 0; $i -lt 12; $i++) {
    if (Test-AncapDocker) { return $true }
    Start-Sleep -Seconds 5
  }
  return (Get-Command docker -ErrorAction SilentlyContinue)
}

function Start-AncapOllama {
  $ollama = Get-Command ollama -ErrorAction SilentlyContinue
  if (-not $ollama) { return $false }
  try {
    $tags = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 2
    if ($tags.StatusCode -eq 200) { return $true }
  } catch { }
  try {
    Start-Process -FilePath $ollama.Source -ArgumentList @("serve") -WindowStyle Hidden | Out-Null
  } catch { }
  for ($i = 0; $i -lt 8; $i++) {
    try {
      $tags = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 2
      if ($tags.StatusCode -eq 200) { return $true }
    } catch { }
    Start-Sleep -Seconds 1
  }
  return $true
}

function Install-AncapOllama {
  Update-AncapPath
  if (Get-Command ollama -ErrorAction SilentlyContinue) { return (Start-AncapOllama) }
  Write-Host "Ollama is missing. Installing Ollama."
  [void](Install-AncapWinget "Ollama.Ollama")
  Update-AncapPath
  if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    $setup = Join-Path $env:TEMP "OllamaSetup.exe"
    try {
      Invoke-WebRequest -UseBasicParsing -Uri "https://ollama.com/download/OllamaSetup.exe" -OutFile $setup
      Start-Process -FilePath $setup -ArgumentList "/S" -Wait
    } catch { }
    Update-AncapPath
  }
  return (Start-AncapOllama)
}

function Invoke-AncapSchtasks {
  param([Parameter(Mandatory = $true)][string[]]$SchtasksArgs)
  # schtasks writes ERROR lines to stderr. PowerShell 5.1 try/catch does not
  # hide those, and Out-Null only drops stdout. Capture both streams.
  $previous = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  $global:LASTEXITCODE = 0
  try {
    $output = & schtasks @SchtasksArgs 2>&1
    $code = 0
    if ($null -ne $LASTEXITCODE) { $code = [int]$LASTEXITCODE }
    $text = (@($output | ForEach-Object { "$_" }) -join "`n")
    return @{ Code = $code; Text = $text }
  } catch {
    return @{ Code = 1; Text = [string]$_.Exception.Message }
  } finally {
    $ErrorActionPreference = $previous
  }
}

function Test-AncapScheduledTaskPresent {
  $query = Invoke-AncapSchtasks @("/Query", "/TN", $TaskName)
  return ($query.Code -eq 0)
}

function Get-AncapAgentProcesses {
  try {
    @(Get-CimInstance Win32_Process -ErrorAction Stop |
      Where-Object {
        $_.CommandLine -and (
          $_.CommandLine.Contains("scripts.compute_agent") -or
          $_.CommandLine.Contains("start-agent.ps1")
        )
      })
  } catch {
    @()
  }
}

function Test-AncapAgentRunning {
  $procs = @(Get-AncapAgentProcesses)
  return ($procs.Count -gt 0)
}

function Stop-AncapAgent {
  if (Test-AncapScheduledTaskPresent) {
    [void](Invoke-AncapSchtasks @("/End", "/TN", $TaskName))
    [void](Invoke-AncapSchtasks @("/Delete", "/TN", $TaskName, "/F"))
  }
  Get-AncapAgentProcesses |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

function Wait-AncapAgentStopped {
  for ($i = 0; $i -lt 10; $i++) {
    if (-not (Test-AncapAgentRunning)) { return }
    Start-Sleep -Seconds 1
  }
  if (Test-AncapAgentRunning) {
    Write-AncapFail "The previous ANCAP agent is still running and is locking the Python environment."
  }
}

function Assert-AncapNativeSuccess([string]$Action) {
  $code = 0
  if ($null -ne $LASTEXITCODE) { $code = [int]$LASTEXITCODE }
  if ($code -ne 0) {
    Write-AncapFail "$Action failed with exit code $code. The install did not continue."
  }
}

function Install-AncapPythonEnvironment {
  param([Parameter(Mandatory = $true)]$PythonArgs)
  # A running agent keeps .venv\Scripts\python.exe open. Recreating the venv
  # then fails with Permission denied, and PowerShell 5.1 still continues.
  Stop-AncapAgent
  Wait-AncapAgentStopped
  $venv = Join-Path $Dest ".venv"
  $VenvPython = Join-Path (Join-Path $venv "Scripts") "python.exe"
  $previous = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  $global:LASTEXITCODE = 0
  try {
    Invoke-AncapPython $PythonArgs @("-m", "venv", $venv)
  } catch {
    $ErrorActionPreference = $previous
    Write-AncapFail "Could not create the Python environment: $($_.Exception.Message)"
  }
  $ErrorActionPreference = $previous
  Assert-AncapNativeSuccess "Creating the Python environment"
  if (-not (Test-Path -LiteralPath $VenvPython)) {
    Write-AncapFail "The Python environment is missing python.exe after setup."
  }
  $ErrorActionPreference = "Continue"
  $global:LASTEXITCODE = 0
  try {
    & $VenvPython -m pip install --upgrade pip
  } catch {
    $ErrorActionPreference = $previous
    Write-AncapFail "Could not run the environment Python: $($_.Exception.Message)"
  }
  $ErrorActionPreference = $previous
  Assert-AncapNativeSuccess "Upgrading pip"
  $ErrorActionPreference = "Continue"
  $global:LASTEXITCODE = 0
  try {
    & $VenvPython -m pip install -r (Join-Path $Dest "requirements-compute-agent.txt")
  } catch {
    $ErrorActionPreference = $previous
    Write-AncapFail "Could not install compute-agent packages: $($_.Exception.Message)"
  }
  $ErrorActionPreference = $previous
  Assert-AncapNativeSuccess "Installing compute-agent packages"
}

function Install-AncapAgentAutostart {
  $start = Join-Path $Dest "start-agent.ps1"
  # schtasks /SC ONLOGON needs elevation and prints ERROR: Access is denied
  # in a normal user PowerShell window. Use a current-user logon task, then
  # the per-user Startup folder if Task Scheduler refuses the create.
  $registered = $false
  try {
    if (Get-Command Register-ScheduledTask -ErrorAction SilentlyContinue) {
      $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$start`""
      $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
      $principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
      $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
      Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force -ErrorAction Stop | Out-Null
      $registered = Test-AncapScheduledTaskPresent
      if ($registered -and (Test-Path -LiteralPath $StartupFile)) {
        Remove-Item -LiteralPath $StartupFile -Force -ErrorAction SilentlyContinue
      }
    }
  } catch {
    $registered = $false
  }
  if (-not $registered) {
    $startupDir = Split-Path -Parent $StartupFile
    if ($startupDir -and -not (Test-Path -LiteralPath $startupDir)) {
      New-Item -ItemType Directory -Force -Path $startupDir | Out-Null
    }
    $cmd = "@echo off`r`npowershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$start`"`r`n"
    Set-Content -LiteralPath $StartupFile -Value $cmd -Encoding ASCII
    $registered = Test-Path -LiteralPath $StartupFile
  }
  return $registered
}

function Start-AncapAgentBackground {
  Stop-AncapAgent
  $start = Join-Path $Dest "start-agent.ps1"
  if (-not (Test-Path -LiteralPath $start)) {
    Write-AncapFail "The agent start script is missing. The agent is not running."
  }
  $autostart = Install-AncapAgentAutostart
  try {
    Start-Process -FilePath "powershell.exe" -WindowStyle Hidden -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $start) | Out-Null
  } catch {
    Write-AncapFail "Could not start the ANCAP agent. The agent is not running."
  }
  $running = $false
  for ($i = 0; $i -lt 20; $i++) {
    if (Test-AncapAgentRunning) { $running = $true; break }
    Start-Sleep -Seconds 1
  }
  if (-not $running) {
    Write-AncapFail "The ANCAP agent did not start. It is not running in the background."
  }
  if (-not $autostart) {
    Write-Host "The ANCAP agent started, but Windows did not allow a logon autostart entry."
  }
  Write-Host "ANCAP agent is running in the background. You can close this window."
}

Write-Host "========================================"
Write-Host "ANCAP installer for windows"
if ($Code) { Write-Host "Unique install code: $Code" }
Write-Host "This file is unique to your signed-in ANCAP account."
Write-Host "You started this installer yourself."
Write-Host "========================================"

if ($Uninstall) {
  Write-Host "ANCAP uninstall plan for windows"
  Write-Host "Will remove: $Dest"
  Write-Host "Will also stop the ANCAP agent service and remove autostart files created by this installer, if they exist."
  Write-Host "Will not remove documents, credentials, Python, Docker, Ollama, or files outside the ANCAP folder."
  if ($DryRun) {
    Write-Host "Dry run only. Nothing was removed."
    return
  }
  if ($Confirm -ne "YES") {
    throw "Uninstall cancelled. Re-run with -Uninstall -Confirm YES."
  }
  Stop-AncapAgent
  if (Test-Path -LiteralPath $Dest) { Remove-Item -LiteralPath $Dest -Recurse -Force }
  if (Test-Path -LiteralPath $StartupFile) { Remove-Item -LiteralPath $StartupFile -Force }
  Write-Host "ANCAP uninstall finished successfully."
  Write-Host "Removed $Dest."
  return
}

$Plan = @"
ANCAP install plan for windows
Destination: $Dest
Will install:
  - Python 3.12 if Python 3 is missing
  - Docker Desktop if Docker is missing
  - Ollama if Ollama is missing
  - ANCAP client files downloaded from the ANCAP server and nodes
  - Python virtual environment in $Dest\.venv
  - Compute-agent packages from requirements-compute-agent.txt
  - Computer-help check, cleanup, and report helpers
  - python:3.12-slim after Docker is available
  - Compute-node registration only after recorded consent
  - A background task so the agent keeps running after this window is closed
  - uninstall.ps1 so you can remove this install later
Will not:
  - Read wallet seeds, SSH keys, browser passwords, or other credentials
  - Add remote control
  - Print or publish the node token
  - Register a compute node before recorded consent
Cannot do automatically:
  - Finish if Windows refuses admin rights for Python or Docker Desktop
  - Finish Docker Desktop first-run, WSL setup, or a required reboot
  - Download a local model until the owner later requests that model
"@
Write-Host $Plan

if ($DryRun) {
  Write-Host "Dry run only. Nothing was installed."
  return
}

if ($Confirm -and $Confirm -ne "YES") {
  throw "Install cancelled. Confirmation phrase must be YES."
}
if (-not $Api -or -not $Code -or -not $Token) {
  Write-AncapFail "This installer is missing the personal ANCAP code or token."
}
if (-not $Sources -or $Sources.Count -eq 0) {
  if ($env:ANCAP_INSTALL_SOURCES) {
    $Sources = $env:ANCAP_INSTALL_SOURCES.Split(" ", [System.StringSplitOptions]::RemoveEmptyEntries)
  } else {
    $Sources = @($Api)
  }
}

Write-Host "[1/9] Installing Python, Docker, and Ollama if they are missing"
$PythonArgs = Install-AncapPython
if (Install-AncapDocker) {
  Write-Host "Docker is available."
} else {
  Write-Host "Docker could not be installed or started automatically. Isolated compute jobs need Docker."
}
if (Install-AncapOllama) {
  Write-Host "Ollama is available."
} else {
  Write-Host "Ollama could not be installed automatically. Local models need Ollama later."
}

$Work = Join-Path $env:TEMP ("ancap-install-" + $Code)
New-Item -ItemType Directory -Force -Path $Work | Out-Null

function Get-AncapFile([string]$Name, [string]$OutFile) {
  $First = $true
  foreach ($Src in $Sources) {
    if ($First) {
      Write-Host "Trying ANCAP API for $Name"
    } else {
      Write-Host "ANCAP API unavailable for $Name; trying listed mirror or node $Src"
    }
    $First = $false
    try {
      Invoke-WebRequest -UseBasicParsing -Uri ($Src.TrimEnd('/') + "/computer-help/files/" + $Name + "?code=" + $Code + "&token=" + $Token) -OutFile $OutFile
      Write-Host "Downloaded $Name from $Src"
      return
    } catch { }
  }
  Write-AncapFail "Could not download $Name from the ANCAP server or listed mirrors."
}

function Test-AncapChecksum([string]$Name, [string]$Path, $Checksums) {
  $Expected = [string]$Checksums.files.$Name
  if (-not $Expected -or $Expected.Length -ne 64) {
    Write-AncapFail "Missing checksum for $Name"
  }
  $Actual = (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash.ToLowerInvariant()
  if ($Actual -ne $Expected.ToLowerInvariant()) {
    Write-AncapFail "Checksum mismatch for $Name"
  }
  Write-Host "Verified $Name"
}

try {
  Write-Host "[2/9] Downloading checksums"
  Get-AncapFile "checksums.json" (Join-Path $Work "checksums.json")

  Write-Host "[3/9] Downloading ANCAP files"
  Get-AncapFile "bundle.zip" (Join-Path $Work "bundle.zip")
  Get-AncapFile "helper.ps1" (Join-Path $Work "helper.ps1")
  Get-AncapFile "policy.json" (Join-Path $Work "policy.json")
  Get-AncapFile "install-manifest.json" (Join-Path $Work "install-manifest.json")

  Write-Host "[4/9] Verifying SHA-256 checksums"
  $Checksums = Get-Content -LiteralPath (Join-Path $Work "checksums.json") -Raw | ConvertFrom-Json
  if ($Checksums.algorithm -ne "sha256") { Write-AncapFail "Checksum file is not SHA-256" }
  Test-AncapChecksum "bundle.zip" (Join-Path $Work "bundle.zip") $Checksums
  Test-AncapChecksum "helper.ps1" (Join-Path $Work "helper.ps1") $Checksums
  Test-AncapChecksum "policy.json" (Join-Path $Work "policy.json") $Checksums
  Test-AncapChecksum "install-manifest.json" (Join-Path $Work "install-manifest.json") $Checksums

  Write-Host "[5/9] Installing files into $Dest"
  Stop-AncapAgent
  Wait-AncapAgentStopped
  New-Item -ItemType Directory -Force -Path $Dest | Out-Null
  Add-Type -AssemblyName System.IO.Compression.FileSystem
  $zip = [System.IO.Compression.ZipFile]::OpenRead((Join-Path $Work "bundle.zip"))
  try {
    foreach ($entry in $zip.Entries) {
      $name = $entry.FullName.Replace("\", "/")
      if ($name.StartsWith("/") -or $name.Contains("..")) {
        Write-AncapFail "Refusing unsafe archive path: $($entry.FullName)"
      }
    }
  } finally {
    $zip.Dispose()
  }
  Expand-Archive -LiteralPath (Join-Path $Work "bundle.zip") -DestinationPath $Dest -Force
  Copy-Item (Join-Path $Work "helper.ps1") (Join-Path $Dest "helper.ps1") -Force
  Copy-Item (Join-Path $Work "policy.json") (Join-Path $Dest "policy.json") -Force
  Copy-Item (Join-Path $Work "install-manifest.json") (Join-Path $Dest "install-manifest.json") -Force
  Copy-Item (Join-Path $Work "checksums.json") (Join-Path $Dest "checksums.json") -Force

  Write-Host "[6/9] Creating the Python environment and installing packages"
  Install-AncapPythonEnvironment $PythonArgs

  $AgentApi = Get-AncapAgentApi
  @"
# The install command writes node credentials to node.env.ps1 on this computer.
# Do not paste those values into chats or commit them.
`$env:ANCAP_API = "$AgentApi"
`$env:ANCAP_ISOLATED = "1"
`$env:ANCAP_QWEN = "1"
`$env:ANCAP_PC_PROVIDER = "1"
"@ | Set-Content -Path (Join-Path $Dest "ancap-env.example.ps1") -Encoding UTF8

  @"
`$ErrorActionPreference = "Stop"
`$Root = Split-Path -Parent `$MyInvocation.MyCommand.Path
`$NodeFile = Join-Path `$Root "node.env.ps1"
if (Test-Path -LiteralPath `$NodeFile) { . `$NodeFile }
if (-not `$env:ANCAP_NODE_ID -or -not `$env:ANCAP_NODE_TOKEN) {
  throw "This install has no local node credentials yet. Re-run the personal install command."
}
if (-not `$env:ANCAP_API) { `$env:ANCAP_API = "https://ancap.cloud" }
if (-not `$env:ANCAP_ISOLATED) { `$env:ANCAP_ISOLATED = "1" }
if (-not `$env:ANCAP_QWEN) { `$env:ANCAP_QWEN = "1" }
if (-not `$env:ANCAP_PC_PROVIDER) { `$env:ANCAP_PC_PROVIDER = "1" }
Set-Location `$Root
& (Join-Path `$Root ".venv\Scripts\python.exe") -m scripts.compute_agent
"@ | Set-Content -Path (Join-Path $Dest "start-agent.ps1") -Encoding UTF8

  @"
param([string]`$Confirm = "")
`$Dest = Join-Path `$env:LOCALAPPDATA "ANCAP"
`$StartupFile = Join-Path `$env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup\ANCAP start-agent.cmd"
`$TaskName = "ANCAP start agent"
Write-Host "ANCAP uninstall plan"
Write-Host "Will remove: `$Dest"
Write-Host "Will also stop the ANCAP agent service and remove autostart files created by the ANCAP installer, if they exist."
Write-Host "Will not remove documents, credentials, Python, Docker, Ollama, or files outside the ANCAP folder."
if (`$Confirm -ne "YES") { throw "Uninstall cancelled. Re-run with -Confirm YES." }
`$prev = `$ErrorActionPreference
`$ErrorActionPreference = "Continue"
try {
  `$query = & schtasks /Query /TN `$TaskName 2>&1
  if (`$LASTEXITCODE -eq 0) {
    [void](& schtasks /End /TN `$TaskName 2>&1)
    [void](& schtasks /Delete /TN `$TaskName /F 2>&1)
  }
} catch { }
`$ErrorActionPreference = `$prev
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
  Where-Object { `$_.CommandLine -and (`$_.CommandLine.Contains("scripts.compute_agent") -or `$_.CommandLine.Contains("start-agent.ps1")) } |
  ForEach-Object { Stop-Process -Id `$_.ProcessId -Force -ErrorAction SilentlyContinue }
if (Test-Path -LiteralPath `$Dest) { Remove-Item -LiteralPath `$Dest -Recurse -Force }
if (Test-Path -LiteralPath `$StartupFile) { Remove-Item -LiteralPath `$StartupFile -Force }
Write-Host "ANCAP uninstall finished successfully."
"@ | Set-Content -Path (Join-Path $Dest "uninstall.ps1") -Encoding UTF8

  Write-Host "[7/9] Preparing Docker image and registering this computer after recorded consent"
  if (Get-Command docker -ErrorAction SilentlyContinue) {
    for ($i = 0; $i -lt 12; $i++) {
      if (Test-AncapDocker) { break }
      $desktop = Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
      if (Test-Path -LiteralPath $desktop) { Start-Process -FilePath $desktop | Out-Null }
      Start-Sleep -Seconds 5
    }
    try {
      & docker pull python:3.12-slim
      if ($LASTEXITCODE -eq 0) { Write-Host "Pulled python:3.12-slim." }
      else { Write-Host "Docker is installed, but python:3.12-slim could not be pulled. Isolated compute jobs need that image." }
    } catch {
      Write-Host "Docker is installed, but python:3.12-slim could not be pulled. Isolated compute jobs need that image."
    }
  } else {
    Write-Host "Docker is not available. The ANCAP client will still be installed. Isolated compute jobs need Docker."
  }

  $NodeFile = Join-Path $Dest "node.env.ps1"
  $HasNode = $false
  if (Test-Path -LiteralPath $NodeFile) {
    $Existing = Get-Content -LiteralPath $NodeFile -Raw
    if ($Existing -match "ANCAP_NODE_ID" -and $Existing -match "ANCAP_NODE_TOKEN") { $HasNode = $true }
  }
  if ($HasNode) {
    Write-Host "Reusing the compute node already registered on this computer."
    $Kept = @()
    foreach ($line in (Get-Content -LiteralPath $NodeFile)) {
      if ($line -notmatch '^\$env:ANCAP_QWEN' -and $line -notmatch '^\$env:ANCAP_PC_PROVIDER' -and $line -notmatch '^\$env:ANCAP_ISOLATED') {
        $Kept += $line
      }
    }
    $Kept += '$env:ANCAP_ISOLATED = "1"'
    $Kept += '$env:ANCAP_QWEN = "1"'
    $Kept += '$env:ANCAP_PC_PROVIDER = "1"'
    $Kept | Set-Content -Path $NodeFile -Encoding UTF8
  } else {
    $RegisterUri = $Api.TrimEnd("/") + "/computer-help/nodes"
    $Body = @{ name = (Get-AncapNodeName) } | ConvertTo-Json
    try {
      $Registered = Invoke-RestMethod -Method Post -Uri $RegisterUri -Headers @{
        "X-Computer-Help-Token" = $Token
        "X-Computer-Help-Code" = $Code
      } -ContentType "application/json" -Body $Body
      if (-not $Registered.id -or -not $Registered.token) {
        Write-AncapFail "Node registration did not return credentials"
      }
      @"
`$env:ANCAP_API = "$AgentApi"
`$env:ANCAP_NODE_ID = "$($Registered.id)"
`$env:ANCAP_NODE_TOKEN = "$($Registered.token)"
`$env:ANCAP_ISOLATED = "1"
`$env:ANCAP_QWEN = "1"
`$env:ANCAP_PC_PROVIDER = "1"
"@ | Set-Content -Path $NodeFile -Encoding UTF8
      Write-Host "Registered compute node $($Registered.id)"
      $HasNode = $true
    } catch {
      $Status = $null
      if ($_.Exception.Response) { $Status = [int]$_.Exception.Response.StatusCode }
      if ($Status -eq 403) {
        Write-Host "Recorded consent is required before this computer can join. Silence and installing the agent alone are not consent. Record consent at https://ancap.cloud/computer-help, then run this command again."
      } else {
        Write-AncapFail "Could not register this computer with the personal install command."
      }
    }
  }

  if ($HasNode) {
    Write-Host "[8/9] Starting the agent so it keeps running after this window is closed"
    Start-AncapAgentBackground
  } else {
    Write-Host "[8/9] Waiting for recorded consent before starting the agent"
    Write-Host "The ANCAP client is installed. The agent was not started because this computer is not registered yet."
  }

  Write-Host "[9/9] Finishing"
  Write-Host "ANCAP install finished successfully."
  Write-Host "Installed in $Dest"
  if ($HasNode) {
    Write-Host "The node token stays in $Dest\node.env.ps1 and is not printed."
    Write-Host "The agent keeps running if you close this window."
  } else {
    Write-Host "No node token was written because recorded consent is still required."
  }
  Write-Host "To uninstall later: powershell -File $Dest\uninstall.ps1 -Confirm YES"
  & (Join-Path $Dest "helper.ps1") -Api $Api -Code $Code -Token $Token -Target computer
} catch {
  Write-Host "ANCAP install failed: $($_.Exception.Message)"
  throw
}
