# Create Windows Task Scheduler jobs for ANCAP automation

$ErrorActionPreference = "Stop"

# 1. Heartbeat Task (every 3 hours)
$heartbeatAction = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"C:\Users\drago\Desktop\ANCAP\scripts\heartbeat-ancap.ps1`""
$heartbeatTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Hours 3)
$heartbeatSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
$heartbeatPrincipal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Highest

Register-ScheduledTask -TaskName "ANCAP-Heartbeat" -Action $heartbeatAction -Trigger $heartbeatTrigger -Settings $heartbeatSettings -Principal $heartbeatPrincipal -Force
Write-Host "✅ Created task: ANCAP-Heartbeat (every 3 hours)"

# 2. Daily news
& "$PSScriptRoot\install-news.ps1"
