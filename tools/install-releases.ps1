#Requires -Version 7.0
<#
.SYNOPSIS
Installs the latest published LiveControl and LiveOps releases for the current Windows user.
.PARAMETER PythonExecutable
Optional path to a Python 3.15 executable. By default the script uses py -3.15.
#>
[CmdletBinding()]
param([string] $PythonExecutable)

$ErrorActionPreference = 'Stop'

if (-not $IsWindows) { throw 'The AbletonOps release installer requires Windows.' }

function Get-PublishedReleases {
    $api = 'https://api.github.com/repos/ozyjay/AbletonOps/releases'
    $headers = @{ Accept = 'application/vnd.github+json' }
    for ($page = 1; ; $page++) {
        $batch = Invoke-RestMethod -Uri "${api}?per_page=100&page=$page" -Headers $headers -TimeoutSec 60
        $batch | Where-Object { $_.published_at -and -not $_.draft -and -not $_.prerelease }
        if (@($batch).Count -lt 100) { break }
    }
}

function Save-VerifiedWheel($Release, [string] $Tool, [string] $Version, [string] $Directory) {
    $wheelName = "abletonops_${Tool}-$Version-py3-none-any.whl"
    $wheel = $Release.assets | Where-Object name -CEQ $wheelName
    $checksum = $Release.assets | Where-Object name -CEQ 'wheel-sha256.txt'
    if (-not $wheel -or -not $checksum) {
        throw "Release $($Release.tag_name) must include $wheelName and wheel-sha256.txt."
    }

    $wheelPath = Join-Path $Directory $wheelName
    $checksumPath = Join-Path $Directory "$Tool-sha256.txt"
    $downloadRoot = "https://github.com/ozyjay/AbletonOps/releases/download/$($Release.tag_name)"
    Invoke-WebRequest -Uri "$downloadRoot/$wheelName" -OutFile $wheelPath -TimeoutSec 60
    Invoke-WebRequest -Uri "$downloadRoot/wheel-sha256.txt" -OutFile $checksumPath -TimeoutSec 60

    $record = (Get-Content -LiteralPath $checksumPath -Raw).Trim()
    if ($record -notmatch "^([0-9a-fA-F]{64})[ \t]+$([regex]::Escape($wheelName))$") {
        throw "Invalid SHA-256 record for $wheelName."
    }
    $actualHash = (Get-FileHash -LiteralPath $wheelPath -Algorithm SHA256).Hash
    if ($actualHash -ine $Matches[1] -or ($wheel.digest -and $wheel.digest -ine "sha256:$actualHash")) {
        throw "SHA-256 verification failed for $wheelName."
    }
    Write-Host "Verified $wheelName"
    $wheelPath
}

