#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$InputImage,
    [Parameter(Mandatory = $true)][string]$OutputRoot,
    [string]$TextManifest,
    [Parameter(Mandatory = $true)][ValidateSet('ppt', 'ai')][string]$Application,
    [ValidateRange(0, 1000000)][int]$EstimatedCredits = 1,
    [ValidateSet('Quick','Trace')][string]$Mode = 'Quick',
    [ValidateScript({ $_ -gt 0 -and $_ -le 3.0 })][double]$MaxCursorCmPerSecond = 3.0,
    [switch]$ApproveHighCost
)
$ErrorActionPreference = 'Stop'
if ($Application -ne 'ai' -and ($PSBoundParameters.ContainsKey('Mode') -or $PSBoundParameters.ContainsKey('MaxCursorCmPerSecond'))) {
    throw 'These drawing options require Illustrator'
}
if ($Mode -ne 'Trace' -and $PSBoundParameters.ContainsKey('MaxCursorCmPerSecond')) {
    throw 'MaxCursorCmPerSecond requires Trace mode'
}
$runner = if ($Application -eq 'ppt') { 'run_from_image.ps1' } else { 'run_illustrator_from_image.ps1' }
$arguments = @{ InputImage = $InputImage; OutputRoot = $OutputRoot; EstimatedCredits = $EstimatedCredits; ApproveHighCost = $ApproveHighCost }
if ($TextManifest) { $arguments.TextManifest = $TextManifest }
if ($Mode -eq 'Trace') {
    $arguments.Mode = $Mode
    $arguments.MaxCursorCmPerSecond = $MaxCursorCmPerSecond
}
& (Join-Path $PSScriptRoot $runner) @arguments
