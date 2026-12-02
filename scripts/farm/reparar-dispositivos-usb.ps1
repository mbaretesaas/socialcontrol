# Script de diagnóstico y reparación de dispositivos USB / hub para la granja de socialcontrol
. "$PSScriptRoot\_comun.ps1"
$ProjectDir = $RepoRoot
$ADB = Resolve-FarmAdb

$ExpectedDevices = @(
    "0J52719I3510012B",
    "0J52719I35100309",
    "0J52719I3510037C",
    "0J52719I351003F1",
    "0J52719I35100405",
    "0J52719I3510062B",
    "0J52719I351008D5",
    "0J52719I35100CA0"
)

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   DIAGNOSTICO DE HUB USB Y RECONEXION ADB - SOCIALCONTROL" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan

Write-Host "`n[1/3] Reiniciando Servidor ADB y reconectando bus USB..." -ForegroundColor Yellow
& $ADB kill-server | Out-Null
Start-Sleep -Seconds 1
& $ADB start-server | Out-Null
Start-Sleep -Seconds 1
& $ADB reconnect | Out-Null
Start-Sleep -Seconds 2

Write-Host "`n[2/3] Obteniendo lista de dispositivos detectados por ADB:" -ForegroundColor Yellow
$AdbOutput = & $ADB devices -l
$AdbStr = $AdbOutput -join "`n"
Write-Host $AdbStr -ForegroundColor Gray

Write-Host "`n[3/3] Estado por dispositivo esperado (Total 8):" -ForegroundColor Yellow
$FoundCount = 0
foreach ($Serial in $ExpectedDevices) {
    if ($AdbStr -match "$Serial\s+device") {
        Write-Host "  [OK]         $Serial - Conectado y En Linea" -ForegroundColor Green
        $FoundCount++
    } elseif ($AdbStr -match "$Serial\s+offline") {
        Write-Host "  [OFFLINE]    $Serial - Detectado pero OFFLINE" -ForegroundColor Yellow
    } elseif ($AdbStr -match "$Serial\s+unauthorized") {
        Write-Host "  [ALERTA]     $Serial - No autorizado" -ForegroundColor Red
    } else {
        Write-Host "  [NO LISTADO] $Serial - Desconectado / Sin Energia / Error de Puerto USB" -ForegroundColor Red
    }
}

Write-Host "`nResumen: $FoundCount de $($ExpectedDevices.Count) dispositivos listos." -ForegroundColor Cyan

if ($FoundCount -lt $ExpectedDevices.Count) {
    Write-Host "`n----------------------------------------------------------" -ForegroundColor Magenta
    Write-Host " RECOMENDACIONES TECNICAS PARA SOLUCIONAR EL HUB USB:" -ForegroundColor Magenta
    Write-Host " 1. FUENTE DE ALIMENTACION: Verifica que el Hub USB este conectado a su transformador de pared." -ForegroundColor White
    Write-Host " 2. PUERTO DE LA PC: Conecta el Hub USB a un puerto USB 3.0 (azul) trasero de la placa madre." -ForegroundColor White
    Write-Host " 3. MODO DE CONEXION: Asegurate de que los celulares no cambien a 'Solo Carga'." -ForegroundColor White
    Write-Host "----------------------------------------------------------" -ForegroundColor Magenta
}
