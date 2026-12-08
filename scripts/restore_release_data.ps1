param(
    [string]$ReleaseTag = "v3.0.2",
    [string]$AssetName = "flight-intelligence-v3-data.zip"
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$dataDirectory = Join-Path $projectRoot "data"
$target = Join-Path $dataDirectory "gold\synthetic\train.parquet"
$manifestPath = Join-Path $PSScriptRoot "release-data-manifest.json"

if (Test-Path -LiteralPath $target) {
    Write-Host "Training data already exists at $target"
    exit 0
}

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) {
    throw "GitHub CLI (gh) is required to download this private-release asset. Install it, run 'gh auth login', then retry."
}

$manifest = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
if ($manifest.releaseTag -ne $ReleaseTag -or $manifest.assetName -ne $AssetName) {
    throw "This restore script expects $($manifest.releaseTag)/$($manifest.assetName). Pass matching values or update the manifest."
}

$downloadDirectory = Join-Path ([System.IO.Path]::GetTempPath()) ("flight-intelligence-" + [guid]::NewGuid())
New-Item -ItemType Directory -Force -Path $downloadDirectory | Out-Null
try {
    gh release download $ReleaseTag --repo Vivan-23/flight-intelligence --pattern $AssetName --dir $downloadDirectory
    $archive = Join-Path $downloadDirectory $AssetName
    $actualHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $archive).Hash.ToLowerInvariant()
    if ($actualHash -ne $manifest.sha256.ToLowerInvariant()) {
        throw "Dataset checksum mismatch. Expected $($manifest.sha256), received $actualHash."
    }

    New-Item -ItemType Directory -Force -Path $dataDirectory | Out-Null
    Expand-Archive -LiteralPath $archive -DestinationPath $dataDirectory -Force
    if (-not (Test-Path -LiteralPath $target)) {
        throw "Archive restored but expected $target was not found."
    }
    Write-Host "Restored verified training data to $dataDirectory"
}
finally {
    Remove-Item -LiteralPath $downloadDirectory -Recurse -Force -ErrorAction SilentlyContinue
}
