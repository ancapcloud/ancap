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

function Write-AncapFail([string]$Message) {
  Write-Host "ANCAP install failed: $Message"
  throw $Message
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

Write-Host "========================================"
Write-Host "ANCAP installer for windows"
if ($Code) { Write-Host "Unique install code: $Code" }
Write-Host "This file is unique to your signed-in ANCAP account."
Write-Host "You started this installer yourself."
Write-Host "========================================"

if ($Uninstall) {
  Write-Host "ANCAP uninstall plan for windows"
  Write-Host "Will remove: $Dest"
  Write-Host "Will also remove autostart files created by this installer, if they exist."
  Write-Host "Will not remove documents, credentials, or files outside the ANCAP folder."
  if ($DryRun) {
    Write-Host "Dry run only. Nothing was removed."
    return
  }
  if ($Confirm -ne "YES") {
    throw "Uninstall cancelled. Re-run with -Uninstall -Confirm YES."
  }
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
  - ANCAP client files downloaded from the ANCAP server and nodes
  - Python virtual environment in $Dest\.venv
  - Compute-agent packages from requirements-compute-agent.txt
  - Computer-help check, cleanup, and report helpers
  - python:3.12-slim when Docker is already installed
  - Compute-node registration for the signed-in account
  - Agent start using the node token stored only in $Dest
  - uninstall.ps1 so you can remove this install later
Will not:
  - Read wallet seeds, SSH keys, browser passwords, or other credentials
  - Add autostart unless you later pass -EnableAutostart YES
  - Add hidden services or remote control
  - Print or publish the node token
Cannot do automatically:
  - Install Python if no Python 3 is present
  - Install Docker Desktop
  - Install optional Ollama or download a local model
"@
Write-Host $Plan

if ($DryRun) {
  Write-Host "Dry run only. Nothing was installed."
  return
}

if ($Confirm -and $Confirm -ne "YES") {
  throw "Install cancelled. Confirmation phrase must be YES."
}
if ($EnableAutostart -and $EnableAutostart -ne "YES") {
  throw "Autostart was not added. Confirmation phrase must be YES."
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

Write-Host "[1/8] Checking Python and download tools"
$PythonArgs = $null
if (Get-Command py -ErrorAction SilentlyContinue) {
  try {
    & py -3.12 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)"
    if ($LASTEXITCODE -eq 0) { $PythonArgs = @("py", "-3.12") }
  } catch { }
}
if (-not $PythonArgs -and (Get-Command python -ErrorAction SilentlyContinue)) {
  $PythonArgs = @("python")
  Write-Host "Python 3.12 is recommended. Continuing with python."
}
if (-not $PythonArgs) {
  Write-AncapFail "Python 3 is required. Install Python 3.12, then run this installer again."
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  Write-Host "Docker is not installed. The ANCAP client and agent will still start. Isolated compute jobs need Docker later."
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
  Write-Host "[2/8] Downloading checksums"
  Get-AncapFile "checksums.json" (Join-Path $Work "checksums.json")

  Write-Host "[3/8] Downloading ANCAP files"
  Get-AncapFile "bundle.zip" (Join-Path $Work "bundle.zip")
  Get-AncapFile "helper.ps1" (Join-Path $Work "helper.ps1")
  Get-AncapFile "policy.json" (Join-Path $Work "policy.json")
  Get-AncapFile "install-manifest.json" (Join-Path $Work "install-manifest.json")

  Write-Host "[4/8] Verifying SHA-256 checksums"
  $Checksums = Get-Content -LiteralPath (Join-Path $Work "checksums.json") -Raw | ConvertFrom-Json
  if ($Checksums.algorithm -ne "sha256") { Write-AncapFail "Checksum file is not SHA-256" }
  Test-AncapChecksum "bundle.zip" (Join-Path $Work "bundle.zip") $Checksums
  Test-AncapChecksum "helper.ps1" (Join-Path $Work "helper.ps1") $Checksums
  Test-AncapChecksum "policy.json" (Join-Path $Work "policy.json") $Checksums
  Test-AncapChecksum "install-manifest.json" (Join-Path $Work "install-manifest.json") $Checksums

  Write-Host "[5/8] Installing files into $Dest"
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

  Write-Host "[6/8] Creating the Python environment and installing packages"
  $venv = Join-Path $Dest ".venv"
  if ($PythonArgs.Count -eq 2) {
    & $PythonArgs[0] $PythonArgs[1] -m venv $venv
  } else {
    & $PythonArgs[0] -m venv $venv
  }
  $VenvPython = Join-Path $Dest ".venv\Scripts\python.exe"
  & $VenvPython -m pip install --upgrade pip
  & $VenvPython -m pip install -r (Join-Path $Dest "requirements-compute-agent.txt")

  $AgentApi = Get-AncapAgentApi
  @"
# The install command writes node credentials to node.env.ps1 on this computer.
# Do not paste those values into chats or commit them.
`$env:ANCAP_API = "$AgentApi"
`$env:ANCAP_ISOLATED = "1"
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
Set-Location `$Root
& (Join-Path `$Root ".venv\Scripts\python.exe") -m scripts.compute_agent
"@ | Set-Content -Path (Join-Path $Dest "start-agent.ps1") -Encoding UTF8

  @"
param([string]`$Confirm = "")
`$Dest = Join-Path `$env:LOCALAPPDATA "ANCAP"
`$StartupFile = Join-Path `$env:APPDATA "Microsoft\Windows\Start Menu\Programs\Startup\ANCAP start-agent.cmd"
Write-Host "ANCAP uninstall plan"
Write-Host "Will remove: `$Dest"
Write-Host "Will also remove autostart files created by the ANCAP installer, if they exist."
Write-Host "Will not remove documents, credentials, or files outside the ANCAP folder."
if (`$Confirm -ne "YES") { throw "Uninstall cancelled. Re-run with -Confirm YES." }
if (Test-Path -LiteralPath `$Dest) { Remove-Item -LiteralPath `$Dest -Recurse -Force }
if (Test-Path -LiteralPath `$StartupFile) { Remove-Item -LiteralPath `$StartupFile -Force }
Write-Host "ANCAP uninstall finished successfully."
"@ | Set-Content -Path (Join-Path $Dest "uninstall.ps1") -Encoding UTF8

  Write-Host "[7/8] Preparing Docker, registering this computer, and starting the agent"
  if (Get-Command docker -ErrorAction SilentlyContinue) {
    try {
      & docker pull python:3.12-slim
      if ($LASTEXITCODE -eq 0) { Write-Host "Pulled python:3.12-slim." }
      else { Write-Host "Docker is installed, but python:3.12-slim could not be pulled. Isolated compute jobs need that image." }
    } catch {
      Write-Host "Docker is installed, but python:3.12-slim could not be pulled. Isolated compute jobs need that image."
    }
  } else {
    Write-Host "Docker is not installed. The ANCAP client and agent will still start. Isolated compute jobs need Docker later."
  }

  $NodeFile = Join-Path $Dest "node.env.ps1"
  $HasNode = $false
  if (Test-Path -LiteralPath $NodeFile) {
    $Existing = Get-Content -LiteralPath $NodeFile -Raw
    if ($Existing -match "ANCAP_NODE_ID" -and $Existing -match "ANCAP_NODE_TOKEN") { $HasNode = $true }
  }
  if ($HasNode) {
    Write-Host "Reusing the compute node already registered on this computer."
  } else {
    $RegisterUri = $Api.TrimEnd("/") + "/computer-help/nodes"
    $Body = @{ name = (Get-AncapNodeName) } | ConvertTo-Json
    try {
      $Registered = Invoke-RestMethod -Method Post -Uri $RegisterUri -Headers @{
        "X-Computer-Help-Token" = $Token
        "X-Computer-Help-Code" = $Code
      } -ContentType "application/json" -Body $Body
    } catch {
      Write-AncapFail "Could not register this computer with the personal install command."
    }
    if (-not $Registered.id -or -not $Registered.token) {
      Write-AncapFail "Node registration did not return credentials"
    }
    @"
`$env:ANCAP_API = "$AgentApi"
`$env:ANCAP_NODE_ID = "$($Registered.id)"
`$env:ANCAP_NODE_TOKEN = "$($Registered.token)"
`$env:ANCAP_ISOLATED = "1"
"@ | Set-Content -Path $NodeFile -Encoding UTF8
    Write-Host "Registered compute node $($Registered.id)"
  }

  Write-Host "[8/8] Finishing"
  if ($EnableAutostart -eq "YES") {
    $Startup = Split-Path -Parent $StartupFile
    New-Item -ItemType Directory -Force -Path $Startup | Out-Null
    @"
@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "$Dest\start-agent.ps1"
"@ | Set-Content -Path $StartupFile -Encoding ASCII
    Write-Host "Autostart added at $StartupFile after explicit YES."
  } else {
    Write-Host "Autostart was not added. Re-run with -EnableAutostart YES if you want it."
  }

  Write-Host "ANCAP install finished successfully."
  Write-Host "Installed in $Dest"
  Write-Host "The node token stays in $Dest\node.env.ps1 and is not printed."
  Write-Host "To uninstall later: powershell -File $Dest\uninstall.ps1 -Confirm YES"
  & (Join-Path $Dest "helper.ps1") -Api $Api -Code $Code -Token $Token -Target computer
  Write-Host "Starting the ANCAP agent. Keep this window open."
  & (Join-Path $Dest "start-agent.ps1")
} catch {
  Write-Host "ANCAP install failed: $($_.Exception.Message)"
  throw
}
