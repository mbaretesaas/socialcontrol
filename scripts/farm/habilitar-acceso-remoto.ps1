# Abre el puerto del agente remoto de la granja (8765) SOLO para Tailscale y la red local.
# Ejecutar una vez como Administrador:  clic derecho > "Ejecutar con PowerShell" (como admin)
param([int]$Port = 8765)

$principal = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Port $Port"
    exit
}

$name = "socialcontrol Farm Agent ($Port)"
Get-NetFirewallRule -DisplayName $name -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule -DisplayName $name -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port `
    -Profile Any -RemoteAddress @("100.64.0.0/10", "LocalSubnet") | Out-Null

Write-Host "Regla creada: $name (TCP $Port, solo Tailscale 100.64.0.0/10 y subred local)" -ForegroundColor Green
Write-Host "No abras este puerto en el router: usa Tailscale para el acceso por internet." -ForegroundColor Yellow
Read-Host "Enter para cerrar"
