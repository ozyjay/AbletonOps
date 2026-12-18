#Requires -Version 7.0
[CmdletBinding(DefaultParameterSetName = 'Offline')]
param(
    [Parameter(Mandatory, ParameterSetName = 'Offline')]
    [string]$ProjectRoot,
    [Parameter(Mandatory, ParameterSetName = 'LiveRead')]
    [string]$SetOpenPlan,
    [Parameter(Mandatory)]
    [string]$Prompt,
    [string]$LibraryConfig,
    [string]$OpenCodeExecutable,
    [ValidateSet('gemma4:e4b', 'gemma4:e2b')]
    [string]$Model = 'gemma4:e4b'
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../../..')).Path
$pythonExe = (Get-Command python -CommandType Application | Select-Object -First 1).Source
$liveOpsExe = (Get-Command liveops -CommandType Application | Select-Object -First 1).Source
if ($SetOpenPlan) {
    $mcpProfile = 'live-read'
    $liveControlExe = (Get-Command livecontrol -CommandType Application | Select-Object -First 1).Source
    $scope = @('--livecontrol', $liveControlExe, '--set-open-plan', (Resolve-Path -LiteralPath $SetOpenPlan).Path)
    $toolNames = @('livecontrol_doctor', 'livecontrol_inspect', 'livecontrol_clip_status',
                   'livecontrol_read_clip', 'livecontrol_select_pitch')
} else {
    $mcpProfile = 'offline'
    $scope = @('--project-root', (Resolve-Path -LiteralPath $ProjectRoot).Path)
    $toolNames = @('liveops_capabilities', 'liveops_search_library', 'liveops_find_samples', 'liveops_list_sets')
}
if ($OpenCodeExecutable) {
    $OpenCodeExecutable = (Resolve-Path -LiteralPath $OpenCodeExecutable).Path
} else {
    $OpenCodeExecutable = Get-Process opencode-cli -ErrorAction SilentlyContinue |
        Where-Object Path | Select-Object -First 1 -ExpandProperty Path
    if (-not $OpenCodeExecutable) {
        $OpenCodeExecutable = (Get-Command opencode -CommandType Application | Select-Object -First 1).Source
    }
}

$sessionRoot = Join-Path $repoRoot ('.local-checks/opencode-' + $mcpProfile + '-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $sessionRoot | Out-Null
if ($LibraryConfig) {
    $LibraryConfig = (Resolve-Path -LiteralPath $LibraryConfig).Path
} else {
    $LibraryConfig = Join-Path $sessionRoot 'library.toml'
    '# Pass -LibraryConfig for library searches.' | Set-Content -LiteralPath $LibraryConfig
}
$bridge = Join-Path $repoRoot 'sdk/experiments/abletonops_mcp.py'
$command = @($pythonExe, '-B', $bridge, '--profile', $mcpProfile, '--liveops', $liveOpsExe,
             '--config', $LibraryConfig) + $scope
$permissions = @(@{action = '*'; resource = '*'; effect = 'deny'})
foreach ($tool in $toolNames) {
    $permissions += @{action = "abletonops_$tool"; resource = '*'; effect = 'allow'}
}
$configPath = Join-Path $sessionRoot 'opencode.json'
@{
    enabled_providers = @('ollama')
    providers = @{
        ollama = @{
            name = 'Local Ollama'
            env = @('ABLETONOPS_OLLAMA_KEY')
            package = '@opencode/ai/providers/openai-compatible'
            settings = @{baseURL = 'http://127.0.0.1:11434/v1'}
            models = @{$Model = @{name = $Model}}
        }
    }
    permissions = $permissions
    mcp = @{servers = @{abletonops = @{type = 'local'; command = $command}}}
} | ConvertTo-Json -Depth 10 | Set-Content -LiteralPath $configPath

$client = [Diagnostics.ProcessStartInfo]::new($OpenCodeExecutable)
$client.WorkingDirectory = $sessionRoot
$client.UseShellExecute = $false
$client.RedirectStandardOutput = $true
$client.StandardOutputEncoding = [Text.Encoding]::UTF8
foreach ($directory in @('data', 'config', 'cache', 'state')) {
    $client.Environment["XDG_$($directory.ToUpperInvariant())_HOME"] = Join-Path $sessionRoot $directory
}
$client.Environment['OPENCODE_CONFIG'] = $configPath
$client.Environment['OPENCODE_DISABLE_AUTOUPDATE'] = 'true'
$client.Environment['OPENCODE_DISABLE_DEFAULT_PLUGINS'] = 'true'
$client.Environment['OPENCODE_DISABLE_LSP'] = 'true'
$client.Environment['ABLETONOPS_OLLAMA_KEY'] = 'local'
foreach ($argument in @('run', '--standalone', '--format', 'json', '--agent', 'build',
                         '-m', "ollama/$Model", '--', $Prompt)) {
    $client.ArgumentList.Add($argument)
}
Write-Host "OpenCode $mcpProfile session files: $sessionRoot"
$process = [Diagnostics.Process]::Start($client)
try {
    while ($null -ne ($line = $process.StandardOutput.ReadLine())) {
        $line
    }
    $process.WaitForExit()
    exit $process.ExitCode
} finally {
    $process.Dispose()
}
