[CmdletBinding()]
param(
    [switch]$PreviewOnly,
    [switch]$RollbackLatest,
    [string]$SourceDirectory
)

$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot

$Python = Join-Path $Root `
    'environments\pdf312\Scripts\python.exe'

$Engine = Join-Path $Root `
    'generator\publish_fritzing_library.py'

$Installed = Join-Path $env:APPDATA `
    'Fritzing\Fritzing\local_parts\user'

$Documents = [Environment]::GetFolderPath('MyDocuments')
$Mine = Join-Path $Documents 'Fritzing\bins\my_parts.fzb'

if (-not $SourceDirectory) {
    $SourceDirectory = Join-Path $Root 'parts\system-candidates'
}

if ($PreviewOnly -and $RollbackLatest) {
    throw 'Preview and rollback are mutually exclusive.'
}

if (-not $PreviewOnly) {
    if (Get-Process -Name Fritzing -ErrorAction SilentlyContinue) {
        throw 'Close Fritzing normally before publication.'
    }
}

foreach ($Path in @($Python, $Engine, $Installed, $Mine)) {
    if (-not (Test-Path -LiteralPath $Path)) {
        throw "Required path missing: $Path"
    }
}

$Arguments = @(
    $Engine
    '--root'
    $Root
    '--installed'
    $Installed
    '--mine'
    $Mine
    '--source'
    $SourceDirectory
)

if ($PreviewOnly) {
    $Arguments += '--preview'
}

if ($RollbackLatest) {
    $Arguments += '--rollback'
}

& $Python @Arguments

if ($LASTEXITCODE -ne 0) {
    throw 'Fritzing publication operation failed.'
}
