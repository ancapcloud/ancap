$ErrorActionPreference = 'Stop'
$file = Join-Path $env:LOCALAPPDATA 'ANCAP\node.env'
$cfg = ConvertFrom-StringData -StringData (Get-Content -LiteralPath $file -Raw)
if ($cfg.ANCAP_NODE_ID -ne '5f4e2be9-1388-472b-b560-8a8071027c08' -or
    $cfg.ANCAP_API.TrimEnd('/') -ne 'https://api.ancap.cloud' -or
    $cfg.ANCAP_ISOLATED -ne '1' -or !$cfg.ANCAP_NODE_TOKEN) {
    throw 'Dedicated ANCAP chat node unavailable'
}
$python = Join-Path (Split-Path -Parent $PSScriptRoot) '.venv\Scripts\python.exe'
try {
    $env:ANCAP_CHAT_NODE_TOKEN = $cfg.ANCAP_NODE_TOKEN
    & $python -I (Join-Path $PSScriptRoot 'ancap_chat_worker.py')
} finally {
    Remove-Item Env:ANCAP_CHAT_NODE_TOKEN -ErrorAction SilentlyContinue
}
