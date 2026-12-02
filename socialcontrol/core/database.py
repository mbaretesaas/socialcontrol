"""Acceso a la base de datos SQLite local (consola de granja).

Esquema mínimo de Sprint 0: ``devices`` y ``assistant_history``. El esquema
completo de la plataforma llegará en Sprint 1 con una nueva línea base de Alembic.
Todas las consultas usan parámetros (nunca interpolación de cadenas).
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from socialcontrol.core.paths import default_db_path

BACKUP_PREFIX = "socialcontrol_backup_"


class DatabaseManager:
    """Gestiona conexiones SQLite (WAL) y operaciones de esquema."""

    def __init__(self, db_path: str | None = None):
        if not db_path:
            db_path = default_db_path()
        self.db_path = os.path.abspath(db_path)
        db_dir = os.path.dirname(self.db_path)
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        self._init_db()

    @contextmanager
    def get_connection(self):
        """Devuelve una conexión con ``Row`` factory, claves foráneas y modo WAL."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        try:
            yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        """Crea las tablas mínimas si no existen."""
        with self.get_connection() as conn:
            conn.execute("""
            CREATE TABLE IF NOT EXISTS devices (
                device_serial   TEXT PRIMARY KEY,
                alias           TEXT,
                ip_address      TEXT,
                connection_type TEXT DEFAULT 'usb',
                is_active       INTEGER DEFAULT 1,
                last_seen_at    TEXT,
                created_at      TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at      TEXT DEFAULT CURRENT_TIMESTAMP
            );
            """)
            conn.execute("""
            CREATE TRIGGER IF NOT EXISTS trg_devices_updated_at
            AFTER UPDATE ON devices
            FOR EACH ROW WHEN NEW.updated_at = OLD.updated_at
            BEGIN
                UPDATE devices SET updated_at = CURRENT_TIMESTAMP
                WHERE device_serial = NEW.device_serial;
            END;
            """)
            conn.execute("""
            CREATE TABLE IF NOT EXISTS assistant_history (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                role            TEXT NOT NULL,
                content         TEXT NOT NULL,
                created_at      TEXT DEFAULT CURRENT_TIMESTAMP
            );
            """)
            conn.commit()

    # --- Dispositivos ---

    def register_device(self, device_serial: str, alias: str, ip_address: str | None = None,
                        connection_type: str = "usb", is_active: int = 1) -> bool:
        """Registra un dispositivo o actualiza sus datos si ya existe."""
        try:
            with self.get_connection() as conn:
                conn.execute("""
                INSERT INTO devices (device_serial, alias, ip_address, connection_type, is_active)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(device_serial) DO UPDATE SET
                    alias = excluded.alias,
                    ip_address = excluded.ip_address,
                    connection_type = excluded.connection_type,
                    is_active = excluded.is_active,
                    updated_at = CURRENT_TIMESTAMP
                """, (device_serial, alias, ip_address, connection_type, is_active))
                conn.commit()
                return True
        except sqlite3.Error:
            return False

    def get_device(self, device_serial: str) -> Optional[Dict[str, Any]]:
        """Devuelve los datos de un dispositivo."""
        with self.get_connection() as conn:
            row = conn.execute("SELECT * FROM devices WHERE device_serial = ?", (device_serial,)).fetchone()
            return dict(row) if row else None

    def get_all_devices(self) -> List[Dict[str, Any]]:
        """Devuelve todos los dispositivos registrados."""
        with self.get_connection() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM devices").fetchall()]

    def touch_device(self, device_serial: str) -> bool:
        """Marca la última vez que se vio un dispositivo."""
        with self.get_connection() as conn:
            cursor = conn.execute(
                "UPDATE devices SET last_seen_at = CURRENT_TIMESTAMP WHERE device_serial = ?",
                (device_serial,),
            )
            conn.commit()
            return cursor.rowcount > 0

    # --- Historial del asistente ---

    def add_assistant_message(self, role: str, content: str) -> None:
        """Añade un mensaje al historial del asistente (conserva los 20 últimos)."""
        with self.get_connection() as conn:
            conn.execute("INSERT INTO assistant_history (role, content) VALUES (?, ?)", (role, content))
            conn.execute("""
                DELETE FROM assistant_history
                WHERE id NOT IN (SELECT id FROM assistant_history ORDER BY id DESC LIMIT 20)
            """)
            conn.commit()

    def get_assistant_history(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Historial del asistente en orden cronológico."""
        with self.get_connection() as conn:
            rows = conn.execute(
                "SELECT role, content FROM assistant_history ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

    def clear_assistant_history(self) -> None:
        """Borra el historial del asistente."""
        with self.get_connection() as conn:
            conn.execute("DELETE FROM assistant_history")
            conn.commit()

    # --- Copias de seguridad ---

    def run_backup_process(self, db_path: str | None = None) -> Tuple[bool, str]:
        """Crea una copia de la base de datos con la API ``backup()`` de SQLite."""
        if not db_path:
            db_path = self.db_path
        backup_dir = os.path.join(os.path.dirname(os.path.abspath(db_path)), "backups")
        try:
            os.makedirs(backup_dir, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = os.path.join(backup_dir, f"{BACKUP_PREFIX}{timestamp}.db")
            src_conn = sqlite3.connect(db_path)
            dst_conn = sqlite3.connect(backup_path)
            with dst_conn:
                src_conn.backup(dst_conn)
            dst_conn.close()
            src_conn.close()
            self.prune_backups(backup_dir)
            return True, backup_path
        except (sqlite3.Error, OSError) as e:
            return False, str(e)

    def prune_backups(self, backup_dir: str, max_retention: int = 7) -> None:
        """Conserva solo las ``max_retention`` copias más recientes."""
        try:
            files = sorted(
                os.path.join(backup_dir, f)
                for f in os.listdir(backup_dir)
                if f.startswith(BACKUP_PREFIX) and f.endswith(".db")
            )
            while len(files) > max_retention:
                oldest = files.pop(0)
                if os.path.exists(oldest):
                    os.unlink(oldest)
        except OSError:
            pass

    def get_backup_info(self, backup_dir: str | None = None) -> Tuple[str, int]:
        """Fecha de la última copia y número de copias disponibles."""
        if backup_dir is None:
            backup_dir = os.path.join(os.path.dirname(self.db_path), "backups")
        if not os.path.exists(backup_dir):
            return "Ninguno", 0
        try:
            files = sorted(f for f in os.listdir(backup_dir) if f.startswith(BACKUP_PREFIX) and f.endswith(".db"))
            if not files:
                return "Ninguno", 0
            last_file = files[-1]
            parts = last_file.replace(BACKUP_PREFIX, "").replace(".db", "").split("_")
            if len(parts) == 2:
                d, t = parts
                return f"{d[0:4]}-{d[4:6]}-{d[6:8]} {t[0:2]}:{t[2:4]}:{t[4:6]}", len(files)
            mtime = os.path.getmtime(os.path.join(backup_dir, last_file))
            return datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S"), len(files)
        except OSError:
            return "Ninguno", 0
