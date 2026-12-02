param(
    [Parameter(Mandatory=$true, Position=0)]
    [string]$RutaAPK,
    [switch]$Forzar = $false
)

. "$PSScriptRoot\_comun.ps1"
$ProjectDir = $RepoRoot
$ADB = Resolve-FarmAdb
$Dispositivos = @(
    "0J52719I3510012B",
    "0J52719I35100309",
    "0J52719I3510037C",
    "0J52719I351003F1",
    "0J52719I35100405",
    "0J52719I3510062B",
    "0J52719I351008D5",
    "0J52719I35100CA0"
)


if (-not (Test-Path $RutaAPK)) {
    Write-Host "ERROR: No se encuentra el APK en: $RutaAPK" -ForegroundColor Red
    exit 1
}

$NombreAPK = Split-Path $RutaAPK -Leaf
$Tamano = "{0:N2} MB" -f ((Get-Item $RutaAPK).Length / 1MB)
Write-Host "Instalando $NombreAPK ($Tamano) en $($Dispositivos.Count) dispositivos..." -ForegroundColor Cyan

$Jobs = @()
foreach ($Serial in $Dispositivos) {
    $ArgsInstalacion = "install"
    if ($Forzar) { $ArgsInstalacion = "install -r -d" }
    else { $ArgsInstalacion = "install -r" }

    $Jobs += Start-Job -ScriptBlock {
        param($s, $a, $apk)
        $r = & $a -s $s $apk 2>&1
        return @{ Serial = $s; Resultado = "$r" }
    } -ArgumentList $Serial, $ADB, $ArgsInstalacion, $RutaAPK
}

$Resultados = $Jobs | Wait-Job | Receive-Job

$Exitosos = 0
$Fallidos = 0
foreach ($R in $Resultados) {
    $output = $R.Resultado
    if ($output -match "Success") {
        Write-Host "  [$($R.Serial)] INSTALADO OK" -ForegroundColor Green
        $Exitosos++
    } elseif ($output -match "Failure.*INSTALL_FAILED_ALREADY_EXISTS") {
        Write-Host "  [$($R.Serial)] YA INSTALADO" -ForegroundColor Yellow
        $Exitosos++
    } else {
        Write-Host "  [$($R.Serial)] FALLO: $output" -ForegroundColor Red
        $Fallidos++
    }
}

Write-Host "`nResumen: $Exitosos exitosos, $Fallidos fallidos" -ForegroundColor Cyan
if ($Fallidos -gt 0) { exit 1 } else { exit 0 }
