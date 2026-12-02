# Notas de migración — RealbetApp → socialcontrol (Sprint 0)

Origen (solo lectura): `ProyectoAppBest/RealbetApp` (paquete `realbet`).
Destino: este repositorio (paquete `socialcontrol`). Es el **único** archivo del repositorio
donde se permite mencionar el nombre anterior.

## 1. Qué se copió (lista positiva)

`realbet/` y `tests/` (sin cachés), `migrations/env.py` y `migrations/script.py.mako`,
`alembic.ini`, `pyproject.toml` (reescrito), `docs/CONTROL_REMOTO.md`, `docs/ESTADO_GRANJA.md`,
`docs/skillsUX.md`, scripts de la granja en `scripts/farm/`, y `workflows/flujo01.json` como
`workflows/examples/maintenance_sample.json` (campo `bookmaker` → `target_app`).
Localmente (ignorado por git): `keys/adbkey*` del proveedor y `vendor/scrcpy/` (copia de
`scrcpy-win64-v4.0/`).

No se copiaron: base de datos, copias de seguridad, `config.json`, `.env`, hojas de cálculo,
PDFs, `resources/`, `downloads/`, capturas, `scratch/`, `CLAUDE.md`/`context.md`/`AGENTS.md`
antiguos, `setup-completo.ps1`, flujos y migraciones del dominio anterior.

## 2. Qué se eliminó (dominio de apuestas)

- **UI**: account_import, login_status, limits_panel, operation_panel, operation_summary,
  ticket_history, odds_dashboard, consensus_analytics, whatsapp_monitor, help_ai,
  device_manager (DeviceSecurityWidget), sync_history; diálogos invoice_summary, legal_notice,
  resolve_ticket.
