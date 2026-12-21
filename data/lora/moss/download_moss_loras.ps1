param(
  [string]$Proxy = "http://127.0.0.1:7897",
  [string]$Token = $env:CIVITAI_API_KEY
)

$ErrorActionPreference = "Stop"
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$manifest = Get-Content (Join-Path $dir "moss_loras_manifest.json") -Raw -Encoding UTF8 | ConvertFrom-Json

if (-not $Token) {
  $sec = Read-Host "Enter your Civitai API Key (from https://civitai.com/user/account -> API Keys)" -AsSecureString
  $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)
  try { $Token = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}
if (-not $Token) { throw "CIVITAI_API_KEY is required by Civitai for model downloads." }

foreach ($item in $manifest.loras) {
  $out = Join-Path $dir $item.file
  if ((Test-Path $out) -and ((Get-Item $out).Length -gt 1000000)) {
    Write-Host "SKIP (already downloaded): $($item.file)" -ForegroundColor DarkGray
    continue
  }
  Write-Host "Downloading $($item.file) [strength $($item.recommended_strength)] ..." -ForegroundColor Cyan
  $url = "$($item.download_url)?token=$Token"
  & curl.exe -fSL -x $Proxy --retry 3 --connect-timeout 25 -A "Mozilla/5.0" -o $out $url
  if ($LASTEXITCODE -ne 0) {
    Write-Warning "Failed: $($item.file) (curl exit $LASTEXITCODE)"
    if (Test-Path $out) { Remove-Item $out -Force }
    continue
  }
  # Verify binary safetensors header (reject HTML login pages)
  $fs = [IO.File]::OpenRead($out)
  try {
    $buf = New-Object byte[] 8
    $null = $fs.Read($buf, 0, 8)
    $hdrLen = [BitConverter]::ToUInt64($buf, 0)
    if ($hdrLen -gt 50000000 -or $hdrLen -lt 2) {
      throw "Not a valid .safetensors file (likely login/error HTML, hdrLen=$hdrLen)"
    }
    Write-Host ("  OK: {0} ({1:N1} MB, header {2} B)" -f $item.file, ((Get-Item $out).Length / 1MB), $hdrLen) -ForegroundColor Green
  } finally {
    $fs.Close()
  }
}
Write-Host "Done. All files stored in $dir" -ForegroundColor Green
