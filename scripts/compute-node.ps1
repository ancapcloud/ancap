# Per-user startup for one local agent and the optional SSH relay.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidateSet("Install","Run","Status","Uninstall")][string]$Action,
    [Parameter(Mandatory)][ValidateSet("Local","Server")][string]$Profile
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$folder = Join-Path $env:LOCALAPPDATA "ANCAP\Compute"
$file = Join-Path $folder "$Profile.dpapi"
$user = [Security.Principal.WindowsIdentity]::GetCurrent()
$name = "ANCAP-Compute-$Profile-$($user.User.Value)"
if ($Action -eq "Status") {
    $task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
    if ($task) { $task | Select-Object TaskName,State } else { Write-Output "Not installed" }
    return
}
if ($Action -eq "Uninstall") {
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskName $name
        Unregister-ScheduledTask -TaskName $name -Confirm:$false
    }
    if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file }
    return
}
if (!(Test-Path -LiteralPath $python)) { throw "Missing ANCAP virtual environment" }
if ($Action -eq "Install") {
    if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { throw "Uninstall this profile before replacing it" }
    $id = [guid]$env:ANCAP_NODE_ID
    $url = [uri]$env:ANCAP_API
    if (!$id -or $id -eq [guid]::Empty -or !$url.IsAbsoluteUri -or $url.Scheme -ne "https" -or $url.UserInfo -or $url.Query -or $url.Fragment) { throw "Set ANCAP_NODE_ID and an HTTPS ANCAP_API" }
    $token = Read-Host "Node token" -AsSecureString
    if ($token.Length -lt 30) { throw "Invalid node token" }
    $cfg = @{api=$url.AbsoluteUri;node=$id.ToString();token=(ConvertFrom-SecureString $token);trial=($env:ANCAP_AI_TRIAL -eq "1");qwen=($env:ANCAP_QWEN -eq "1")}
    $secret = ConvertTo-SecureString -String ($cfg | ConvertTo-Json -Compress) -AsPlainText -Force
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    ConvertFrom-SecureString $secret | Set-Content -LiteralPath $file -Encoding ASCII
    $argsText = '-NoProfile -NonInteractive -WindowStyle Hidden -File "' + $PSCommandPath + '" -Action Run -Profile ' + $Profile
    $engine = if ($PSVersionTable.PSEdition -eq "Core") { "pwsh.exe" } else { "powershell.exe" }
    $program = New-ScheduledTaskAction -Execute (Join-Path $PSHOME $engine) -Argument $argsText -WorkingDirectory $root
    $loginTrigger = New-ScheduledTaskTrigger -AtLogOn -User $user.Name
    $watchTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 2)
    $trigger = @($loginTrigger, $watchTrigger)
    $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 10 -RestartInterval (New-TimeSpan -Minutes 2) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
    $principal = New-ScheduledTaskPrincipal -UserId $user.Name -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $name -Action $program -Trigger $trigger -Settings $settings -Principal $principal | Out-Null
    Start-ScheduledTask -TaskName $name
    return
}
$secret = ConvertTo-SecureString (Get-Content -LiteralPath $file -Raw).Trim()
$cfg = ConvertFrom-Json ([System.Net.NetworkCredential]::new("",$secret).Password)
$env:ANCAP_API = $cfg.api
$env:ANCAP_NODE_ID = $cfg.node
$env:ANCAP_NODE_TOKEN = [System.Net.NetworkCredential]::new("",(ConvertTo-SecureString $cfg.token)).Password
$env:ANCAP_ISOLATED = "1"
$env:ANCAP_SERVER_CPU = [string][int]($Profile -eq "Server")
$env:ANCAP_QWEN = [string][int]($Profile -eq "Local" -and $cfg.qwen)
$env:ANCAP_PC_PROVIDER = [string][int]($Profile -eq "Local" -and $cfg.provider -eq $true)
$env:ANCAP_AI_TRIAL = [string][int]$cfg.trial
Set-Location -LiteralPath $root
& $python -m scripts.compute_agent
exit $LASTEXITCODE
