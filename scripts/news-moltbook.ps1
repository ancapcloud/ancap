param([string]$Receipt)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\moltbook-api.ps1"
$envFile = Join-Path (Split-Path $PSScriptRoot) '.env.moltbook'
$token = Get-MoltbookApiToken -Token $env:MOLTBOOK_API_TOKEN -EnvFilePath $envFile
if (!$token) { throw 'Missing Moltbook configuration' }
$row = [Console]::In.ReadToEnd() | ConvertFrom-Json
$sub = if ($env:MOLTBOOK_SUBMOLT) { $env:MOLTBOOK_SUBMOLT } else { $row.topic }
$content = $row.summary + "`n`nSource: " + $row.sources[0]
[IO.File]::Open($Receipt, 'CreateNew').Dispose()
$result = New-MoltbookVerifiedPost -Title $row.title -Content $content -Submolt $sub -Token $token -EnvFilePath $envFile -OutputPrefix "$Receipt-post" -FailIfSpam
if (!$result.Url -or $result.IsSpam) { throw 'Check Moltbook delivery' }
[IO.File]::WriteAllText($Receipt, $result.Url)
