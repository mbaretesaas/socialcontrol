# Cumplimiento — límite duro del producto

socialcontrol publica y mide contenido de **cuentas oficiales de clientes** mediante las **APIs
oficiales** de cada plataforma (Meta Graph API para Facebook/Instagram, TikTok, X). La granja de
teléfonos Android existe **solo** para operar esas cuentas oficiales cuando una función no está
disponible por API, y siempre **asistida por un operador**: el sistema prepara un borrador
(intent de compartir con el texto y el archivo) y **una persona pulsa Publicar**.

## Límite duro (texto literal)

> no fake engagement, no automated likes/follows/comments, no multi-account evasion, no
> human-behaviour simulation to evade bot detection (typing/tap jitter), no android_id/fingerprint
> spoofing, no IP/proxy rotation, no airplane-mode IP tricks, no GPS mocking, no mirroring the same
> actions across devices, no credential DOM injection/bulk login automation.

## Traducción operativa

| Prohibido | Cómo se aplica en el código |
|---|---|
| Interacción falsa (likes, follows, comentarios o vistas automatizados) | No existe ningún conector ni flujo que lo haga. Las respuestas de la bandeja de entrada pasan por la cola de aprobación humana. |
| Evasión multi-cuenta | Cada dispositivo/cuenta pertenece a un cliente; no hay perfiles "desechables" ni rotación de identidades. |
| Simulación de comportamiento humano para evadir detección (jitter de tecleo/toques) | Eliminado `type_text_*` con retardos aleatorios. Prueba: `tests/compliance`. |
| Suplantación de `android_id` / huella del dispositivo | `ShellGuard` bloquea `settings put secure android_id` y `setprop`. |
| Rotación de IP o proxies | Eliminados `set_proxy`/`clear_proxy`/`get_proxy` e `IPRotator`. `ShellGuard` bloquea `http_proxy`, `svc data/wifi`, `iptables`. |
| Trucos de IP con modo avión | `ShellGuard` bloquea `airplane_mode_on`, `cmd connectivity airplane-mode` y el broadcast `AIRPLANE_MODE`. |
| Ubicación GPS simulada | Eliminados `set_mock_location`/`clear_mock_location`. `ShellGuard` bloquea `mock_location`. |
| Espejo de acciones entre dispositivos | Eliminado el motor de espejo. `/api/broadcast` solo acepta mantenimiento (`wake`, `screen_off`, `reboot`, `key` home/back): toques, gestos, texto, URLs y apps devuelven **400**. El panel web ya no tiene "replicar clics". |
| Inyección de credenciales / inicio de sesión masivo | Eliminados los flujos de login y el cliente CDP. El motor de automatizaciones rechaza `TYPE_TEXT` con variables de credenciales (`{password}`, `{pin}`, `{otp}`…). |

## Controles técnicos

- **`socialcontrol/farm/guard.py` — `ShellGuard.check(cmd, operator=False)`**: lanza
  `ForbiddenCommandError` ante cualquier comando prohibido. Está integrado en
  `AsyncDeviceController.shell()` / `shell_raw()`, en la API síncrona usada por las
  automatizaciones y en la ruta `/api/devices/{serial}/shell` (deshabilitada por defecto;
  `SC_FARM_ALLOW_SHELL=1` para habilitarla, y aun así filtrada). Los comandos `input`
  solo se admiten con `operator=True` (acción de una persona desde la consola).
- **`tests/compliance/test_forbidden_capabilities.py`**: falla si reaparecen métodos o
  patrones prohibidos en `socialcontrol/`, si el broadcast acepta interacciones o si la
  guardia deja pasar un comando prohibido. Se ejecuta en CI en cada push.
- **`scripts/farm/_comun.ps1` — `Assert-ComandoPermitido`**: misma política para los
  comandos masivos lanzados con `multi-adb.ps1`.

## Reglas para nuevas funcionalidades

1. Primero la API oficial. La granja es el último recurso y siempre con un humano final.
2. Una acción visible para terceros (publicar, responder, enviar DM) requiere aprobación
   humana registrada (quién, cuándo, qué versión del borrador).
3. Prohibido añadir aleatorización de tiempos, coordenadas o tecleo con el fin de parecer humano.
4. Prohibido tocar la identidad de red o del dispositivo (IP, proxy, DNS, android_id, propiedades del sistema, GPS).
5. Cualquier excepción requiere una ADR aprobada y nuevas pruebas en `tests/compliance`.
