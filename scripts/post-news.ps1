$ErrorActionPreference = 'Stop'
$zone = [TimeZoneInfo]::FindSystemTimeZoneById('W. Europe Standard Time')
$now = [TimeZoneInfo]::ConvertTimeFromUtc([datetime]::UtcNow, $zone)
$end = $now.Date.AddHours(8)
if ($now -lt $end) { $end = $end.AddDays(-1) }
$utc = [TimeZoneInfo]::ConvertTimeToUtc($end, $zone)
$folder = Join-Path $env:LOCALAPPDATA 'ANCAP\news'
$mutex = New-Object System.Threading.Mutex($false, 'Local\ANCAPDailyNews')
if (!$mutex.WaitOne(0)) { return }
try {
    python "$PSScriptRoot\news_task.py" $end.ToString('yyyy-MM-dd') $utc.ToString('o') $folder
    if ($LASTEXITCODE -ne 0) { throw 'News worker failed. Inspect receipts before retrying.' }
} finally { $mutex.ReleaseMutex(); $mutex.Dispose() }
