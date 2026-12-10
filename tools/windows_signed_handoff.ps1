param([Parameter(Mandatory=$true)][string]$Setup,[Parameter(Mandatory=$true)][string]$Manifest,[Parameter(Mandatory=$true)][string]$Evidence)
$ErrorActionPreference='Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') { throw 'Disposable hosted runner only' }
$original=(Resolve-Path -LiteralPath $Setup).Path
$manifestPath=(Resolve-Path -LiteralPath $Manifest).Path
$expected=(Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json).setup_sha256
if ((Get-FileHash -LiteralPath $original -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw 'Unsigned exact Setup hash mismatch' }
$dir=Join-Path $env:RUNNER_TEMP ('shiftme-signing-'+[Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $dir | Out-Null
$copy=Join-Path $dir 'ShiftMe-Setup.exe'
$cert=$null; $root=$null
try {
  Copy-Item -LiteralPath $original -Destination $copy
  $cert=New-SelfSignedCertificate -Type CodeSigningCert -Subject ('CN=ShiftMe disposable CI '+[Guid]::NewGuid().ToString('N')) -CertStoreLocation 'Cert:\CurrentUser\My' -KeyAlgorithm RSA -KeyLength 2048 -HashAlgorithm SHA256 -NotAfter (Get-Date).AddDays(1)
  $root=[System.Security.Cryptography.X509Certificates.X509Store]::new('Root','CurrentUser')
  $root.Open([System.Security.Cryptography.X509Certificates.OpenFlags]::ReadWrite)
  $root.Add($cert)
  $sig=Set-AuthenticodeSignature -LiteralPath $copy -Certificate $cert -HashAlgorithm SHA256
  if ($sig.Status -ne 'Valid') { throw ('Fixture signature not trusted: '+$sig.Status) }
  $h=[System.Security.Cryptography.SHA256]::Create()
  try { $pin=([BitConverter]::ToString($h.ComputeHash($cert.RawData))).Replace('-','').ToLowerInvariant() } finally { $h.Dispose() }
  python -m tools.windows_signed_handoff --setup $copy --unsigned $original --manifest $manifestPath --pin $pin --out $Evidence
  if ($LASTEXITCODE -ne 0) { throw 'Signed handoff gate failed' }
} finally {
  if ($null -ne $root) {
    try { if ($null -ne $cert) { $root.Remove($cert) } } finally { $root.Close() }
  }
  if ($null -ne $cert) { Remove-Item -LiteralPath ('Cert:\CurrentUser\My\'+$cert.Thumbprint) -Force }
  Remove-Item -LiteralPath $dir -Recurse -Force
  if ((Get-FileHash -LiteralPath $original -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) { throw 'Original unsigned Setup changed' }
}
