# ANCAP computer/server help helper for Windows.
# User-run only. No persistence, no remote control, no credential collection.
param(
  [string]$Api = "",
  [string]$Code = "",
  [string]$Token = "",
  [string]$Target = "computer",
  [string]$ConfirmCleanup = "",
  [switch]$Offline
)

$ErrorActionPreference = "Stop"
$OsName = "windows"
$WorkDir = Join-Path $env:TEMP ("ancap-computer-help-" + $(if ($Code) { $Code } else { "local" }))
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null

function Test-SafePath([string]$Path) {
  $lowered = $Path.ToLowerInvariant()
  $blocked = @(
    "documents", "desktop", "downloads", "\ssh", "credentials",
    "password", "wallet", "token", "secret", ".pem", "id_rsa",
    "\windows\", "\system32\", "\program files"
  )
  foreach ($item in $blocked) {
    if ($lowered.Contains($item)) { return $false }
  }
  return $true
}

$drive = Get-PSDrive -Name ($env:SystemDrive.TrimEnd(':'))
$diskFreeGb = [math]::Round(($drive.Free / 1GB), 1)
$memoryMb = [int]((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1MB)
$facts = @{
  os = $OsName
  hostname = $env:COMPUTERNAME
  disk_free_gb = $diskFreeGb
  memory_mb = $memoryMb
  python3 = [bool](Get-Command python -ErrorAction SilentlyContinue)
  docker = [bool](Get-Command docker -ErrorAction SilentlyContinue)
  curl = [bool](Get-Command curl.exe -ErrorAction SilentlyContinue)
  target = $Target
}

$candidates = @()
$cutoff = (Get-Date).AddDays(-7)
Get-ChildItem -Path $env:TEMP -File -ErrorAction SilentlyContinue |
  Where-Object { $_.LastWriteTime -lt $cutoff -and (Test-SafePath $_.FullName) } |
  Select-Object -First 200 |
  ForEach-Object { $candidates += $_ }

Write-Host "Cleanup preview (nothing has been deleted):"
if ($candidates.Count -eq 0) {
  Write-Host "  No old temp files matched the allowlist."
} else {
  foreach ($item in $candidates) {
    Write-Host ("  - user_temp:" + $item.FullName)
  }
}
Write-Host "Documents, credentials, and system files are excluded."
Write-Host "To remove the listed items, re-run with -ConfirmCleanup YES"

$applied = $false
if ($ConfirmCleanup -eq "YES") {
  foreach ($item in $candidates) {
    if (Test-SafePath $item.FullName) {
      Remove-Item -LiteralPath $item.FullName -Force
    }
  }
  $applied = $true
  Write-Host "Confirmed cleanup finished."
} elseif ($ConfirmCleanup) {
  Write-Error "Cleanup was not applied. Confirmation phrase must be YES."
}

$report = @"
ANCAP computer help report
Target: $Target
OS: $OsName
Disk free GB: $diskFreeGb
Memory MB: $memoryMb
Cleanup candidates: $($candidates.Count)
Cleanup applied: $applied
"@
$reportPath = Join-Path $WorkDir "report.txt"
Set-Content -Path $reportPath -Value $report -Encoding UTF8
Write-Host $report

if (-not $Offline -and $Api -and $Token) {
  $body = @{
    target = $Target
    os_name = $OsName
    facts = $facts
    check = @{ source = "command" }
    cleanup = @{ candidates = $candidates.Count; applied = $applied; confirm_phrase = $ConfirmCleanup }
  } | ConvertTo-Json -Depth 5
  try {
    Invoke-RestMethod -Method Post -Uri ($Api.TrimEnd("/") + "/computer-help/reports") -Headers @{
      "X-Computer-Help-Token" = $Token
      "X-Computer-Help-Code" = $Code
    } -ContentType "application/json" -Body $body | Out-Null
  } catch {
    Write-Host "Report upload skipped; local report is still available."
  }
}
