# socialcontrol

Plataforma de gestión de redes sociales para agencias: publicación y métricas en Facebook,
Instagram, TikTok y X mediante **APIs oficiales**, bandeja de entrada con automatización,
escucha social, agentes LLM con **aprobación humana** y paneles de métricas. Incluye la consola
de una **granja de teléfonos Android** que se usa solo para operar cuentas oficiales de clientes
de forma asistida por un operador.

> Límite de cumplimiento: sin interacción falsa, sin evasión de detección, sin rotación de IP ni
> suplantación de dispositivos. Ver [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md).

## Inicio rápido (Windows)

```powershell
git clone https://github.com/mbaretesaas/socialcontrol.git
cd socialcontrol
python -m pip install -e ".[web,desktop,dev]"

# Herramientas de la granja (scrcpy + adb en vendor\scrcpy, ignorado por git)
powershell -ExecutionPolicy Bypass -File scripts\farm\instalar-scrcpy.ps1

# Claves ADB del proveedor de la granja (opcional): copiar a keys\ (ignorado por git)

python -m socialcontrol desktop               # consola de granja (incluye el agente remoto)
python -m socialcontrol farm-agent            # solo agente remoto en :8765
python -m socialcontrol farm-agent --show-key # API key para el panel web
```

Configuración local: copia `.env.example` a `.env` si necesitas cambiar puertos o rutas.
Plantillas: `farm_devices.example.json`, `device_names.example.json`.

## Pruebas

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
python -m pytest -q -m "not farm and not live"
python -m pytest tests/compliance -q
```

## Documentación

- [`CLAUDE.md`](CLAUDE.md) — misión, reglas y comandos.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — arquitectura.
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — sprints S0–S8.
- [`docs/COMPLIANCE.md`](docs/COMPLIANCE.md) — límite duro y controles.
- [`docs/CONTROL_REMOTO.md`](docs/CONTROL_REMOTO.md) y [`docs/ESTADO_GRANJA.md`](docs/ESTADO_GRANJA.md) — granja.
- [`AGENTS.md`](AGENTS.md) — equipo de subagentes.
- [`MIGRATION_NOTES.md`](MIGRATION_NOTES.md) — migración desde el proyecto anterior.
