#Requires -Version 7.0
<#
.SYNOPSIS
Initializes or adds roots to the default LiveOps library config.
.PARAMETER UserLibraryPath
Path to the Ableton User Library. Overrides discovery from Live's preferences.
.PARAMETER CoreLibraryPath
Path to Live's installed Resources\Core Library folder.
.PARAMETER FactoryPacksPath
Path to the folder containing the installed factory Packs.
.PARAMETER ProjectsPath
Path to the folder containing saved Ableton Projects.
.PARAMETER Refresh
Refreshes all configured roots using the installed liveops executable.
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string] $UserLibraryPath,
    [string] $CoreLibraryPath,
    [string] $FactoryPacksPath,
    [string] $ProjectsPath,
    [switch] $Refresh
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false

if (-not $IsWindows) { throw 'LiveOps library setup requires Windows.' }
if (-not $env:LOCALAPPDATA) { throw 'LOCALAPPDATA is unset.' }

function Find-UserLibrary {
    $abletonDirectory = if ($env:APPDATA) { Join-Path $env:APPDATA 'Ableton' }
    if ($abletonDirectory -and (Test-Path -LiteralPath $abletonDirectory -PathType Container)) {
        $preferences = Get-ChildItem -LiteralPath $abletonDirectory -Directory -Filter 'Live *' |
            ForEach-Object {
                $path = Join-Path $_.FullName 'Preferences\Library.cfg'
                if (Test-Path -LiteralPath $path -PathType Leaf) { Get-Item -LiteralPath $path }
            } |
            Sort-Object LastWriteTimeUtc, FullName -Descending |
            Select-Object -First 1
        if ($preferences) {
            $libraryConfig = [xml]::new()
            $libraryConfig.XmlResolver = $null
            try {
                $libraryConfig.Load($preferences.FullName)
            } catch {
                throw "Could not read $($preferences.FullName). Pass -UserLibraryPath with the location from Live's Settings > Library. $($_.Exception.Message)"
            }
            $project = $libraryConfig.SelectSingleNode('//UserLibrary/LibraryProject')
            if ($project) {
                $parent = $project.SelectSingleNode('ProjectPath/@Value')
                $name = $project.SelectSingleNode('ProjectName/@Value')
                if ($parent.Value -and $name.Value) {
                    return Join-Path $parent.Value $name.Value
                }
            }
        }
    }

    $documents = [Environment]::GetFolderPath('MyDocuments')
    if ($documents) {
        return Join-Path $documents 'Ableton\User Library'
    }
}

$configDirectory = Join-Path $env:LOCALAPPDATA 'AbletonOps\LiveOps'
$configPath = Join-Path $configDirectory 'library.toml'
$configExists = Test-Path -LiteralPath $configPath -PathType Leaf
$requestedRoots = [ordered]@{}
if (-not $configExists -or $CoreLibraryPath -or $FactoryPacksPath -or $ProjectsPath) {
    if (-not $configExists -and -not $UserLibraryPath) { $UserLibraryPath = Find-UserLibrary }
    if (-not $configExists -and -not $UserLibraryPath) {
        throw "Could not find the Ableton User Library. Check Live's Settings > Library and pass -UserLibraryPath."
    }
    if ($UserLibraryPath) { $requestedRoots.user = @{ Path = $UserLibraryPath; Source = 'user_library' } }
    if ($CoreLibraryPath) { $requestedRoots.core_library = @{ Path = $CoreLibraryPath; Source = 'places' } }
    if ($FactoryPacksPath) { $requestedRoots.factory_packs = @{ Path = $FactoryPacksPath; Source = 'places' } }
    if ($ProjectsPath) { $requestedRoots.projects = @{ Path = $ProjectsPath; Source = 'projects' } }
}

$liveOps = $null
if ($Refresh -or ($configExists -and $requestedRoots.Count)) {
    $liveOps = Get-Command liveops -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $liveOps) { throw 'LiveOps is missing from PATH. Install it using the Windows instructions in liveops/README.md.' }
}

function Read-ConfiguredRoots([string] $Path) {
    $result = & $liveOps.Source library search --config $Path --limit 1 --json
    if ($LASTEXITCODE -ne 0) { throw "Could not read LiveOps config at '$Path'. $result" }
    ($result | ConvertFrom-Json).roots
}

function Get-NewRootTables($RequestedRoots, $ConfiguredRoots) {
    foreach ($name in $RequestedRoots.Keys) {
        $root = $RequestedRoots[$name]
        $folder = Get-Item -LiteralPath $root.Path -ErrorAction SilentlyContinue
        if (-not $folder -or $folder.PSProvider.Name -ne 'FileSystem' -or -not $folder.PSIsContainer) {
            throw "Library root '$name' must be an existing filesystem folder. Checked '$($root.Path)'."
        }
        $configured = $ConfiguredRoots | Where-Object name -CEQ $name
        if ($configured) {
            if ($configured.path.TrimEnd('\', '/') -ne $folder.FullName.TrimEnd('\', '/') -or $configured.source -cne $root.Source) {
                throw "Library root '$name' already points to '$($configured.path)' with source '$($configured.source)'. Edit '$configPath' to change it."
            }
            continue
        }
        # TOML basic strings accept the JSON escapes PowerShell uses for Windows paths.
        $tomlPath = ConvertTo-Json -InputObject $folder.FullName -Compress
        "[roots.$name]`npath = $tomlPath`nsource = '$($root.Source)'"
    }
}

$originalConfig = ''
$configuredRoots = @()
if ($configExists -and $requestedRoots.Count) {
    $originalConfig = [IO.File]::ReadAllText($configPath)
    $configuredRoots = @(Read-ConfiguredRoots $configPath)
}
$newTables = @(Get-NewRootTables $requestedRoots $configuredRoots)
if ($configExists -and -not $newTables.Count) { Write-Host "LiveOps config already exists at $configPath" }
if ($newTables.Count -and $PSCmdlet.ShouldProcess($configPath, 'Write missing library roots')) {
    $newline = [Environment]::NewLine
    $contents = $newTables -join ($newline + $newline)
    if ($configExists) {
        $separator = if ($originalConfig.EndsWith("`n")) { $newline } else { $newline + $newline }
        $contents = $originalConfig + $separator + $contents
    }
    [IO.Directory]::CreateDirectory($configDirectory) | Out-Null
    $stagedPath = Join-Path $configDirectory ".library-$([guid]::NewGuid()).toml"
    try {
        [IO.File]::WriteAllText($stagedPath, $contents + $newline)
        if ($configExists) {
            Read-ConfiguredRoots $stagedPath | Out-Null
            if ([IO.File]::ReadAllText($configPath) -cne $originalConfig) { throw "Library config changed during setup. Run the script again." }
            [IO.File]::Replace($stagedPath, $configPath, [NullString]::Value)
        } else {
            [IO.File]::Move($stagedPath, $configPath)
        }
    } finally {
        [IO.File]::Delete($stagedPath)
    }
    Write-Host "Saved library roots to $configPath"
    if (-not $Refresh) { Write-Host 'Run liveops library refresh --json to build the index.' }
}

if ($Refresh -and $PSCmdlet.ShouldProcess($configPath, 'Refresh the LiveOps library index')) {
    & $liveOps.Source library refresh --config $configPath --json
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
