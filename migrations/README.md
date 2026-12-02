# Migraciones (Alembic)

Las migraciones del proyecto anterior se eliminaron en Sprint 0: describían un
esquema de otro dominio que ya no existe.

- `env.py` y `script.py.mako` se conservan como plantilla de Alembic.
- La **nueva línea base** del esquema de socialcontrol (clientes, cuentas
  sociales, publicaciones, bandeja de entrada, métricas, auditoría) se creará en
  **Sprint 1** junto con el modelo de datos definitivo.
- Mientras tanto, `socialcontrol.core.database.DatabaseManager` crea solo las
  tablas mínimas de la consola de granja (`devices`, `assistant_history`).
