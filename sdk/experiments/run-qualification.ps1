param(
    [Parameter(Mandatory)][ValidatePattern('^[A-Za-z0-9][A-Za-z0-9-]*$')][string]$Name,
    [Parameter(Mandatory)][string[]]$Model,
    [ValidateRange(8192, 262144)][int]$Context = 16384,
    [ValidateRange(1024, 65535)][int]$Port = 11436,
    [ValidateSet('screen', 'context', 'qualification', 'fixtures')][string]$Schedule = 'screen',
    [ValidateSet('gpu', 'hybrid', 'cpu')][string]$Placement = 'gpu',
    [ValidateSet('f16', 'q8_0', 'q4_0')][string]$Cache = 'f16',
    [ValidateSet('default', 'none', 'low', 'medium', 'high')][string]$Reasoning = 'default',
    [string]$KeepAlive = '5m',
    [ValidateRange(0, 131072)][int]$FitTargetMiB = 0,
    [switch]$ProbeSampling,
    [switch]$PreflightOnly,
    [switch]$HandoffGuidance,
    [switch]$ReceiptGated,
    [switch]$Resume
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$python = (Get-Command python).Source
$ollama = (Get-Command ollama).Source
$endpoint = "http://127.0.0.1:$Port"
$listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
try { $listener.Start() } finally { $listener.Stop() }

function Get-TrialServerVersion {
    try { Invoke-RestMethod "$endpoint/api/version" -TimeoutSec 2 }
    catch { return $null }
}

$envOptions = @{
    OLLAMA_HOST = "127.0.0.1:$Port"
    OLLAMA_NO_CLOUD = '1'
    OLLAMA_CONTEXT_LENGTH = "$Context"
    OLLAMA_MAX_LOADED_MODELS = '1'
    OLLAMA_NUM_PARALLEL = '1'
    OLLAMA_KV_CACHE_TYPE = $Cache
    OLLAMA_FLASH_ATTENTION = '1'
    OLLAMA_KEEP_ALIVE = $KeepAlive
    OLLAMA_NOPRUNE = '1'
}
if ($FitTargetMiB) {
    $envOptions['LLAMA_ARG_FIT_TARGET'] = "$FitTargetMiB"
}
if ($Placement -eq 'cpu') {
    $envOptions['CUDA_VISIBLE_DEVICES'] = '-1'
    $envOptions['GGML_VK_VISIBLE_DEVICES'] = '-1'
}
$root = (New-Item -ItemType Directory -Path (Join-Path $repo '.local-checks') -Force).FullName
if ($root -ne (Join-Path $repo '.local-checks')) {
    throw 'Expected a local evidence directory'
}
$runtimeRoot = Join-Path $root "$Name-runtime"
$record = Join-Path $runtimeRoot 'settings.json'
if ($Resume) {
    $original = Get-Content -LiteralPath $record -Raw | ConvertFrom-Json -AsHashtable
    if ($original.Count -ne $envOptions.Count) {
        throw 'Server settings differ from the original campaign'
    }
    foreach ($field in $envOptions.Keys) {
        if ($original[$field] -cne $envOptions[$field]) {
            throw "Server setting $field differs from the original campaign"
        }
    }
    $logs = New-Item -ItemType Directory -Path (Join-Path $runtimeRoot "resume-$([guid]::NewGuid().ToString('N'))")
} else {
    $logs = New-Item -ItemType Directory -Path $runtimeRoot
    $envOptions | ConvertTo-Json | Set-Content -LiteralPath $record -Encoding utf8NoBOM
}

$start = @{
    FilePath = $ollama; ArgumentList = 'serve'; Environment = $envOptions; WindowStyle = 'Hidden'
    WorkingDirectory = $repo; PassThru = $true
    RedirectStandardOutput = (Join-Path $logs.FullName 'stdout.log')
    RedirectStandardError = (Join-Path $logs.FullName 'stderr.log')
}
$server = Start-Process @start
try {
    $server.Id | Set-Content -LiteralPath (Join-Path $logs.FullName 'pid.txt')
    $deadline = [DateTime]::UtcNow.AddSeconds(40)
    do {
        if ($server.HasExited -or [DateTime]::UtcNow -ge $deadline) {
            throw "Trial server failed to start. See $($logs.FullName)"
        }
        $ready = Get-TrialServerVersion
        if ($null -eq $ready) { Start-Sleep -Milliseconds 500 }
    } until ($null -ne $ready)

    $runner = Join-Path $PSScriptRoot 'opencode/campaign.py'
    $arguments = @($runner, $Name, '--port', $Port, '--context', $Context, '--schedule', $Schedule,
        '--placement', $Placement, '--runtime-record', $record)
    foreach ($pin in $Model) { $arguments += @('--model', $pin) }
    if ($Reasoning -ne 'default') { $arguments += @('--reasoning-effort', $Reasoning) }
    if ($ProbeSampling) { $arguments += @('--temperature', '0.2', '--top-p', '0.8', '--seed', '6941') }
    if ($PreflightOnly) { $arguments += '--preflight-only' }
    if ($HandoffGuidance) { $arguments += '--handoff-guidance' }
    if ($ReceiptGated) { $arguments += '--receipt-gated' }
    if ($Resume) { $arguments += '--resume' }
    & $python @arguments
    $result = $LASTEXITCODE
} finally {
    if (-not $server.HasExited) {
        Stop-Process -InputObject $server
        $server.WaitForExit()
    }
}
exit $result
