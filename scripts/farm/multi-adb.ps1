param(
    [Parameter(Mandatory=$true, Position=0)]
    [string]$Comando,
    [Parameter(Mandatory=$false, Position=1)]
    [string]$Argumentos = "",
    [switch]$Quiet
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

Assert-ComandoPermitido "$Comando $Argumentos"

$Jobs = @()

foreach ($Serial in $Dispositivos) {
    $Cmd = "$Comando $Argumentos"
    if (-not $Quiet) { Write-Host "[$Serial] -> $Cmd" }
    $Jobs += Start-Job -ScriptBlock {
        param($s, $c, $a)
        $r = & $a -s $s $c 2>&1
        return @{ Serial = $s; Resultado = $r }
    } -ArgumentList $Serial, $Cmd, $ADB
}

if (-not $Quiet) { Write-Host "`nEjecutando en $($Dispositivos.Count) dispositivos en paralelo..." -ForegroundColor Cyan }

$Resultados = $Jobs | Wait-Job | Receive-Job

$Exitosos = 0
$Fallidos = 0
foreach ($R in $Resultados) {
    $output = "$($R.Resultado)"
    if ($output -match "error|Failure|unauthorized|offline") {
        Write-Host "  [$($R.Serial)] FALLO: $output" -ForegroundColor Red
        $Fallidos++
    } else {
        if (-not $Quiet) { Write-Host "  [$($R.Serial)] OK" -ForegroundColor Green }
        $Exitosos++
    }
}

if (-not $Quiet) {
    Write-Host "`nResumen: $Exitosos exitosos, $Fallidos fallidos" -ForegroundColor Cyan
}

if ($Fallidos -gt 0) { exit 1 } else { exit 0 }
