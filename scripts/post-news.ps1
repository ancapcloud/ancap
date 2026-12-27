$ErrorActionPreference = 'Stop'
$zone = [TimeZoneInfo]::FindSystemTimeZoneById('W. Europe Standard Time')
$now = [TimeZoneInfo]::ConvertTimeFromUtc([datetime]::UtcNow, $zone)
$end = $now.Date.AddHours(8)
if ($now -ge $end -and $now -lt $end.AddMinutes(10)) {
    python "$PSScriptRoot\news_search.py" $end.ToString('yyyy-MM-dd')
    if ($LASTEXITCODE -ne 0) { throw 'SearXNG collection failed' }
    return
}
if ($now -lt $end.AddMinutes(30)) { $end = $end.AddDays(-1) }
$slot = [int][Math]::Floor(($now - $end.AddMinutes(30)).TotalMinutes / 30)
if ($slot -ge 10 -and $slot -notin 16,32) { return }
$utc = [TimeZoneInfo]::ConvertTimeToUtc($end, $zone)
$folder = Join-Path $env:LOCALAPPDATA 'ANCAP\news'
$mutex = New-Object System.Threading.Mutex($false, 'Local\ANCAPDailyNews')
if (!$mutex.WaitOne(0)) { return }
try {
    python "$PSScriptRoot\news_task.py" $end.ToString('yyyy-MM-dd') $utc.ToString('o') $folder $slot
    if ($LASTEXITCODE -ne 0) { throw 'News worker failed. Inspect receipts before retrying.' }
} finally { $mutex.ReleaseMutex(); $mutex.Dispose() }
