# Hoja de ruta

| Sprint | Objetivo | Entregables clave |
|---|---|---|
| **S0 — Base y limpieza** | Migrar el código útil de la granja, eliminar el dominio anterior y fijar el límite de cumplimiento | Paquete `socialcontrol`, CLI (`desktop`, `farm-agent`), `ShellGuard`, pruebas de cumplimiento, CI, documentación |
| **S1 — Núcleo de plataforma** | Modelo de datos multi-cliente y esqueleto web | Nueva línea base Alembic (clientes, marcas, cuentas sociales, usuarios/roles, auditoría), `pydantic-settings`, `jobs` (APScheduler), `web` con autenticación |
| **S2 — Conectores oficiales** | Conexión OAuth y lectura de datos | Meta Graph (Facebook Pages, Instagram Business), TikTok, X; webhooks verificados; pruebas de contrato con `respx` |
| **S3 — Publicación y métricas básicas** | Planificar y publicar como Metricool/Hootsuite | Calendario, borradores, flujo de aprobación, publicación por API, borrador asistido en la granja (intent de compartir + operador), métricas por publicación y por cuenta |
| **S4 — Bandeja y agentes** | Automatización de mensajes tipo ManyChat con humano en el bucle | Bandeja unificada (comentarios + DM por API), reglas/palabras clave, agentes LLM (Anthropic) que proponen respuestas, cola de aprobación y auditoría |
| **S5 — Smart Inbox y CRM social (Sprout Social)** | Atención al cliente a escala | Smart Inbox (priorización, etiquetas, asignación), CRM social (ficha de contacto con historial), casos con SLA y escalado, informes de tiempos de respuesta |
| **S6 — Escucha social (Brand24)** | Menciones y reputación | Búsquedas por palabra clave/marca vía fuentes oficiales, análisis de sentimiento, alertas, volumen y alcance |
| **S7 — Informes avanzados y advocacy (Sprout Social)** | Valor para dirección y equipos | Informes de competencia (benchmarks con datos públicos/oficiales), informes de equipo (productividad, SLA), programa **voluntario** de empleados embajadores (contenido sugerido, participación opcional, sin automatizar sus cuentas) |
| **S8 — Endurecimiento y lanzamiento** | Producción | Observabilidad, copias de seguridad, rendimiento, revisión de seguridad y de cumplimiento con las políticas de cada plataforma, documentación de operador |

Criterio transversal: cada sprint cierra con la suite completa y `tests/compliance` en verde.
