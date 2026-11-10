<#!
.SYNOPSIS
Restores the checked-in PostgreSQL and simulator checkpoint snapshot.

.DESCRIPTION
Run this only for a fresh clone or an intentionally empty Docker setup. It
refuses to overwrite a database which already contains application tables.
After it completes, start the remaining services with `docker compose up -d`.
#>
[CmdletBinding()]
param(
    [string]$CheckpointVolume = "flight-intelligence_simulation_state"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$databaseSnapshot = Join-Path $root "database\snapshot.dump"
$checkpointSnapshot = Join-Path $root "runtime-snapshot\checkpoint.pkl"

foreach ($path in @($databaseSnapshot, $checkpointSnapshot)) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Required snapshot is missing: $path"
    }
}

Push-Location $root
try {
    # Do not let the API or worker write while restoring the two-part snapshot.
    docker compose stop api simulation 2>$null | Out-Null
    docker compose up -d database | Out-Null

    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        docker compose exec -T database pg_isready -U flightintelligence -d flight_intelligence 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) { break }
        Start-Sleep -Seconds 1
    }
    if ($LASTEXITCODE -ne 0) { throw "PostgreSQL did not become ready." }

    $tableCount = [int](docker compose exec -T database sh -lc 'psql -U flightintelligence -d flight_intelligence -Atc "select count(*) from pg_tables where schemaname = ''public''"')
    if ($tableCount -gt 0) {
        throw "Refusing to overwrite an existing database. For an intentional reset, run 'docker compose down -v' first, then run this script again."
    }

    $databaseId = (docker compose ps -q database).Trim()
    if (-not $databaseId) { throw "Database container was not found." }
    docker cp $databaseSnapshot "${databaseId}:/tmp/flight-intelligence.dump"
    docker compose exec -T database sh -lc "pg_restore --no-owner --no-acl -U flightintelligence -d flight_intelligence /tmp/flight-intelligence.dump"

    docker volume create $CheckpointVolume | Out-Null
    docker run --rm `
        -v "${CheckpointVolume}:/state" `
        -v "${root}/runtime-snapshot:/snapshot:ro" `
        alpine sh -lc "cp /snapshot/checkpoint.pkl /state/checkpoint.pkl"

    Write-Host "Snapshot restored. Start the application with: docker compose up -d --build"
}
finally {
    Pop-Location
}
