#Requires -Version 7.0
<#
.SYNOPSIS
Creates the default LiveOps library config for the current Windows user.
.PARAMETER UserLibraryPath
Path to the Ableton User Library. Overrides discovery from Live's preferences.
#>
[CmdletBinding(SupportsShouldProcess)]
param([string] $UserLibraryPath)

$ErrorActionPreference = 'Stop'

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
if (Test-Path -LiteralPath $configPath -PathType Leaf) {
    Write-Host "LiveOps config already exists at $configPath"
    return
}

if (-not $UserLibraryPath) { $UserLibraryPath = Find-UserLibrary }
if (-not $UserLibraryPath -or -not (Test-Path -LiteralPath $UserLibraryPath -PathType Container)) {
    throw "Could not find the Ableton User Library at '$UserLibraryPath'. Check Live's Settings > Library and pass -UserLibraryPath with that folder."
}
$library = Get-Item -LiteralPath $UserLibraryPath
if ($library.PSProvider.Name -ne 'FileSystem') { throw 'The Ableton User Library must be a filesystem folder.' }
$libraryPath = $library.FullName

if ($PSCmdlet.ShouldProcess($configPath, "Create LiveOps config for $libraryPath")) {
    # TOML basic strings accept the JSON escapes PowerShell uses for Windows paths.
    $tomlPath = ConvertTo-Json -InputObject $libraryPath -Compress
    $contents = @"
[roots.user]
path = $tomlPath
source = 'user_library'
"@
    [IO.Directory]::CreateDirectory($configDirectory) | Out-Null
    $stagedPath = Join-Path $configDirectory ".library-$([guid]::NewGuid()).tmp"
    try {
        [IO.File]::WriteAllText($stagedPath, $contents + [Environment]::NewLine)
        [IO.File]::Move($stagedPath, $configPath)
    } finally {
        [IO.File]::Delete($stagedPath)
    }
    Write-Host "Created $configPath for $libraryPath"
    Write-Host 'Run liveops library refresh --json to build the index.'
}
