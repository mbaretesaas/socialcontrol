# Control local y remoto de la granja (USB + RJ45)

## Arranque

| Modo | Comando |
|---|---|
| Consola de escritorio (incluye el agente remoto) | `python -m socialcontrol desktop` → menú **🌐 Control Remoto** |
| Solo agente remoto (sin interfaz Qt) | `python -m socialcontrol farm-agent` |
| Ver la API key | `python -m socialcontrol farm-agent --show-key` |
| Regenerar la API key | `python -m socialcontrol farm-agent --rotate-key` |

Variables opcionales: `SC_FARM_REMOTE_API=0` (no iniciar el agente con la consola), `SC_FARM_API_PORT=8765`,
`SC_FARM_ALLOW_SHELL=1` (habilita `/api/devices/{serial}/shell`, siempre filtrado por `ShellGuard`),
`SC_FARM_ALLOW_ANY=1` (acepta IPs públicas; **no recomendado**). Los nombres antiguos se aceptan
temporalmente con aviso de obsolescencia (ver `MIGRATION_NOTES.md`).

## Conexión de los 20 dispositivos

1. **USB**: activar *Depuración USB* en cada teléfono y aceptar la huella RSA del PC. Los equipos en estado
   `unauthorized` del panel están esperando esa confirmación en pantalla.
2. **RJ45**: la red del box necesita **DHCP**. Conecta el uplink del box al router (misma red que el PC) o activa un
   servidor DHCP en esa red. Si la interfaz *Ethernet* del PC muestra `169.254.x.x`, no hay DHCP.
3. Con los equipos visibles por USB, pulsa **USB → LAN**: obtiene la IP de `eth0` de cada teléfono, ejecuta
   `adb tcpip 5555` y `adb connect IP:5555`. Las IPs quedan en `farm_devices.json`.
4. Después **Reconectar guardados** (o al reiniciar el PC) vuelve a conectar por red sin necesidad de USB.
5. **Escanear LAN** busca el puerto 5555 en las redes privadas del PC (o en un CIDR indicado, máx. /22).

## Acceso por internet (Tailscale)

1. Ejecuta una vez `scriptsarm\habilitar-acceso-remoto.ps1` (como administrador): abre el puerto 8765 solo para Tailscale y la LAN.
2. En el equipo remoto instala Tailscale con la misma cuenta y abre `http://<IP-tailscale-del-PC>:8765/`.
3. Introduce la API key. **No** hagas port-forwarding en el router.

Seguridad: API key de 256 bits (llavero de Windows, servicio `socialcontrol`), solo se aceptan IPs de localhost, LAN privada y Tailscale,
bloqueo de 10 min tras 10 intentos fallidos, validación de entradas y escape de argumentos para `adb shell`.

## API (cabecera `X-API-Key`)

| Método | Ruta | Uso |
|---|---|---|
| GET | `/api/devices?enrich=true` | Inventario (estado, USB/LAN, modelo, batería, IP, alias) |
| POST | `/api/devices/bringup` | USB → LAN |
| POST | `/api/devices/reconnect` | Reconectar IPs guardadas |
| POST | `/api/devices/scan` | `{"networks": ["192.168.10.0/24"]}` |
| POST | `/api/devices/connect` | `{"ip": "192.168.10.21"}` |
| GET | `/api/devices/{serial}/screenshot?width=360` | JPEG reducido (`width=0` = PNG original) |
| GET | `/api/devices/{serial}/info` | Modelo, Android, pantalla, batería, IP |
| POST | `/api/devices/{serial}/tap` | `{"x":0.5,"y":0.5,"normalized":true}` |
| POST | `/api/devices/{serial}/swipe`, `/key`, `/text`, `/open-url`, `/start-app`, `/stop-app`, `/reboot` | Control individual |
| POST | `/api/broadcast` | **Solo mantenimiento**: `wake`, `screen_off`, `reboot` y `key` con `home`/`back`. Ejemplo: `{"action":"key","params":{"key":"home"},"serials":null,"stagger_ms":0}`. Toques, gestos, texto, URLs o apps → **400** (ver `docs/COMPLIANCE.md`) |
| POST | `/api/adb/restart` | Reinicia el servidor ADB y reconecta |

## Box Controller (COM)

El menú **📦 Box Controller** abre ahora el puerto serie real (pyserial) y muestra las respuestas del box.
El protocolo depende del fabricante: los botones envían plantillas `AT+…`; confirma los comandos reales con el
proveedor y pruébalos desde la **Consola Serie**. En este PC el adaptador aparece como `USB-SERIAL CH340 (COM4)`.
