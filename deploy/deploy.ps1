param(
    [Parameter(Mandatory = $true)][ValidatePattern('^[a-z][a-z0-9-]{4,28}[a-z0-9]$')][string]$ProjectId,
    [Parameter(Mandatory = $true)][ValidatePattern('^[a-z]+-[a-z]+[0-9]$')][string]$Region,
    [Parameter(Mandatory = $true)][ValidatePattern('^[a-z][a-z0-9-]{0,62}$')][string]$Instance,
    [Parameter(Mandatory = $true)][ValidatePattern('^[^\s@]+@[^\s@]+\.iam\.gserviceaccount\.com$')][string]$ServiceAccount
)

$ErrorActionPreference = 'Stop'
$gcloud = Get-Command gcloud -ErrorAction SilentlyContinue
if (-not $gcloud) { throw 'Google Cloud CLI (gcloud) is required. Install it, authenticate, and rerun this script.' }

$activeAccount = & $gcloud.Source auth list --filter='status:ACTIVE' --format='value(account)' 2>$null
if ($LASTEXITCODE -ne 0 -or -not $activeAccount) { throw 'No active Google Cloud account. Run gcloud auth login first.' }

$projectRoot = Split-Path -Parent $PSScriptRoot
$templatePath = Join-Path $PSScriptRoot 'cloudrun.yaml'
$generatedPath = Join-Path $PSScriptRoot ('.cloudrun-generated-' + [guid]::NewGuid().ToString('N') + '.yaml')
$imageTag = 'deploy-' + [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')
$image = "$Region-docker.pkg.dev/$ProjectId/omniops/app:$imageTag"

Push-Location $projectRoot
try {
    # Check prerequisites before starting a billable remote build.
    & $gcloud.Source artifacts repositories describe omniops --location=$Region --project=$ProjectId *> $null
    if ($LASTEXITCODE -ne 0) { throw "Artifact Registry repository 'omniops' is missing in $Region." }
    & $gcloud.Source sql instances describe $Instance --project=$ProjectId *> $null
    if ($LASTEXITCODE -ne 0) { throw "Cloud SQL instance '$Instance' is unavailable in project $ProjectId." }
    & $gcloud.Source iam service-accounts describe $ServiceAccount --project=$ProjectId *> $null
    if ($LASTEXITCODE -ne 0) { throw "Service account '$ServiceAccount' is unavailable in project $ProjectId." }
    foreach ($secret in @('omniops-database-url', 'omniops-jwt-secret', 'omniops-gemini-key')) {
        & $gcloud.Source secrets describe $secret --project=$ProjectId *> $null
        if ($LASTEXITCODE -ne 0) { throw "Secret Manager secret '$secret' is missing in project $ProjectId." }
    }

    Write-Host "Building $image ..."
    & $gcloud.Source builds submit --project=$ProjectId --region=$Region --tag=$image .
    if ($LASTEXITCODE -ne 0) { throw 'Cloud Build failed; Cloud Run was not updated.' }

    $yaml = [System.IO.File]::ReadAllText($templatePath)
    $yaml = $yaml.Replace('# Replace PROJECT_ID, REGION, INSTANCE, and SERVICE_ACCOUNT before use.', '# Rendered by deploy/deploy.ps1.')
    $yaml = $yaml.Replace('PROJECT_ID:REGION:INSTANCE', ('{0}:{1}:{2}' -f $ProjectId, $Region, $Instance))
    $yaml = $yaml.Replace('SERVICE_ACCOUNT@PROJECT_ID.iam.gserviceaccount.com', $ServiceAccount)
    $yaml = $yaml.Replace('REGION-docker.pkg.dev/PROJECT_ID/omniops/app:latest', $image)
    [System.IO.File]::WriteAllText($generatedPath, $yaml, [System.Text.UTF8Encoding]::new($false))

    Write-Host 'Deploying a private Cloud Run service...'
    & $gcloud.Source run services replace $generatedPath --project=$ProjectId --region=$Region
    if ($LASTEXITCODE -ne 0) { throw 'Cloud Run deployment failed. The built image remains available for review.' }

    $serviceUrl = & $gcloud.Source run services describe omniops --project=$ProjectId --region=$Region --format='value(status.url)'
    if ($LASTEXITCODE -ne 0) { throw 'Deployment command succeeded, but the service URL could not be read.' }
    Write-Host "Private Cloud Run service is ready: $serviceUrl"
    Write-Host 'The service remains private; grant Cloud Run Invoker only to intended testers.'
}
finally {
    if (Test-Path -LiteralPath $generatedPath) { Remove-Item -LiteralPath $generatedPath -Force }
    Pop-Location
}
