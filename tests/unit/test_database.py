import os
import tempfile
import pytest
from socialcontrol.core.database import DatabaseManager


class TestDatabaseManager:

    @pytest.fixture(autouse=True)
    def setup_db(self):
        # Create a temporary file for the database
        self.temp_db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db_file.close()
        self.db_path = self.temp_db_file.name
        
        self.db = DatabaseManager(self.db_path)
        
        yield
        
        # Clean up
        try:
            os.unlink(self.db_path)
            # Remove WAL files if any exist
            for ext in ['-wal', '-shm']:
                if os.path.exists(self.db_path + ext):
                    os.unlink(self.db_path + ext)
        except Exception:
            pass

    def test_database_initialization_pragmas(self):
        """Verifies connection uses WAL mode and Normal sync settings."""
        with self.db.get_connection() as conn:
            journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            synchronous = conn.execute("PRAGMA synchronous;").fetchone()[0]
            
            assert journal_mode.lower() == "wal"
            # 1 maps to NORMAL in SQLite pragma values
            assert synchronous == 1

    def test_register_and_get_device(self):
        """Registra un dispositivo y lo recupera."""
        assert self.db.register_device("SER-1", "Teléfono 1", ip_address="10.0.0.5", connection_type="tcp") is True
        dev = self.db.get_device("SER-1")
        assert dev is not None
        assert dev["alias"] == "Teléfono 1"
        assert dev["connection_type"] == "tcp"
        assert "balance" not in dev
        assert "stop_loss_limit" not in dev

    def test_register_device_upsert(self):
        """Registrar dos veces el mismo serial actualiza en lugar de duplicar."""
        self.db.register_device("SER-2", "A")
        self.db.register_device("SER-2", "B")
        devices = self.db.get_all_devices()
        assert len(devices) == 1
        assert devices[0]["alias"] == "B"

    def test_assistant_history_keeps_last_20(self):
        """El historial del asistente conserva solo los 20 últimos mensajes."""
        for i in range(25):
            self.db.add_assistant_message("user", f"msg {i}")
        history = self.db.get_assistant_history(limit=50)
        assert len(history) == 20
        assert history[-1]["content"] == "msg 24"
        self.db.clear_assistant_history()
        assert self.db.get_assistant_history() == []

    def test_only_minimal_tables_exist(self):
        """El esquema de Sprint 0 solo contiene tablas mínimas."""
        with self.db.get_connection() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        tables.discard("sqlite_sequence")
        assert tables == {"devices", "assistant_history"}
