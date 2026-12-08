param(
    [string]$ReleaseTag = "v3.0.2"
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
& (Join-Path $PSScriptRoot "restore_release_data.ps1") -ReleaseTag $ReleaseTag
Push-Location $projectRoot
try {
    docker compose -p flight-intelligence build
    if ($LASTEXITCODE -ne 0) { throw "Docker image build failed." }
    foreach ($volume in @('simulation_data', 'simulation_models')) {
        docker volume create --label "com.docker.compose.project=flight-intelligence" --label "com.docker.compose.volume=$volume" "flight-intelligence_$volume" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Could not create $volume volume." }
    }
    $helper = "flight-bootstrap-$([guid]::NewGuid().ToString('N'))"
    try {
        docker run -d --name $helper --mount 'type=volume,src=flight-intelligence_simulation_data,dst=/staging-data' --mount 'type=volume,src=flight-intelligence_simulation_models,dst=/staging-models' --entrypoint sleep flight-intelligence-simulation:latest infinity | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Could not start the volume staging container." }
        foreach ($entry in @(
            @{ Source = 'data'; Target = '/staging-data'; Marker = '/staging-data/gold/synthetic/train.parquet' },
            @{ Source = 'models'; Target = '/staging-models'; Marker = '/staging-models/trajectory_gru_best.pt' }
        )) {
            docker exec $helper test -e $entry.Marker
            if ($LASTEXITCODE -eq 0) {
                Write-Host "Existing $($entry.Source) volume preserved."
                continue
            }
            $contents = docker exec $helper sh -c "find $($entry.Target) -mindepth 1 -print -quit"
            if ($LASTEXITCODE -ne 0) { throw "Could not inspect $($entry.Source) volume." }
            if ($contents) { throw "$($entry.Source) volume is not empty but is missing its expected file; inspect it before continuing." }
            $source = Join-Path $projectRoot ($entry.Source + '\.')
            docker cp $source "${helper}:$($entry.Target)"
            if ($LASTEXITCODE -ne 0) { throw "Could not copy $($entry.Source) to Docker volume." }
        }
    }
    finally {
        docker rm -f $helper 2>$null | Out-Null
    }
    docker compose -p flight-intelligence up -d --no-build
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose failed to start." }
}
finally {
    Pop-Location
}
