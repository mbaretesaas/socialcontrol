# CLAUDE.md — socialcontrol

## Misión

socialcontrol es una plataforma para agencias y equipos de marketing que gestiona muchas marcas
cliente desde un solo lugar, al estilo de Metricool, Hootsuite y Sprout Social:

- **Publicar y medir** en Facebook, Instagram, TikTok y X mediante las **APIs oficiales**.
- **Bandeja de entrada con automatización** tipo ManyChat (comentarios y mensajes directos).
- **Escucha social** tipo Brand24 (menciones, sentimiento, alertas).
- **Agentes LLM** que proponen contenido y respuestas, siempre con **cola de aprobación humana**.
- **Paneles de métricas** e informes por cliente, competencia y equipo.

Además conserva la **granja de 20 teléfonos Android** (ADB a través de un box GenFarmer), que se usa
**solo** para operar cuentas oficiales de clientes de forma **asistida por un operador**: el sistema
prepara un borrador mediante un intent de compartir y **una persona pulsa Publicar**.

## Límite duro (obligatorio, aplicado en código y pruebas)

> no fake engagement, no automated likes/follows/comments, no multi-account evasion, no
> human-behaviour simulation to evade bot detection (typing/tap jitter), no android_id/fingerprint
> spoofing, no IP/proxy rotation, no airplane-mode IP tricks, no GPS mocking, no mirroring the same
> actions across devices, no credential DOM injection/bulk login automation.

En español: nada de interacción falsa; nada de likes, follows ni comentarios automatizados; nada de
evasión multi-cuenta; nada de simular comportamiento humano para evadir la detección de bots; nada de
suplantar `android_id` o la huella del dispositivo; nada de rotar IP o proxies; nada de trucos con el
modo avión; nada de GPS simulado; nada de replicar las mismas acciones en varios dispositivos; nada de
inyectar credenciales ni automatizar inicios de sesión masivos.

Detalle y controles técnicos: `docs/COMPLIANCE.md`. Guardia: `socialcontrol/farm/guard.py`.
Pruebas: `tests/compliance/`. **Ninguna tarea justifica saltarse este límite.**

## Arquitectura (paquetes objetivo)

```
socialcontrol/
  core/        configuración, rutas, entorno, cifrado, base de datos, OCR
  farm/        ADB, cola por dispositivo, FarmManager, ShellGuard
    agent_api/ agente remoto FastAPI de la granja
  connectors/  APIs oficiales (Meta Graph, TikTok, X)          [S2]
  publishing/  calendario, borradores, aprobación, publicación [S3]
  inbox/       bandeja unificada, reglas, Smart Inbox, CRM     [S4–S5]
  listening/   escucha social                                  [S6]
  agents/      agentes LLM + cola de aprobación                [S4]
  analytics/   métricas e informes                             [S3–S7]
  advocacy/    programa voluntario de empleados embajadores    [S7]
  jobs/        planificador (APScheduler 3.x)                  [S1]
  web/         aplicación web (FastAPI + Jinja)                [S1–S2]
  webhooks/    webhooks oficiales                              [S2]
  desktop/     consola de granja PyQt6
```

Más detalle en `docs/ARCHITECTURE.md`; plan por sprints en `docs/ROADMAP.md`; equipo en `AGENTS.md`.

## Stack

Python ≥ 3.11 · pydantic v2 / pydantic-settings · FastAPI + uvicorn + Jinja · PyQt6 + qasync ·
httpx + tenacity · structlog · cryptography + keyring · APScheduler 3.x · SQLite (Alembic en S1) ·
OpenCV/Pillow · Anthropic (extra `llm`) · pytest + respx · ruff · mypy · bandit · pip-audit.

## Reglas de trabajo

1. **TDD**: escribe o ajusta la prueba primero; ningún cambio sin pruebas.
2. **Pruebas en verde** antes de terminar cualquier tarea (suite completa + `tests/compliance`).
3. **Sin secretos en el repositorio**: claves en el llavero del sistema (`keyring`, servicio
   `socialcontrol`) o en `.env` local (ignorado). `keys/`, `vendor/`, `data/`, `config.json` y
   `*.db` nunca se suben.
4. **SQL siempre parametrizado** (`?`), nunca con f-strings ni concatenación.
5. **Validación con pydantic** en todas las fronteras (API, configuración, webhooks, JSON externos).
6. **APIs oficiales primero**; la granja es un complemento asistido por humanos.
7. Documentación y comentarios en **español** (con tildes); identificadores de código en inglés.
8. No lanzar la GUI completa en pruebas automáticas: usar `QT_QPA_PLATFORM=offscreen` y el
   fixture compartido `qapp` de `tests/conftest.py`.

## Comandos

```powershell
pip install -e ".[web,desktop,dev]"          # instalación de desarrollo
python -m socialcontrol desktop               # consola de granja (incluye el agente remoto)
python -m socialcontrol farm-agent            # agente remoto sin interfaz (:8765)
python -m socialcontrol farm-agent --show-key # ver la API key del agente

$env:QT_QPA_PLATFORM = "offscreen"
python -m ruff check socialcontrol tests
python -m pytest -q -m "not farm and not live"   # suite por defecto
python -m pytest tests/compliance -q             # límite duro
$env:SC_FARM_TESTS = "1"; python -m pytest -m farm   # con teléfonos reales
python -m bandit -r socialcontrol -lll -c pyproject.toml
```

Marcadores de pytest: `unit`, `contract`, `integration`, `compliance`, `farm`, `live`, `e2e`
(`farm` y `live` se omiten salvo `SC_FARM_TESTS=1` / `SC_LIVE_TESTS=1`).
