<#
.SYNOPSIS
Adds, removes, or checks the repository's LiveControl directory on the current terminal's PATH.
.PARAMETER Action
Add puts LiveControl first on PATH. Remove clears its entry. Status reports the current setup.
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('Add', 'Remove', 'Status')]
    [string] $Action = 'Add'
)

$scriptsPath = Join-Path $PSScriptRoot '.venv\Scripts'
$launcher = Join-Path $scriptsPath 'livecontrol.exe'
$entries = @()
if ($env:Path) {
    $entries = $env:Path.Split(';')
}

# Tolerate quotes, slash direction, and trailing separators in existing entries.
$otherEntries = @($entries | Where-Object {
    $_.Trim('"').Replace('/', '\').TrimEnd('\') -ne $scriptsPath
})

switch ($Action) {
    'Add' {
        if (-not (Test-Path -LiteralPath $launcher -PathType Leaf)) {
            throw "LiveControl is missing at '$launcher'. Install it using the Windows instructions in livecontrol/README.md."
        }
        $env:Path = (@($scriptsPath) + $otherEntries) -join ';'
        Write-Output "LiveControl added to this terminal's PATH."
    }
    'Remove' {
        if ($otherEntries.Count -ne $entries.Count) {
            $env:Path = $otherEntries -join ';'
        }
        Write-Output "LiveControl directory is absent from this terminal's PATH."
    }
    'Status' {
        $command = Get-Command livecontrol -ErrorAction SilentlyContinue
        [pscustomobject]@{
            ScriptsDirectory = $scriptsPath
            Installed        = Test-Path -LiteralPath $launcher -PathType Leaf
            OnPath           = $otherEntries.Count -ne $entries.Count
            ResolvedCommand  = if ($command) { $command.Definition } else { $null }
        }
    }
}
