#requires -Version 5.1
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$InputImage,
    [Parameter(Mandatory = $true)][string]$OutputRoot,
    [string]$TextManifest,
    [ValidateSet('ppt', 'ai')][string]$Application,
    [ValidateRange(0, 1000000)][int]$EstimatedCredits = 1,
    [ValidateSet('Quick','Trace','Anime')][string]$Mode = 'Quick',
    [ValidateScript({ $_ -gt 0 -and $_ -le 3.0 })][double]$MaxCursorCmPerSecond = 3.0,
    [switch]$ApproveHighCost,
    [Parameter(DontShow = $true)][switch]$GradientTracing
)
$ErrorActionPreference = 'Stop'
if ($GradientTracing) {
    if (-not $ApproveHighCost) { throw 'CREDIT_CONFIRM_REQUIRED|estimated=5' }
    $EstimatedCredits = 5
}
if ($Mode -ne 'Anime' -and -not $Application) { throw 'Application is required for native drawing' }
if ($GradientTracing -or $Mode -eq 'Anime') {
    if ($Mode -ne 'Trace' -and $PSBoundParameters.ContainsKey('MaxCursorCmPerSecond')) {
        throw 'MaxCursorCmPerSecond requires Trace mode'
    }
    $workflowArgs = @('--input-image', $InputImage, '--output-root', $OutputRoot,
        '--estimated-credits', $EstimatedCredits, '--mode', $Mode.ToLowerInvariant())
    if ($Mode -eq 'Trace') {
        $workflowArgs += @('--max-cursor-cm-per-second', $MaxCursorCmPerSecond.ToString([CultureInfo]::InvariantCulture))
    }
    if ($Application) { $workflowArgs += @('--application', $Application) }
    if ($TextManifest) { $workflowArgs += @('--text-manifest', $TextManifest) }
    if ($ApproveHighCost) { $workflowArgs += '--approve-high-cost' }
    if ($GradientTracing) { $workflowArgs += '--gradient-tracing' }
    & py -3 -X utf8 (Join-Path $PSScriptRoot 'run_from_image.py') @workflowArgs
    if ($LASTEXITCODE -ne 0) { throw 'Drawing workflow interrupted. Check the saved job before continuing.' }
    return
}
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
