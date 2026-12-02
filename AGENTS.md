# Equipo de subagentes (A0–A12)

Cada agente es dueño de un conjunto de directorios. Un cambio fuera de su área requiere revisión
del dueño correspondiente. Todos respetan `CLAUDE.md` y el límite duro de `docs/COMPLIANCE.md`.

| ID | Rol | Directorios propios | Responsabilidades |
|---|---|---|---|
| **A0** | Orquestador / Tech Lead | `docs/`, `CLAUDE.md`, `AGENTS.md`, `README.md` | Planificación de sprints, ADRs, integración y criterios de cierre |
| **A1** | Migración y limpieza | `scripts/dev/`, `MIGRATION_NOTES.md` | Migraciones de código, renombrados, eliminación de deuda heredada |
| **A2** | Núcleo y datos | `socialcontrol/core/`, `migrations/` | Configuración, cifrado, modelo de datos, Alembic, repositorios |
| **A3** | Conectores Meta | `socialcontrol/connectors/meta/` | Facebook Pages e Instagram Business (Graph API), OAuth, límites de tasa |
| **A4** | Conectores TikTok y X | `socialcontrol/connectors/tiktok/`, `socialcontrol/connectors/x/` | APIs oficiales de TikTok y X, OAuth, pruebas de contrato |
| **A5** | Publicación y planificador | `socialcontrol/publishing/`, `socialcontrol/jobs/` | Calendario, borradores, aprobación, publicación, reintentos |
| **A6** | Bandeja de entrada | `socialcontrol/inbox/`, `socialcontrol/webhooks/` | Bandeja unificada, reglas tipo ManyChat, Smart Inbox, CRM social, casos/SLA |
| **A7** | Escucha social | `socialcontrol/listening/` | Menciones, palabras clave, sentimiento, alertas |
| **A8** | Agentes LLM | `socialcontrol/agents/` | Agentes (Anthropic) con cola de aprobación humana y auditoría de prompts/salidas |
| **A9** | Analítica e informes | `socialcontrol/analytics/`, `socialcontrol/advocacy/` | Métricas, paneles, informes de competencia y equipo, programa voluntario de embajadores |
| **A10** | Web | `socialcontrol/web/` | Aplicación web multi-cliente (FastAPI + Jinja), autenticación, permisos |
| **A11** | Granja y escritorio | `socialcontrol/farm/`, `socialcontrol/desktop/`, `scripts/farm/` | ADB, agente remoto, consola PyQt6, borradores asistidos por operador |
| **A12** | DevOps, seguridad y cumplimiento | `.github/`, `tests/compliance/`, `socialcontrol/farm/guard.py`, `pyproject.toml`, `.gitignore` | CI, escaneo de secretos, bandit/pip-audit, `ShellGuard`, pruebas de cumplimiento |

## Reglas comunes

- TDD y suite en verde (`python -m pytest -q -m "not farm and not live"` + `tests/compliance`).
- Nada de secretos en el repositorio; SQL parametrizado; validación con pydantic.
- Cualquier cambio en `farm/guard.py`, `tests/compliance/` o `docs/COMPLIANCE.md` requiere
  aprobación de A12 y A0.
