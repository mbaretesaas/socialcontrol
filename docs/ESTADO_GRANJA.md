# Estado de la granja y del control remoto

_Última verificación: 2026-12-01._

## Resumen

El box GenFarmer estaba en **modo OTG**; al pasarlo a **modo USB** (app GenFarmer Box
Controller → COM4 → Conectar → acción global USB) los teléfonos aparecen en ADB. Son
**Samsung Galaxy S10 (SM-G973U1)**, Android 12.

| Métrica | Valor |
|---|---|
| Teléfonos conectados por USB (Windows + ADB) | **19** |
| Autorizados (`device`, operativos) | **16** |
| Sin autorizar (`unauthorized`) | 3 |
| Esperados físicamente | 20 |

## Clave ADB del proveedor (resuelto e integrado)

Los 16 autorizados confían en la clave ADB del proveedor que vino en
`~/Downloads/adbkey` (entregada por el proveedor de la granja).

- La clave se copió a **`keys/adbkey`** en la raíz del repositorio (carpeta **ignorada por git**).
- `socialcontrol/farm/adb_client.py` la carga sola al arrancar vía `ADB_VENDOR_KEYS`
  (`_configure_vendor_keys()`) y reinicia el daemon ADB una vez por proceso
  (`_vendor_bounced`). **No** hace falta ninguna variable de entorno de Windows.
- Resultado: la granja queda autorizada automáticamente cada vez que se abre la app o el
  servidor remoto, y sobrevive a reinicios del PC/ADB.

## Verificado con dispositivos reales

- **Control local:** captura de pantalla (`screencap`) y toque (`input tap`) — se cerraron
  los diálogos "Allow USB debugging" / "Allow access to phone data" de un teléfono.
- **Agente remoto** (`python -m socialcontrol farm-agent`, puerto 8765):
  - `GET /health` → 200; sin clave → 401.
  - `GET /api/devices` → `total: 19, online: 16`.
  - `GET /api/devices/{serial}/screenshot` → JPEG; `/info` → modelo, Android, pantalla, batería.
  - `POST /api/broadcast {"action":"wake"}` → **ok=16, failed=0** (broadcast limitado a mantenimiento).
  - Responde también en la IP de **Tailscale** (`http://<IP-tailscale-del-PC>:8765`): health, panel web y API.
- **Tests:** `tests/unit/test_farm_manager.py` + `tests/unit/test_remote_api.py` → OK.

## Pendientes (requieren acción del operador — no son de software)

1. **Teléfono nº 20:** a nivel de USB de Windows hay exactamente 19. El 20 está apagado o
   no conectado. Revisar ese puesto en el box (encendido + modo USB).
2. **3 teléfonos sin autorizar** (`RF8MA03D4XE`, `RF8MB2RMR0R`, `RF8MB2RMRYP`): no confían
   en la clave de `Downloads`. Opciones:
   - **(recomendado)** Dejar la **otra** clave privada del proveedor en `keys/`
     con nombre `adbkey` o `*.adbkey` (p. ej. `lote2.adbkey`). La app carga **todas** las
     claves de esa carpeta al arrancar (`_configure_vendor_keys`), así que esos 3 pasan a
     `device` solos, sin tocar código. **o**
   - Aceptar "Always allow from this computer" en la pantalla de esos 3 (si tienen pantalla
     accesible) con la clave local ya presentada.
3. **Acceso desde otro equipo por internet:** ejecutar **una vez** como administrador
   `scripts/farm/habilitar-acceso-remoto.ps1` (abre el TCP 8765 solo para Tailscale
   `100.64.0.0/10` y la LAN). Sin esa regla, Tailscale solo funciona desde el propio PC.
   **Nunca** abrir el puerto en el router.

## Nota sobre el RJ45

Los Galaxy S10 solo tienen `lo` (loopback); no usan eth/wifi. El cable **RJ45 es el uplink
del box**, no de cada teléfono. Por eso el control va por **USB a través del box** y el
acceso remoto por **servidor del PC + Tailscale**; el paso "USB → LAN" por teléfono no
aplica a este hardware.

## Arranque rápido

```powershell
cd socialcontrol
python -m socialcontrol farm-agent              # agente remoto (ligero)
python -m socialcontrol farm-agent --show-key   # ver la API key
# o la consola completa:
python -m socialcontrol desktop                 # menú 🌐 Control Remoto
```
