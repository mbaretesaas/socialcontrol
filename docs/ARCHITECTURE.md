# Arquitectura

## Visión general

```
                 ┌──────────────────────── socialcontrol (Python) ────────────────────────┐
  Clientes ───►  │ web (FastAPI + Jinja)   webhooks (Meta/TikTok/X)   jobs (APScheduler)  │
  Operadores     │        │                       │                         │             │
                 │  publishing · inbox · listening · agents (LLM + aprobación) · analytics │
                 │        │                       │                         │             │
                 │  connectors (APIs oficiales)              core (config, cifrado, BD)    │
                 │                                                                         │
                 │  farm (ADB, ShellGuard, farm-agent API)  ◄──  desktop (PyQt6, consola) │
                 └─────────────────────────────────────────────────────────────────────────┘
                                         │ USB (box GenFarmer)
                                   20 teléfonos Android (cuentas oficiales, uso asistido)
```

## Paquetes (objetivo)

| Paquete | Responsabilidad | Estado S0 |
|---|---|---|
| `socialcontrol/core` | Configuración (pydantic), rutas, entorno, cifrado (Fernet + llavero), base de datos, OCR, registro de modelos LLM | ✅ |
| `socialcontrol/farm` | Cliente ADB, cola por dispositivo, `FarmManager`, `ShellGuard`, plantillas de visión, jerarquía de UI | ✅ |
| `socialcontrol/farm/agent_api` | Agente remoto FastAPI (inventario, capturas, control individual, broadcast de mantenimiento) | ✅ |
| `socialcontrol/desktop` | Consola PyQt6: Dispositivos, Inspector, Automatizaciones, Box Controller, Control Remoto | ✅ |
| `socialcontrol/connectors` | Clientes de APIs oficiales (Meta Graph, TikTok, X) con OAuth, reintentos (tenacity) y límites de tasa | S2 |
| `socialcontrol/publishing` | Calendario, borradores, aprobación, publicación por API y borradores asistidos en la granja | S3 |
| `socialcontrol/inbox` | Bandeja unificada, reglas tipo ManyChat, Smart Inbox, CRM social, casos/SLA | S4–S5 |
| `socialcontrol/listening` | Escucha de menciones/palabras clave (tipo Brand24), alertas | S6 |
| `socialcontrol/agents` | Agentes LLM (Anthropic) con cola de aprobación humana y auditoría | S4 |
| `socialcontrol/analytics` | Métricas, paneles, informes de competencia y de equipo | S3–S7 |
| `socialcontrol/advocacy` | Programa voluntario de empleados embajadores (contenido sugerido, participación opcional) | S7 |
| `socialcontrol/jobs` | Planificador (APScheduler 3.x), reintentos, colas | S1 |
| `socialcontrol/web` | Aplicación web multi-cliente (FastAPI + Jinja), autenticación y permisos | S1–S2 |
| `socialcontrol/webhooks` | Recepción y verificación de webhooks oficiales | S2 |

## Principios

- **APIs oficiales primero**; la granja es un complemento asistido (ver `docs/COMPLIANCE.md`).
- **Humano en el bucle** para todo lo que sea visible para terceros.
- **Validación con pydantic** en todas las fronteras (API, config, webhooks).
- **SQL parametrizado** siempre; migraciones con Alembic (nueva línea base en S1).
- **Secretos en el llavero del sistema**; nunca en el repositorio.
- **TDD**: cada cambio llega con pruebas; la suite y las pruebas de cumplimiento en verde.

## Ejecución

- `python -m socialcontrol desktop` — consola de granja (incluye el agente remoto).
- `python -m socialcontrol farm-agent` — agente remoto sin interfaz (`:8765`).
- El agente solo acepta localhost, LAN privada y Tailscale; API key de 256 bits en el llavero.
