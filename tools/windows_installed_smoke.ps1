param(
    [Parameter(Mandatory=$true)][string]$Setup,
    [Parameter(Mandatory=$true)][string]$Manifest,
    [Parameter(Mandatory=$true)][string]$Evidence
)
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
    throw 'Hosted Windows runner only'
}
python -m tools.windows_installed_smoke --setup $Setup --manifest $Manifest --out $Evidence
if ($LASTEXITCODE -ne 0) { throw "Installed lifecycle failed: $LASTEXITCODE" }
