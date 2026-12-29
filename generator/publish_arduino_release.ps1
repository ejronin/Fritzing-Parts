param(
    [string]$Root = 'D:\Engineering\Fritzing-Parts'
)

$ErrorActionPreference = 'Stop'

$Parts = Join-Path $Root 'parts'
$Candidates = Join-Path $Parts 'arduino-candidates'
$Receipt = Join-Path $Root 'validation\arduino-release-qualification.json'

$Names = @(
    'fcc_arduino_uno_q.fzpz'
    'fcc_arduino_uno_q_2gb.fzpz'
    'fcc_arduino_ventuno_q.fzpz'
)

if (-not (Test-Path -LiteralPath $Receipt)) {
    throw 'Final qualification receipt does not exist. Release blocked.'
}

$Qualification = Get-Content -LiteralPath $Receipt -Raw |
    ConvertFrom-Json

$Required = @(
    'runtime_qualified'
    'pinout_qualified'
    'geometry_qualified'
    'artwork_qualified'
    'electrical_qualified'
    'spice_scope_qualified'
)

foreach ($Name in $Names) {
    $Source = Join-Path $Candidates $Name

    if (-not (Test-Path -LiteralPath $Source)) {
        throw "Missing candidate: $Name"
    }

    $Records = @(
        $Qualification.packages |
            Where-Object { $_.filename -eq $Name }
    )

    if ($Records.Count -ne 1) {
        throw "Missing or ambiguous qualification: $Name"
    }

    $Record = $Records[0]

    foreach ($Check in $Required) {
        if ($Record.$Check -ne $true) {
            throw "Qualification failed: $Name / $Check"
        }
    }

    $Hash = (Get-FileHash -LiteralPath $Source -Algorithm SHA256).Hash

    if ($Hash -ne $Record.sha256) {
        throw "Candidate hash mismatch: $Name"
    }
}

$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$Backup = Join-Path $Root "rollback\arduino-release-$Stamp"

New-Item -ItemType Directory -Path $Backup -Force |
    Out-Null

$Protected = @(
    Get-ChildItem -LiteralPath $Parts -Filter '*.fzpz' |
        Where-Object { $_.Name -notin $Names } |
        ForEach-Object {
            @{
                Path = $_.FullName
                Hash = (Get-FileHash -LiteralPath $_.FullName).Hash
            }
        }
)

$Existing = @()

foreach ($Name in $Names) {
    $Target = Join-Path $Parts $Name

    if (Test-Path -LiteralPath $Target) {
        Copy-Item -LiteralPath $Target -Destination $Backup
        $Existing += $Name
    }
}

try {
    foreach ($Name in $Names) {
        $Source = Join-Path $Candidates $Name
        $Target = Join-Path $Parts $Name

        Copy-Item -LiteralPath $Source -Destination $Target -Force

        $SourceHash = (Get-FileHash -LiteralPath $Source).Hash
        $TargetHash = (Get-FileHash -LiteralPath $Target).Hash

        if ($SourceHash -ne $TargetHash) {
            throw "Release verification failed: $Name"
        }

        Write-Host "PASS: Released $Name"
    }

    foreach ($Item in $Protected) {
        if ((Get-FileHash -LiteralPath $Item.Path).Hash -ne $Item.Hash) {
            throw "Protected component changed: $($Item.Path)"
        }
    }

    Write-Host 'PASS: Existing non-Arduino components preserved.'
    Write-Host "Release directory: $Parts"
    Write-Host "Rollback directory: $Backup"
}
catch {
    foreach ($Name in $Names) {
        $Target = Join-Path $Parts $Name

        if ($Name -in $Existing) {
            Copy-Item -LiteralPath (Join-Path $Backup $Name) `
                -Destination $Target -Force
        }
        elseif (Test-Path -LiteralPath $Target) {
            Remove-Item -LiteralPath $Target -Force
        }
    }

    throw
}
