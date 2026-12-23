# Full ANCAP client install for Windows.
# User-started. Shows the plan first. No credential harvesting. No hidden persistence.
param(
  [string]$Api = "",
  [string]$Code = "",
  [string]$Token = "",
  [string[]]$Sources = @(),
  [string]$Confirm = "",
  [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$Dest = Join-Path $env:LOCALAPPDATA "ANCAP"
$Plan = @"
ANCAP install plan for windows
Destination: $Dest
Will install:
  - ANCAP client files downloaded from the ANCAP server and nodes
  - Python virtual environment in $Dest\.venv
  - Compute-agent packages from requirements-compute-agent.txt
  - Computer-help check, cleanup, and report helpers
  - Start scripts that wait for ANCAP_NODE_ID and ANCAP_NODE_TOKEN from the site
Will not:
  - Read wallet seeds, SSH keys, browser passwords, or other credentials
  - Add autostart, services, or remote control
  - Register a compute node until you sign in and paste the one-time token
Still needed from you:
  - Python 3.12 if it is missing
  - Docker Desktop, only if this computer will run compute jobs
  - Sign in at https://ancap.cloud/ai/models and register this computer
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
  throw "Install command is missing the personal ANCAP code or token."
}
if (-not $Sources -or $Sources.Count -eq 0) {
  $Sources = @($Api)
}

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
  throw "Python 3 is required. Install Python 3.12, then run this command again."
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
  Write-Host "Docker is not installed. The ANCAP client files will still be installed. Install Docker Desktop later if this computer will run compute jobs."
}

$Work = Join-Path $env:TEMP ("ancap-install-" + $Code)
New-Item -ItemType Directory -Force -Path $Work | Out-Null

function Get-AncapFile([string]$Name, [string]$OutFile) {
  foreach ($Src in $Sources) {
    try {
      Invoke-WebRequest -UseBasicParsing -Uri ($Src.TrimEnd('/') + "/computer-help/files/" + $Name + "?code=" + $Code + "&token=" + $Token) -OutFile $OutFile
      return
    } catch { }
  }
  throw "Could not download $Name from the ANCAP server or nodes."
}

Get-AncapFile "bundle.zip" (Join-Path $Work "bundle.zip")
Get-AncapFile "helper.ps1" (Join-Path $Work "helper.ps1")
Get-AncapFile "policy.json" (Join-Path $Work "policy.json")
Get-AncapFile "install-manifest.json" (Join-Path $Work "install-manifest.json")

New-Item -ItemType Directory -Force -Path $Dest | Out-Null
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::OpenRead((Join-Path $Work "bundle.zip"))
try {
  foreach ($entry in $zip.Entries) {
    $name = $entry.FullName.Replace("\", "/")
    if ($name.StartsWith("/") -or $name.Contains("..")) {
      throw "Refusing unsafe archive path: $($entry.FullName)"
    }
  }
} finally {
  $zip.Dispose()
}
Expand-Archive -LiteralPath (Join-Path $Work "bundle.zip") -DestinationPath $Dest -Force
Copy-Item (Join-Path $Work "helper.ps1") (Join-Path $Dest "helper.ps1") -Force
Copy-Item (Join-Path $Work "policy.json") (Join-Path $Dest "policy.json") -Force
Copy-Item (Join-Path $Work "install-manifest.json") (Join-Path $Dest "install-manifest.json") -Force

$venv = Join-Path $Dest ".venv"
if ($PythonArgs.Count -eq 2) {
  & $PythonArgs[0] $PythonArgs[1] -m venv $venv
} else {
  & $PythonArgs[0] -m venv $venv
}
$VenvPython = Join-Path $Dest ".venv\Scripts\python.exe"
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r (Join-Path $Dest "requirements-compute-agent.txt")

@"
# Copy values from https://ancap.cloud/ai/models after you register this computer.
# Do not paste these values into chats or commit them.
`$env:ANCAP_API = "https://ancap.cloud"
`$env:ANCAP_NODE_ID = "ID"
`$env:ANCAP_NODE_TOKEN = "TOKEN"
`$env:ANCAP_ISOLATED = "1"
"@ | Set-Content -Path (Join-Path $Dest "ancap-env.example.ps1") -Encoding UTF8

@"
`$ErrorActionPreference = "Stop"
if (-not `$env:ANCAP_NODE_ID -or -not `$env:ANCAP_NODE_TOKEN) {
  throw "Set ANCAP_NODE_ID and ANCAP_NODE_TOKEN from https://ancap.cloud/ai/models first."
}
if (-not `$env:ANCAP_API) { `$env:ANCAP_API = "https://ancap.cloud" }
if (-not `$env:ANCAP_ISOLATED) { `$env:ANCAP_ISOLATED = "1" }
Set-Location (Split-Path -Parent `$MyInvocation.MyCommand.Path)
& (Join-Path (Get-Location) ".venv\Scripts\python.exe") -m scripts.compute_agent
"@ | Set-Content -Path (Join-Path $Dest "start-agent.ps1") -Encoding UTF8

Write-Host "ANCAP files are installed in $Dest"
Write-Host "Next: sign in, register this computer, then run $Dest\start-agent.ps1"
& (Join-Path $Dest "helper.ps1") -Api $Api -Code $Code -Token $Token -Target computer
