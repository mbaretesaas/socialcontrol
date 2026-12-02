# Funciones comunes para los scripts de la granja de socialcontrol.
# Uso:  . "$PSScriptRoot\_comun.ps1"

$RepoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)

function Resolve-FarmTool([string]$Nombre) {
    # Orden: vendor\scrcpy (instalar-scrcpy.ps1) -> carpeta antigua empaquetada -> PATH
    $candidatos = @(
        (Join-Path $RepoRoot "vendor\scrcpy\$Nombre.exe"),
        (Join-Path $RepoRoot "scrcpy-win64-v4.0\$Nombre.exe")
    )
    foreach ($c in $candidatos) { if (Test-Path $c) { return $c } }
    $cmd = Get-Command $Nombre -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    throw "No se encontró $Nombre. Ejecuta scripts\farm\instalar-scrcpy.ps1"
}

function Resolve-FarmAdb { return Resolve-FarmTool "adb" }
function Resolve-FarmScrcpy { return Resolve-FarmTool "scrcpy" }

# Política de cumplimiento (docs/COMPLIANCE.md): los comandos masivos solo pueden
# ser de mantenimiento. Se bloquean interacciones replicadas y evasión de red/identidad.
$PatronesProhibidos = @(
    '\binput\s+\w+',
    'http_proxy', 'global_http_proxy',
    'android_id',
    'mock_location',
    '(^|\s)setprop\b',
    'svc\s+(data|wifi)\s+(enable|disable)',
    'airplane',
    'iptables'
)

function Assert-ComandoPermitido([string]$Comando) {
    foreach ($p in $PatronesProhibidos) {
        if ($Comando -match $p) {
            throw "Comando prohibido por la política de cumplimiento: '$Comando' (patrón: $p)"
        }
    }
}
