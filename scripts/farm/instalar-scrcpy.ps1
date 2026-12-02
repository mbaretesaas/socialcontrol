# Descarga scrcpy (incluye adb.exe) desde las releases oficiales de GitHub
# (Genymobile/scrcpy) y lo instala en vendor\scrcpy\ (carpeta ignorada por git).
#
# Uso:
#   powershell -ExecutionPolicy Bypass -File scripts\farm\instalar-scrcpy.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\farm\instalar-scrcpy.ps1 -Version 3.3.1
#   powershell -ExecutionPolicy Bypass -File scripts\farm\instalar-scrcpy.ps1 -Force
param(
    [string]$Version = "latest",   # "latest" o una versión concreta (p. ej. 3.3.1 o 4.0)
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$Destino = Join-Path $RepoRoot "vendor\scrcpy"

if ((Test-Path (Join-Path $Destino "adb.exe")) -and -not $Force) {
    Write-Host "scrcpy ya está instalado en $Destino (usa -Force para reinstalar)." -ForegroundColor Yellow
    exit 0
}

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$headers = @{ "User-Agent" = "socialcontrol-installer"; "Accept" = "application/vnd.github+json" }
if ($Version -eq "latest") {
    $api = "https://api.github.com/repos/Genymobile/scrcpy/releases/latest"
} else {
    $api = "https://api.github.com/repos/Genymobile/scrcpy/releases/tags/v$($Version.TrimStart('v'))"
}

Write-Host "Consultando $api ..." -ForegroundColor Cyan
$release = Invoke-RestMethod -Uri $api -Headers $headers
$asset = $release.assets | Where-Object { $_.name -match '^scrcpy-win64-v[\d\.]+\.zip$' } | Select-Object -First 1
if (-not $asset) { throw "No se encontró el zip scrcpy-win64 en la release $($release.tag_name)" }

$tmp = Join-Path ([IO.Path]::GetTempPath()) ("scrcpy-" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp | Out-Null
$zip = Join-Path $tmp $asset.name
Write-Host "Descargando $($asset.name) ($([math]::Round($asset.size / 1MB, 1)) MB) ..." -ForegroundColor Cyan
Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zip -Headers @{ "User-Agent" = "socialcontrol-installer" }

# Verificación de integridad: GitHub publica el digest SHA-256 de cada asset.
if ($asset.PSObject.Properties.Name -contains "digest" -and $asset.digest) {
    $esperado = ($asset.digest -replace '^sha256:', '').ToLower()
    $real = (Get-FileHash -Algorithm SHA256 $zip).Hash.ToLower()
    if ($esperado -ne $real) { throw "SHA-256 no coincide (esperado $esperado, obtenido $real)" }
    Write-Host "SHA-256 verificado." -ForegroundColor Green
} else {
    Write-Host "Aviso: la release no publica digest; no se pudo verificar el SHA-256." -ForegroundColor Yellow
}

$extraido = Join-Path $tmp "x"
Expand-Archive -Path $zip -DestinationPath $extraido
$carpeta = Get-ChildItem $extraido -Directory | Select-Object -First 1
$origen = if ($carpeta) { $carpeta.FullName } else { $extraido }

if (Test-Path $Destino) { Remove-Item -Recurse -Force $Destino }
New-Item -ItemType Directory -Path $Destino -Force | Out-Null
Copy-Item -Path (Join-Path $origen "*") -Destination $Destino -Recurse -Force
Remove-Item -Recurse -Force $tmp

Write-Host "scrcpy $($release.tag_name) instalado en $Destino" -ForegroundColor Green
& (Join-Path $Destino "adb.exe") version
