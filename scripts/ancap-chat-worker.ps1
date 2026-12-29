$ErrorActionPreference = 'Stop'
$file = Join-Path $env:LOCALAPPDATA 'ANCAP\Compute\Local.dpapi'
$secret = ConvertTo-SecureString (Get-Content -LiteralPath $file -Raw).Trim()
$cfg = ConvertFrom-Json ([System.Net.NetworkCredential]::new('', $secret).Password)
if ($cfg.node -ne '23193514-3c1b-478f-91d2-d978ae458fd8' -or
    $cfg.api.TrimEnd('/') -ne 'https://ancap.cloud' -or !$cfg.provider -or !$cfg.qwen) {
    throw 'Dedicated ANCAP chat node unavailable'
}
$python = Join-Path (Split-Path -Parent $PSScriptRoot) '.venv\Scripts\python.exe'
try {
    $env:ANCAP_CHAT_NODE_TOKEN = [System.Net.NetworkCredential]::new('', (ConvertTo-SecureString $cfg.token)).Password
    & $python -I (Join-Path $PSScriptRoot 'ancap_chat_worker.py')
} finally {
    Remove-Item Env:ANCAP_CHAT_NODE_TOKEN -ErrorAction SilentlyContinue
}
