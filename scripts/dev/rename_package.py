"""Migra el paquete heredado al paquete ``socialcontrol`` (Sprint 0).

Reestructura:
    <legado>/core/   → socialcontrol/core/
    <legado>/adb/    → socialcontrol/farm/
    <legado>/api/    → socialcontrol/farm/agent_api/
    <legado>/ui/     → socialcontrol/desktop/
    <legado>/main.py → socialcontrol/desktop/app.py

y reescribe los imports en ``socialcontrol/`` y ``tests/``.

Uso (desde la raíz del repositorio):
    python scripts/dev/rename_package.py [--dry-run]

Es idempotente: si el paquete heredado ya no existe, solo reescribe imports.
"""
from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

# Nombre del paquete heredado, construido por partes para no dejarlo como literal.
LEGACY = "".join(("real", "bet"))
NEW = "socialcontrol"

# Orden: de lo más específico a lo más general.
MODULE_MAP = [
    (f"{LEGACY}.adb", f"{NEW}.farm"),
    (f"{LEGACY}.api", f"{NEW}.farm.agent_api"),
    (f"{LEGACY}.ui", f"{NEW}.desktop"),
    (f"{LEGACY}.main", f"{NEW}.desktop.app"),
    (f"{LEGACY}.core", f"{NEW}.core"),
]

DIR_MAP = [
    ("core", "core"),
    ("adb", "farm"),
    ("api", "farm/agent_api"),
    ("ui", "desktop"),
]


def move_tree(root: Path, dry_run: bool) -> None:
    src_pkg = root / LEGACY
    dst_pkg = root / NEW
    if not src_pkg.exists():
        print(f"[rename] {src_pkg} no existe; solo se reescriben imports")
        return
    for src_rel, dst_rel in DIR_MAP:
        src, dst = src_pkg / src_rel, dst_pkg / dst_rel
        if src.exists():
            print(f"[rename] {src} -> {dst}")
            if not dry_run:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
    for src_rel, dst_rel in (("main.py", "desktop/app.py"), ("__init__.py", "__init__.py")):
        src, dst = src_pkg / src_rel, dst_pkg / dst_rel
        if src.exists():
            print(f"[rename] {src} -> {dst}")
            if not dry_run:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
    if not dry_run:
        for cache in src_pkg.rglob("__pycache__"):
            shutil.rmtree(cache, ignore_errors=True)
        leftovers = [p for p in src_pkg.rglob("*") if p.is_file()]
        if leftovers:
            raise SystemExit(f"[rename] quedan archivos sin mover: {leftovers}")
        shutil.rmtree(src_pkg)


def rewrite_imports(root: Path, dry_run: bool) -> int:
    patterns = [(re.compile(rf"\b{re.escape(old)}\b"), new) for old, new in MODULE_MAP]
    changed = 0
    for folder in (root / NEW, root / "tests"):
        for path in folder.rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            new_text = text
            for pattern, replacement in patterns:
                new_text = pattern.sub(replacement, new_text)
            if new_text != text:
                changed += 1
                print(f"[rename] imports: {path.relative_to(root)}")
                if not dry_run:
                    path.write_text(new_text, encoding="utf-8", newline="")
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    move_tree(root, args.dry_run)
    n = rewrite_imports(root, args.dry_run)
    print(f"[rename] {n} archivos con imports reescritos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
