$ErrorActionPreference = 'Stop'
$postingAction = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$PSScriptRoot\post-news.ps1`""
$postingTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddDays(-1).AddHours(8).AddMinutes(30) -RepetitionInterval (New-TimeSpan -Minutes 30)
$postingSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
$postingPrincipal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Highest

Register-ScheduledTask -TaskName "ANCAP-Posting" -Action $postingAction -Trigger $postingTrigger -Settings $postingSettings -Principal $postingPrincipal -Force
