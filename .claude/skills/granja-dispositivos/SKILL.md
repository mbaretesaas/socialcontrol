---
name: granja-dispositivos
description: Diagnosticar, levantar y operar la granja de teléfonos Android (USB a través del box GenFarmer) de socialcontrol y su agente remoto (farm-agent). Usar cuando se pida revisar dispositivos conectados, arrancar la consola o el agente remoto, o resolver problemas de ADB/Box COM.
---

# Granja de dispositivos — socialcontrol

La granja solo opera **cuentas oficiales de clientes**, de forma **asistida por un operador**
(el sistema prepara un borrador y una persona pulsa Publicar). Antes de automatizar nada, lee
`docs/COMPLIANCE.md`: están prohibidas la interacción falsa, la evasión de detección, la rotación
de IP/proxy, la ubicación simulada y el espejo de acciones entre teléfonos.

Rutas: raíz del repo `socialcontrol/`, ADB en `vendor/scrcpy/adb.exe` (instalar con
`scripts/farm/instalar-scrcpy.ps1`). Guías: `docs/CONTROL_REMOTO.md`, `docs/ESTADO_GRANJA.md`.

## Diagnóstico rápido (en este orden)
1. `vendor/scrcpy/adb.exe devices -l`: estados `device` / `unauthorized` (aceptar RSA o dejar la
   clave del proveedor en `keys/`) / `offline`.
2. Si no aparece nada por USB, revisar Windows:
   `Get-PnpDevice -PresentOnly | ? FriendlyName -match 'ADB|Android|Composite'`. Si no hay entradas,
   el box puede estar en **modo OTG**: pasarlo a modo USB desde el menú **📦 Box Controller**.
   `scripts/farm/reparar-dispositivos-usb.ps1` reinicia ADB.
3. Box por COM: buscar `USB-SERIAL CH340 (COMx)` en `Get-PnpDevice`.

## Operación
- Consola completa: `python -m socialcontrol desktop` (arranca también el agente en :8765).
- Solo agente: `python -m socialcontrol farm-agent`; ver la clave: `--show-key`; regenerarla: `--rotate-key`.
- Comprobación: `GET /health` → 200; `GET /api/devices` con cabecera `X-API-Key` → `total`/`online`.
- Acceso por internet: Tailscale + `scripts/farm/habilitar-acceso-remoto.ps1` (admin). Nunca port-forwarding.
- `/api/broadcast` solo admite mantenimiento (`wake`, `screen_off`, `reboot`, `key` home/back).

## Tests
`$env:QT_QPA_PLATFORM='offscreen'; python -m pytest tests -q -m "not farm and not live"`
Pruebas con teléfonos reales: `$env:SC_FARM_TESTS='1'; python -m pytest -m farm`.
