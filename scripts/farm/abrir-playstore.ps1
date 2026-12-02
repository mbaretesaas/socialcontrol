param(
    [Parameter(Mandatory=$true, Position=0)]
    [string]$PackageName
)

. "$PSScriptRoot\_comun.ps1"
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

Write-Host "Abriendo Google Play para instalar: $PackageName" -ForegroundColor Cyan
Write-Host "NOTA: Deberas tocar 'Instalar' manualmente en cada dispositivo" -ForegroundColor Yellow

$Jobs = @()
foreach ($Serial in $Dispositivos) {
    $Cmd = "shell am start -a android.intent.action.VIEW -d `"market://details?id=$PackageName`""
    $Jobs += Start-Job -ScriptBlock {
        param($s, $a, $c)
        $r = & $a -s $s $c 2>&1
        return @{ Serial = $s; Resultado = "$r" }
    } -ArgumentList $Serial, $ADB, $Cmd
}

$Resultados = $Jobs | Wait-Job | Receive-Job

$Exitosos = 0
$Fallidos = 0
foreach ($R in $Resultados) {
    if ($R.Resultado -match "Error|error") {
        Write-Host "  [$($R.Serial)] FALLO: $($R.Resultado)" -ForegroundColor Red
        $Fallidos++
    } else {
        Write-Host "  [$($R.Serial)] PLAY STORE ABIERTO" -ForegroundColor Green
        $Exitosos++
    }
}

Write-Host "`nResumen: $Exitosos exitosos, $Fallidos fallidos" -ForegroundColor Cyan
if ($Fallidos -gt 0) { exit 1 } else { exit 0 }
