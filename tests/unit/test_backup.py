import os
import sqlite3
import tempfile
import pytest
from socialcontrol.core.database import DatabaseManager

class TestDatabaseBackup:
    
    @pytest.fixture(autouse=True)
    def setup_db(self):
        # Create a temporary directory for backups
        self.temp_dir = tempfile.TemporaryDirectory()
        self.backup_dir = self.temp_dir.name
        
        # Create a temporary DB file
        self.temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db.close()
        self.db_path = self.temp_db.name
        
        # Initialize modular database manager
        self.db = DatabaseManager(self.db_path)
        
        yield
        
        # Clean up
        self.temp_dir.cleanup()
        try:
            os.unlink(self.db_path)
            for ext in ['-wal', '-shm']:
                if os.path.exists(self.db_path + ext):
                    os.unlink(self.db_path + ext)
        except Exception:
            pass

    def test_wal_mode_enabled(self):
        """Verify get_connection sets journal_mode=WAL and synchronous=NORMAL."""
        with self.db.get_connection() as conn:
            journal_mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            synchronous = conn.execute("PRAGMA synchronous;").fetchone()[0]
            
            assert journal_mode.lower() == "wal"
            # 1 maps to NORMAL in SQLite pragma values
            assert synchronous == 1

    def test_run_backup_process(self):
        """Verify backup process executes successfully and copies DB content."""
        # Add a device in the source database first
        self.db.register_device("BACKUP_DEV", "Backup Phone")
        
        # Run backup
        success, backup_path = self.db.run_backup_process(self.db_path)
        assert success is True
        assert os.path.exists(backup_path)
        
        # Verify the backup has the correct database contents
        conn = sqlite3.connect(backup_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM devices WHERE device_serial = ?", ("BACKUP_DEV",))
        row = cursor.fetchone()
        assert row is not None
        assert row["alias"] == "Backup Phone"
        conn.close()
        
        # Clean up backup file
        if os.path.exists(backup_path):
            os.unlink(backup_path)

    def test_prune_backups_retention(self):
        """Verify that older backups are pruned when they exceed max_retention (7)."""
        backup_dir = os.path.join(os.path.dirname(self.db_path), "test_backups_retention")
        os.makedirs(backup_dir, exist_ok=True)
        
        try:
            # Create 10 dummy files simulating backups
            for i in range(10):
                # Using timestamps: socialcontrol_backup_20260617_08200{i}.db
                filename = f"socialcontrol_backup_20260617_08200{i}.db"
                with open(os.path.join(backup_dir, filename), "w") as f:
                    f.write("dummy content")
            
            # Verify 10 files exist
            files_before = [f for f in os.listdir(backup_dir) if f.startswith("socialcontrol_backup_")]
            assert len(files_before) == 10
            
            # Trigger prune
            self.db.prune_backups(backup_dir, max_retention=7)
            
            # Verify only 7 newest exist
            files_after = [f for f in os.listdir(backup_dir) if f.startswith("socialcontrol_backup_")]
            assert len(files_after) == 7
            
            # The oldest 3 should be gone (082000, 082001, 082002)
            assert "socialcontrol_backup_20260617_082000.db" not in files_after
            assert "socialcontrol_backup_20260617_082001.db" not in files_after
            assert "socialcontrol_backup_20260617_082002.db" not in files_after
            # Newest ones should still exist
            assert "socialcontrol_backup_20260617_082009.db" in files_after
        finally:
            # Cleanup directory
            if os.path.exists(backup_dir):
                import shutil
                shutil.rmtree(backup_dir)

    def test_devices_updated_at_trigger(self):
        """El trigger de ``devices`` actualiza ``updated_at`` al modificar una fila."""
        import time
        with self.db.get_connection() as conn:
            triggers = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")]
            assert "trg_devices_updated_at" in triggers

            self.db.register_device("TRIG_DEV", "Trigger Test")
            updated_at_1 = conn.execute("SELECT updated_at FROM devices WHERE device_serial = 'TRIG_DEV'").fetchone()[0]
            assert updated_at_1

            time.sleep(1.1)
            conn.execute("UPDATE devices SET alias = 'Updated Name' WHERE device_serial = 'TRIG_DEV'")
            conn.commit()
            updated_at_2 = conn.execute("SELECT updated_at FROM devices WHERE device_serial = 'TRIG_DEV'").fetchone()[0]
            assert updated_at_1 != updated_at_2


class TestConfigBackupEncryption:
    @pytest.fixture(autouse=True)
    def setup_files(self):
        # Create a temp directory for zip files and configs
        self.temp_dir = tempfile.TemporaryDirectory()
        self.test_dir = self.temp_dir.name
        
        # Backup original files if they exist in the root
        from socialcontrol.core.backup_manager import get_config_file_paths
        self.config_path, self.names_path = get_config_file_paths()
        
        self.orig_config = None
        if os.path.exists(self.config_path):
            with open(self.config_path, "rb") as f:
                self.orig_config = f.read()
                
        self.orig_names = None
        if os.path.exists(self.names_path):
            with open(self.names_path, "rb") as f:
                self.orig_names = f.read()
                
        yield
        
        # Restore original files
        self.temp_dir.cleanup()
        if self.orig_config is not None:
            with open(self.config_path, "wb") as f:
                f.write(self.orig_config)
        elif os.path.exists(self.config_path):
            os.unlink(self.config_path)
            
        if self.orig_names is not None:
            with open(self.names_path, "wb") as f:
                f.write(self.orig_names)
        elif os.path.exists(self.names_path):
            os.unlink(self.names_path)

    def test_backup_encryption_roundtrip(self):
        """Test configuration export and import round-trip with encryption."""
        import json
        from socialcontrol.core.backup_manager import ConfigExporter, ConfigImporter
        
        password = "ConfPassword9988!"
        zip_path = os.path.join(self.test_dir, "test_config_backup.zip")
        
        # Setup dummy configs
        test_config = {"scrcpy_path": "test_path", "max_fps": 30}
        test_names = {"DEVICE_S5": "Samsung S24"}
        
        with open(self.config_path, "w") as f:
            json.dump(test_config, f)
        with open(self.names_path, "w") as f:
            json.dump(test_names, f)
            
        # Export
        exporter = ConfigExporter(password)
        success, err = exporter.export_to_zip(zip_path)
        assert success is True, f"Config export failed: {err}"
        assert os.path.exists(zip_path)
        
        # Change local configs to fake values
        with open(self.config_path, "w") as f:
            json.dump({"scrcpy_path": "fake", "max_fps": 1}, f)
            
        # Import back
        importer = ConfigImporter(password)
        success, err = importer.import_from_zip(zip_path)
        assert success is True, f"Config import failed: {err}"
        
        # Verify restored values
        with open(self.config_path, "r") as f:
            restored_config = json.load(f)
        assert restored_config["scrcpy_path"] == "test_path"
        assert restored_config["max_fps"] == 30
        
        # Test wrong password fails
        importer_wrong = ConfigImporter("WrongPassword")
        success_wrong, err_wrong = importer_wrong.import_from_zip(zip_path)
        assert success_wrong is False