- **Orquestador**: bet_code, bet_flow, bet_sync, confirmer, login, popup_handler.
- **Core**: operations/*, accounts/*, portfolio/*, analytics/monte_carlo, analytics/schemas,
  analytics/llm_gateway, whatsapp_listener.
- **Capacidades prohibidas**: adb/cdp_client (inyección de credenciales), adb/mirror_sync
  (espejo de acciones), core/security/ip_rotator, core/security/profile_manager (huella/proxy).
- **ADBClient**: set_proxy, clear_proxy, get_proxy, get_airplane_mode, set_mock_location,
  clear_mock_location, provision_security_recommendations, type_text_human_like;
  `provision_farm_mode` ya no fuerza `wm size`/`wm density` ni flags de Chrome.
- **API**: `/broadcast` solo admite mantenimiento (`wake`, `screen_off`, `reboot`, `key`
  home/back); el panel web perdió "Replicar clics" y los botones masivos de texto/URL/app.
- **Base de datos**: todas las tablas y métodos de cuentas, límites, sesiones, apuestas,
  tickets, estadísticas, portafolio, sincronización espejo, cuentas guardadas en navegador y
  seguridad de dispositivo; `devices` sin `balance`/`stop_loss_limit`. Sin Alembic hasta S1.
- **Config**: bookmakers, custom_teams, odds_*, kelly_*, simulation_enabled, ip_rotation_*,
  jitter_base, legal_accepted_at. Un `config.json` antiguo se carga ignorando esos campos.
- **Pruebas** del dominio anterior (25 unitarias + 3 de integración) y migraciones v1–v4.
- **Flujos**: acciones `ROTATE_IP` y `CHECK_POPUP`; `TYPE_TEXT` con `{password}`/`{pin}`/`{otp}` se bloquea.

## 3. Renombrados

| Antes | Ahora |
|---|---|
| `realbet/core/` | `socialcontrol/core/` |
| `realbet/adb/` | `socialcontrol/farm/` |
| `realbet/api/` | `socialcontrol/farm/agent_api/` |
| `realbet/ui/` | `socialcontrol/desktop/` |
| `realbet/main.py` | `socialcontrol/desktop/app.py` |
| `python -m realbet.main` | `python -m socialcontrol desktop` |
| `python -m realbet.api.server` | `python -m socialcontrol farm-agent` (sigue funcionando `python -m socialcontrol.farm.agent_api.server`) |
| `FlowDefinition.bookmaker` | `FlowDefinition.target_app` |
| Inspector "Casa de Apuestas" | "App objetivo" |
| Box Controller "RealBet Box 01" | "Box 01" |
| Título de ventana | "socialcontrol — Consola de Granja" |
| Título FastAPI | "socialcontrol — Farm Agent" |
| `realbet.db` (cwd) | `data/socialcontrol.db` (`SC_DB_PATH` / `SC_DATA_DIR`) |
| Copias `realbet_backup_*.db` | `socialcontrol_backup_*.db` |
| `~/.realbet/keys` | `~/.socialcontrol/keys` (la carpeta `keys/` del proyecto sigue teniendo prioridad) |
| `~/.realbet_remote_api_key` | `~/.socialcontrol/farm_api_key` |
| ADB en `scrcpy-win64-v4.0/adb.exe` | `vendor/scrcpy/adb.exe` → carpeta antigua → `adb` del PATH (`SC_ADB_PATH` para forzar) |
| Flujos en `./workflows` (cwd) | `data/workflows/` (ejemplos versionados en `workflows/examples/`) |

Script reproducible: `python scripts/dev/rename_package.py` (idempotente).

## 4. Variables de entorno

| Antigua (aceptada con `DeprecationWarning`) | Nueva |
|---|---|
| `REALBET_API_KEY` | `SC_FARM_API_KEY` |
| `REALBET_API_PORT` | `SC_FARM_API_PORT` |
| `REALBET_API_ALLOW_ANY` | `SC_FARM_ALLOW_ANY` |
| `REALBET_API_ALLOW_SHELL` | `SC_FARM_ALLOW_SHELL` |
| `REALBET_REMOTE_API` | `SC_FARM_REMOTE_API` |
| `DATABASE_PATH` | `SC_DB_PATH` (sin compatibilidad) |
| `MASTER_PASSWORD` / `CRYPTO_SALT` | `SC_MASTER_PASSWORD` (solo sin llavero); la sal ya no es configurable |

Nuevas: `SC_HOME`, `SC_DATA_DIR`, `SC_CONFIG_PATH`, `SC_DEVICE_NAMES_PATH`, `SC_ADB_PATH`,
`SC_MODEL_REGISTRY_URL`, `SC_MODEL_REGISTRY_CDN_URL`, `SC_FARM_TESTS`, `SC_LIVE_TESTS`.

## 5. Llavero, API key y cifrado — acción requerida

- Servicio del llavero: `RealBet` / `realbet` → **`socialcontrol`**.
- **API key del agente remoto regenerada**: se creó una nueva en el llavero
  (`socialcontrol` / `farm_api_key`). Los paneles web y clientes que usaban la clave antigua
  deben actualizarse con `python -m socialcontrol farm-agent --show-key`.
- **Cifrado**: se eliminaron la contraseña maestra por defecto y la sal estática del código.
  Ahora la contraseña maestra es aleatoria (llavero, o `~/.socialcontrol/master.key` si no hay
  llavero) y la sal es aleatoria por instalación (llavero, respaldo `~/.socialcontrol/salt`).
  Las claves de API cifradas en un `config.json` antiguo **no se pueden descifrar**: hay que
  volver a introducirlas en la consola.
- **Respaldos de configuración** (`ConfigExporter`): ahora incluyen su propia sal aleatoria
  (`salt.bin`); los ZIP generados con la versión anterior no son compatibles.

## 6. Estado de las pruebas

| Momento | Resultado |
|---|---|
| Línea base (código copiado sin cambios) | **254 passed, 3 failed** |
| Tras la poda + renombrado + cumplimiento | **163 passed, 0 failed** (113 unitarias + 50 de cumplimiento) |

Fallos preexistentes en la línea base (ambos en código eliminado o reescrito):

1. `tests/unit/test_backup.py::TestDatabaseBackup::test_database_indexes_and_triggers_created`
   — esperaba índices/triggers de tablas del dominio anterior que la base copiada no creaba.
   Sustituida por `test_devices_updated_at_trigger` (el trigger de `devices` ahora existe).
2. `tests/unit/test_optimizer.py::TestPortfolioOptimizer::test_get_historical_returns_valid_data`
3. `tests/unit/test_optimizer.py::TestPortfolioOptimizer::test_ledoit_wolf_triggered`
   — `ValueError` de scikit-learn (LedoitWolf con 0 muestras). Módulo eliminado.

## 7. Pendientes conocidos

- `FlowEngine` es síncrono y usa una API síncrona mínima de `ADBClient`
  (`click`/`send_keyevent`/`type_text`); unificar con la API asíncrona en S1.
- `device_grid.py` (~1 900 líneas) e `inspector_widget.py` necesitan refactor y más pruebas.
- `core/vision/ocr_pipeline.py` usa `google.generativeai` (obsoleto) y `easyocr` opcionales.
- Nueva línea base de Alembic y modelo de datos multi-cliente en S1.
