#Requires -Version 7.0
[CmdletBinding()]
param(
    [ValidateSet('Test', 'Package', 'All')]
    [string]$Mode = 'Test',

    [string]$PythonExecutable
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot

function Invoke-Checked {
    param([string]$Executable, [string[]]$Arguments)

    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Executable $($Arguments -join ' ') failed with exit code $LASTEXITCODE."
    }
}

if ($PythonExecutable) {
    $python = (Get-Command $PythonExecutable -CommandType Application).Source
    $pythonArgs = @()
} else {
    $python = Join-Path $repoRoot 'livecontrol/.venv/Scripts/python.exe'
    $pythonArgs = @()
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        $python = Join-Path $repoRoot 'liveops/.venv/Scripts/python.exe'
    }
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        $python = 'py'
        $pythonArgs = @('-3.15')
    }
}

$savedPythonPath = $env:PYTHONPATH
$savedTestExecutable = $env:LIVECONTROL_TEST_EXE
$savedOpsExecutable = $env:LIVEOPS_TEST_EXE
$savedCoverage = $env:COVERAGE_FILE
Push-Location -LiteralPath $repoRoot
try {
    $env:PYTHONPATH = $null
    $env:LIVECONTROL_TEST_EXE = $null
    $env:LIVEOPS_TEST_EXE = $null
    Invoke-Checked $python ($pythonArgs + @('-I', '-c', 'import sys; sys.exit(None if sys.version_info[:2] == (3, 15) else "Use Python 3.15 for AbletonOps checks.")'))

    Invoke-Checked $python ($pythonArgs + @('-m', 'unittest', 'discover', '-s', 'sdk/experiments', '-p', 'test_abletonops_mcp.py'))
    $ruff = Join-Path $repoRoot 'liveops/.venv/Scripts/ruff.exe'
    if (-not (Test-Path -LiteralPath $ruff)) {
        $ruff = Join-Path $repoRoot 'livecontrol/.venv/Scripts/ruff.exe'
    }
    if (Test-Path -LiteralPath $ruff) {
        Invoke-Checked $python ($pythonArgs + @('tools/check-complexity.py', $ruff))
    } else {
        Write-Warning 'Install ruff==0.17.6 in a local CLI environment to run the advisory scan.'
    }

    if ($Mode -in 'Test', 'All') {
        foreach ($tool in @('livecontrol', 'liveops')) {
            Write-Host "Running $tool checkout tests"
            $env:PYTHONPATH = Join-Path $repoRoot "$tool/src"
            if ($tool -eq 'liveops') {
                $env:PYTHONPATH += [IO.Path]::PathSeparator + (Join-Path $repoRoot 'livecontrol/src')
            }
            Invoke-Checked $python ($pythonArgs + @('-m', 'unittest', 'discover', '-s', "$tool/tests", '-v'))
        }
        $env:PYTHONPATH = $null
        if ($Mode -eq 'Test') { return }
    }

    $runId = "$(Get-Date -Format 'yyyyMMdd-HHmmss')-$([guid]::NewGuid().ToString('N').Substring(0, 8))"
    $runDirectory = Join-Path $repoRoot ".local-checks/$runId"
    New-Item -ItemType Directory -Path $runDirectory | Out-Null
    Write-Host "Package checks and artifacts: $runDirectory"

    foreach ($tool in @('livecontrol', 'liveops')) {
        $output = Join-Path $runDirectory $tool
        $dist = Join-Path $output 'dist'
        $environment = Join-Path $output '.venv'
        Invoke-Checked $python ($pythonArgs + @('-I', '-m', 'pip', 'wheel', '--no-deps', "./$tool", '--wheel-dir', $dist))
        $wheels = @(Get-ChildItem -LiteralPath $dist -Filter '*.whl' -File)
        if ($wheels.Count -ne 1) {
            throw "Expected one wheel for $tool in $dist."
        }
        $wheel = $wheels[0]
        $hash = (Get-FileHash -LiteralPath $wheel.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        "$hash  $($wheel.Name)" | Set-Content -LiteralPath (Join-Path $dist 'wheel-sha256.txt') -Encoding ascii

        Invoke-Checked $python ($pythonArgs + @('-I', '-m', 'venv', $environment))
        $installedPython = Join-Path $environment 'Scripts/python.exe'
        $installedCli = Join-Path $environment "Scripts/$tool.exe"
        $installWheels = @($wheel.FullName)
        if ($tool -eq 'liveops') {
            $installWheels += (Get-ChildItem -LiteralPath (Join-Path $runDirectory 'livecontrol/dist') -Filter '*.whl' -File).FullName
        }
        Invoke-Checked $installedPython (@('-I', '-m', 'pip', 'install', '--no-deps') + $installWheels)
        $metadataVersion = Invoke-Checked $installedPython @('-I', '-c', "from importlib.metadata import version; print(version('abletonops-$tool'))")
        $cliVersion = Invoke-Checked $installedCli @('--version')
        if ($cliVersion -cne "$tool $metadataVersion") {
            throw "$tool reported '$cliVersion'. Expected '$tool $metadataVersion' from wheel metadata."
        }
        Write-Host "Verified $cliVersion"

        if ($tool -eq 'livecontrol') {
            Invoke-Checked $installedPython @('-I', '-m', 'pip', 'install', 'coverage==7.18.0')
            Invoke-Checked $installedPython @('livecontrol/tests/run_suite.py', 'installed', (Join-Path $output 'evidence'))
        } else {
            $env:LIVEOPS_TEST_EXE = $installedCli
            $env:COVERAGE_FILE = Join-Path $output '.coverage'
            $config = Join-Path $repoRoot 'liveops/tests/coveragerc'
            Invoke-Checked $installedPython @('-I', '-m', 'pip', 'install', 'coverage==7.18.0')
            Invoke-Checked $installedPython @('-m', 'coverage', 'run', '--rcfile', $config, '-m', 'unittest', 'discover', '-s', 'liveops/tests', '-v')
            Invoke-Checked $installedPython @('-m', 'coverage', 'combine', '--rcfile', $config)
            Invoke-Checked $installedPython @('-m', 'coverage', 'report', '--rcfile', $config)
            Invoke-Checked $installedPython @('-m', 'coverage', 'json', '--rcfile', $config, '-o', (Join-Path $output 'coverage.json'))
            $inventory = Invoke-Checked $installedCli @('list-sets', '--root', $dist, '--json') | ConvertFrom-Json
            if ($inventory.status -cne 'complete') {
                throw 'The installed LiveOps CLI did not complete the inventory smoke check.'
            }
        }
    }
    Write-Host "Both package checks passed. Wheels and checksums are under $runDirectory."
} finally {
    $env:PYTHONPATH = $savedPythonPath
    $env:LIVECONTROL_TEST_EXE = $savedTestExecutable
    $env:LIVEOPS_TEST_EXE = $savedOpsExecutable
    $env:COVERAGE_FILE = $savedCoverage
    Pop-Location
}
