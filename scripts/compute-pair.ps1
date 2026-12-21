# Non-commercial, fixed-vector two-host pilot, scoped to the current Windows user.
[CmdletBinding()]
param([Parameter(Mandatory)][ValidateSet("Install","Status","Uninstall")][string]$Action)
$ErrorActionPreference = "Stop"
$user = [Security.Principal.WindowsIdentity]::GetCurrent()
$name = "ANCAP-Compute-Pilot-$($user.User.Value)"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\pythonw.exe"
$existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($Action -eq "Status") {
    if (!$existing) { Write-Output "Not installed"; return }
    $existing | Select-Object TaskName,State
    $state = Join-Path $env:LOCALAPPDATA "ANCAP\Compute\pair.json"
    if (Test-Path -LiteralPath $state) { Get-Content -LiteralPath $state }
    return
}
if ($Action -eq "Uninstall") {
    if ($existing) {
        Stop-ScheduledTask -TaskName $name
        Unregister-ScheduledTask -TaskName $name -Confirm:$false
    }
    return
}
if ($existing) { throw "Pilot task already installed" }
if (!(Test-Path -LiteralPath $python)) {throw "Missing pythonw"}
$program = New-ScheduledTaskAction -Execute $python -Argument "-m scripts.compute_pair" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user.Name
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 10 -RestartInterval (New-TimeSpan -Minutes 2) -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $user.Name -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $program -Trigger $trigger -Settings $settings -Principal $principal -Description "ANCAP local and SSH CPU pilot. Minute health checks, hourly fixed vector and explicit public jobs. No paid calls." | Out-Null
Start-ScheduledTask -TaskName $name
