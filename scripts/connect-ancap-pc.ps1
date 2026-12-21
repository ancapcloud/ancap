# Interactive production pairing. Never put the node token in a command line.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][guid]$NodeId,
    [ValidateSet("Local","Server")][string]$Profile = "Local"
)
$ErrorActionPreference = "Stop"
$agent = Join-Path $PSScriptRoot "compute-node.ps1"
$old = @{}
try {
    foreach ($key in "ANCAP_NODE_ID","ANCAP_API","ANCAP_QWEN","ANCAP_AI_TRIAL") {
        $old[$key] = [Environment]::GetEnvironmentVariable($key)
    }
    $env:ANCAP_NODE_ID = $NodeId.ToString()
    $env:ANCAP_API = "https://ancap.cloud"
    $env:ANCAP_QWEN = [string][int]($Profile -eq "Local")
    $env:ANCAP_AI_TRIAL = "0"
    Write-Host "ancap.cloud | $Profile | $NodeId"
    Write-Host "Enter only the value after ANCAP_NODE_TOKEN= from your node registration."
    & $agent -Action Install -Profile $Profile
    & $agent -Action Status -Profile $Profile
} finally {
    foreach ($key in $old.Keys) {
        [Environment]::SetEnvironmentVariable($key,$old[$key])
    }
}
