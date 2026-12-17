param([Parameter(Mandatory=$true)][string]$Setup,[Parameter(Mandatory=$true)][string]$Manifest,[Parameter(Mandatory=$true)][string]$Evidence)
$ErrorActionPreference='Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw 'Disposable hosted runner only' }
$original=(Resolve-Path -LiteralPath $Setup).Path
$manifestPath=(Resolve-Path -LiteralPath $Manifest).Path
$build=Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
$expected=$build.setup_sha256
if ($build.official_asset_name -cnotmatch '^ShiftMe-Setup-v(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.exe$') { throw 'Invalid official Setup filename' }
if ((Get-FileHash -LiteralPath $original -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw 'Unsigned exact Setup hash mismatch' }
$dir=Join-Path $env:RUNNER_TEMP ('shiftme-signing-'+[Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dir | Out-Null
$copy=Join-Path $dir $build.official_asset_name
$cert=$null; $trusted=$false
$cer=Join-Path $dir 'fixture-public.cer'
try {
  Copy-Item -LiteralPath $original -Destination $copy
  Write-Host 'FIXTURE_CERT_CREATE'
  $cert=New-SelfSignedCertificate -Type CodeSigningCert -Subject ('CN=ShiftMe disposable CI '+[Guid]::NewGuid().ToString('N')) -CertStoreLocation 'Cert:\CurrentUser\My' -KeyAlgorithm RSA -KeyLength 2048 -HashAlgorithm SHA256 -NotAfter (Get-Date).AddDays(1)
  Export-Certificate -Cert $cert -FilePath $cer | Out-Null
  Write-Host 'FIXTURE_TRUST_INSTALL'
  $trusted=$true
  & certutil.exe -f -addstore Root $cer
  if ($LASTEXITCODE -ne 0) { throw 'Disposable root trust installation failed' }
  Write-Host 'FIXTURE_SIGN_COPY'
  $sig=Set-AuthenticodeSignature -LiteralPath $copy -Certificate $cert -HashAlgorithm SHA256
  if ($sig.Status -ne 'Valid') { throw ('Fixture signature not trusted: '+$sig.Status) }
  $h=[System.Security.Cryptography.SHA256]::Create()
  try { $pin=([BitConverter]::ToString($h.ComputeHash($cert.RawData))).Replace('-','').ToLowerInvariant() } finally { $h.Dispose() }
  Write-Host 'FIXTURE_SIGNED_HANDOFF_START'
  python -m tools.windows_signed_handoff --setup $copy --unsigned $original --manifest $manifestPath --pin $pin --out $Evidence
  if ($LASTEXITCODE -ne 0) { throw 'Signed handoff gate failed' }
} finally {
  if ($trusted -and $null -ne $cert) {
    & certutil.exe -f -delstore Root $cert.Thumbprint
    if ($LASTEXITCODE -ne 0) { Write-Error 'Disposable fixture root removal failed' -ErrorAction Continue }
  }
  if ($null -ne $cert) { Remove-Item -LiteralPath ('Cert:\CurrentUser\My\'+$cert.Thumbprint) -DeleteKey -Force }
  Write-Host 'FIXTURE_CERT_REMOVED'
  Remove-Item -LiteralPath $dir -Recurse -Force
  if ((Get-FileHash -LiteralPath $original -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw 'Original unsigned Setup changed' }
}
