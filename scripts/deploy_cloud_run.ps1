<#
.SYNOPSIS
  Deploys ClaimLens AI (FastAPI backend + Next.js frontend) to Google Cloud Run
  in a Tier-1 Always-Free region (default: us-central1).

.EXAMPLE
  .\scripts\deploy_cloud_run.ps1 -ProjectId "my-gcp-project-id"
#>

param(
    [Parameter(Mandatory = $true)]
    [string]$ProjectId,

    [string]$Region = "us-central1",

    [string]$GeminiApiKey = ""
)

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $PSScriptRoot

# Read GEMINI_API_KEY from .env if not passed as parameter
if (-not $GeminiApiKey) {
    $envFile = Join-Path $RootDir ".env"
    if (Test-Path $envFile) {
        $line = Get-Content $envFile | Where-Object { $_ -match "^GEMINI_API_KEY=" } | Select-Object -First 1
        if ($line) {
            $GeminiApiKey = ($line -split "=", 2)[1].Trim().Trim('"').Trim("'")
        }
    }
}

if (-not $GeminiApiKey) {
    throw "GEMINI_API_KEY not provided and not found in .env. Pass -GeminiApiKey 'AIza...'."
}

Write-Host ">>> Setting GCP project: $ProjectId (Region: $Region)" -ForegroundColor Cyan
gcloud config set project $ProjectId | Out-Null

Write-Host ">>> Enabling Cloud Run, Cloud Build & Artifact Registry APIs..." -ForegroundColor Cyan
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com --quiet
if ($LASTEXITCODE -ne 0) { throw "Failed to enable required GCP APIs." }

# Ensure Artifact Registry Docker repo exists (replaces deprecated gcr.io on new GCP projects)
$RepoName = "claimlens"
$ExistingRepos = gcloud artifacts repositories list --location $Region --format="value(name)"
if (-not ($ExistingRepos -match $RepoName)) {
    Write-Host ">>> Creating Artifact Registry repo '$RepoName' in $Region..." -ForegroundColor Cyan
    gcloud artifacts repositories create $RepoName `
        --repository-format=docker `
        --location=$Region `
        --description="ClaimLens AI container images" `
        --quiet
    if ($LASTEXITCODE -ne 0) { throw "Failed to create Artifact Registry repository." }
}

$RegistryBase = "$Region-docker.pkg.dev/$ProjectId/$RepoName"

# 1. Build & Deploy Backend (claimlens-api)
$BackendImage = "$RegistryBase/claimlens-api:latest"
Write-Host "`n>>> Building & deploying backend service: claimlens-api ..." -ForegroundColor Cyan

Push-Location $RootDir
try {
    Copy-Item "Dockerfile.backend" "Dockerfile" -Force
    try {
        gcloud builds submit --tag $BackendImage .
        if ($LASTEXITCODE -ne 0) { throw "Backend image build failed." }
    } finally {
        Remove-Item "Dockerfile" -Force -ErrorAction SilentlyContinue
    }

    gcloud run deploy claimlens-api `
        --image $BackendImage `
        --region $Region `
        --platform managed `
        --allow-unauthenticated `
        --memory 1Gi `
        --cpu 1 `
        --timeout 300 `
        --min-instances 0 `
        --max-instances 3 `
        --set-env-vars "GEMINI_API_KEY=$GeminiApiKey"
    if ($LASTEXITCODE -ne 0) { throw "Backend Cloud Run deploy failed." }

    $ApiUrl = (gcloud run services describe claimlens-api --region $Region --format="value(status.url)").Trim()
    Write-Host ">>> Backend live at: $ApiUrl" -ForegroundColor Green

    # 2. Build & Deploy Frontend (claimlens-web) pointing to $ApiUrl
    $FrontendImage = "$RegistryBase/claimlens-web:latest"
    Write-Host "`n>>> Building & deploying frontend service: claimlens-web ..." -ForegroundColor Cyan

    Push-Location (Join-Path $RootDir "frontend")
    $cbYaml = @"
steps:
- name: 'gcr.io/cloud-builders/docker'
  args: ['build', '--build-arg', 'NEXT_PUBLIC_API_BASE=$ApiUrl', '-t', '$FrontendImage', '.']
images:
- '$FrontendImage'
"@
    $cbPath = Join-Path (Get-Location) "cloudbuild.tmp.yaml"
    try {
        Set-Content -Path $cbPath -Value $cbYaml -Encoding UTF8
        gcloud builds submit --config $cbPath .
        if ($LASTEXITCODE -ne 0) { throw "Frontend image build failed." }
    } finally {
        Remove-Item $cbPath -Force -ErrorAction SilentlyContinue
        Pop-Location
    }

    gcloud run deploy claimlens-web `
        --image $FrontendImage `
        --region $Region `
        --platform managed `
        --allow-unauthenticated `
        --memory 512Mi `
        --cpu 1 `
        --min-instances 0 `
        --max-instances 3
    if ($LASTEXITCODE -ne 0) { throw "Frontend Cloud Run deploy failed." }

    $WebUrl = (gcloud run services describe claimlens-web --region $Region --format="value(status.url)").Trim()
    Write-Host "`n========================================================" -ForegroundColor Green
    Write-Host "ClaimLens AI deployed successfully on Google Cloud Run!" -ForegroundColor Green
    Write-Host "Frontend URL: $WebUrl" -ForegroundColor Green
    Write-Host "Backend URL : $ApiUrl" -ForegroundColor Green
    Write-Host "========================================================" -ForegroundColor Green
} finally {
    Pop-Location
}