function ConvertTo-ComparablePath([string] $Entry) {
    $value = [Environment]::ExpandEnvironmentVariables($Entry.Trim().Trim('"'))
    if ([IO.Path]::IsPathFullyQualified($value)) {
        $value = [IO.Path]::GetFullPath($value)
    }
    $value.Replace('/', '\').TrimEnd('\')
}

function Set-ReleasedUserPath([string] $Scripts, [string] $Checkout) {
    $key = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey('Environment')
    try {
        $options = [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames
        $raw = [string]$key.GetValue('Path', '', $options)
        $kind = if ('Path' -in $key.GetValueNames()) { $key.GetValueKind('Path') }
                else { [Microsoft.Win32.RegistryValueKind]::ExpandString }
        $entries = if ($raw) { $raw.Split(';') }
        $remaining = foreach ($entry in $entries) {
            $comparable = ConvertTo-ComparablePath $entry
            if ($comparable -ine $Scripts -and $comparable -ine $Checkout -and
                -not $comparable.StartsWith("$Checkout\", [StringComparison]::OrdinalIgnoreCase)) {
                $entry
            }
        }
        $updated = (@($Scripts) + @($remaining | Where-Object { $null -ne $_ })) -join ';'
        if ($updated -cne $raw) { $key.SetValue('Path', $updated, $kind) }
    } finally {
        $key.Dispose()
    }
}

function Remove-InstallDirectory([string] $Parent, [string] $Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $resolved = Get-Item -LiteralPath $Path -Force
    if (-not $resolved.PSIsContainer -or $resolved.Parent.FullName -ine $Parent -or
        ($resolved.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Refusing to remove unexpected directory '$Path'."
    }
    Remove-Item -LiteralPath $resolved.FullName -Recurse -Force
}

$checkout = (Get-Item -LiteralPath (Join-Path $PSScriptRoot '..')).FullName
$localAppData = [Environment]::GetFolderPath('LocalApplicationData')
$installRoot = [IO.Path]::GetFullPath((Join-Path $localAppData 'Programs\AbletonOps'))
if ($installRoot -ieq $checkout -or $installRoot.StartsWith("$checkout\", [StringComparison]::OrdinalIgnoreCase)) {
    throw 'The release installation must be outside the AbletonOps checkout.'
}

if ($PythonExecutable) {
    $python = (Get-Item -LiteralPath $PythonExecutable).FullName
} else {
    $launcher = (Get-Command py.exe -CommandType Application).Source
    $python = & $launcher -3.15 -c 'import sys; print(sys.executable)'
    if ($LASTEXITCODE -or -not $python) { throw 'Could not locate Python 3.15. Use -PythonExecutable to specify it.' }
}
& $python -I -c 'import sys; sys.exit(sys.version_info[:2] != (3, 15))'
if ($LASTEXITCODE) { throw 'Install Python 3.15 or use -PythonExecutable to specify its location.' }

# Notify Explorer after updating the registry so newly opened apps get the refreshed PATH.
if (-not ('AbletonOps.ReleaseInstaller.NativeMethods' -as [type])) {
    Add-Type -Namespace AbletonOps.ReleaseInstaller -Name NativeMethods -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("user32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)]
public static extern System.IntPtr SendMessageTimeout(System.IntPtr window, uint message,
    System.UIntPtr wParam, string lParam, uint flags, uint timeout, out System.UIntPtr result);
'@
}

$releases = @(Get-PublishedReleases)
$downloadRoot = [IO.Path]::GetTempPath().TrimEnd('\')
$staging = Join-Path $downloadRoot ('abletonops-release-' + [guid]::NewGuid().ToString('N'))
$environment = Join-Path $installRoot '.venv'
$scripts = Join-Path $environment 'Scripts'
$backup = Join-Path $installRoot ('.venv-previous-' + [guid]::NewGuid().ToString('N'))
$lock = $null
try {
    $null = New-Item -ItemType Directory -Path $staging
    $versions = [ordered]@{}
    $wheels = foreach ($tool in @('livecontrol', 'liveops')) {
        $candidates = foreach ($release in $releases) {
            if ($release.tag_name -cmatch "^$tool-v([0-9]+\.[0-9]+\.[0-9]+)$") {
                [pscustomobject]@{ Release = $release; Version = [version]$Matches[1] }
            }
        }
        $latest = $candidates | Sort-Object Version -Descending | Select-Object -First 1
        if (-not $latest) { throw "No published stable $tool release was found." }
        $versions[$tool] = $latest.Version.ToString()
        Save-VerifiedWheel $latest.Release $tool $versions[$tool] $staging
    }

    $root = New-Item -ItemType Directory -Path $installRoot -Force
    if ($root.FullName -ine $installRoot -or ($root.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Expected a regular install directory at '$installRoot'."
    }
    $lock = [IO.File]::Open((Join-Path $installRoot 'install.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
    if (Test-Path -LiteralPath $environment) {
        $existing = Get-Item -LiteralPath $environment -Force
        if ($existing.FullName -ine $environment -or ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            -not (Test-Path -LiteralPath (Join-Path $environment 'pyvenv.cfg') -PathType Leaf)) {
            throw "Expected a Python virtual environment at '$environment'."
        }
        Move-Item -LiteralPath $environment -Destination $backup
    }

    try {
        # Create launchers in their final location because virtual environments are not portable.
        & $python -I -m venv $environment
        if ($LASTEXITCODE) { throw 'Could not create the release virtual environment.' }
        & (Join-Path $scripts 'python.exe') -I -m pip --isolated install --no-index --no-deps @wheels
        if ($LASTEXITCODE) { throw 'Could not install the verified wheels.' }
        foreach ($tool in $versions.Keys) {
            $actual = & (Join-Path $scripts "$tool.exe") --version
            if ($LASTEXITCODE -or $actual -cne "$tool $($versions[$tool])") {
                throw "Installed $tool version did not match the release tag."
            }
        }
        Set-ReleasedUserPath $scripts $checkout
    } catch {
        Remove-InstallDirectory $installRoot $environment
        if (Test-Path -LiteralPath $backup) { Move-Item -LiteralPath $backup -Destination $environment }
        throw
    }

    try {
        Remove-InstallDirectory $installRoot $backup
    } catch {
        Write-Warning "The upgrade succeeded. The previous environment remains at '$backup'."
    }
} finally {
    if ($lock) { $lock.Dispose() }
    Remove-InstallDirectory $downloadRoot $staging
}

$result = [UIntPtr]::Zero
$null = [AbletonOps.ReleaseInstaller.NativeMethods]::SendMessageTimeout(
    [IntPtr]0xffff, 0x1a, [UIntPtr]::Zero, 'Environment', 2, 1000, [ref]$result)
Write-Host "Installed LiveControl $($versions.livecontrol) and LiveOps $($versions.liveops)."
Write-Host 'Open a fresh PowerShell and run livecontrol --version and liveops --version.'
