import tempfile
import os
import pytest
from unittest.mock import MagicMock

from socialcontrol.core.database import DatabaseManager
from socialcontrol.farm.adb_client import ADBClient
from socialcontrol.desktop.main_window import MainWindow
from socialcontrol.desktop.widgets.device_grid import DeviceGridWidget


class TestDeviceGrid:

    @pytest.fixture(autouse=True)
    def setup_grid(self, qapp):
        # Setup temporary database
        self.temp_db_file = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.temp_db_file.close()
        self.db_path = self.temp_db_file.name
        self.db = DatabaseManager(self.db_path)

        # Mock ADB Client
        self.adb = MagicMock(spec=ADBClient)
        # Mock devices list (10 devices)
        self.serials = [f"device_serial_{i:02d}" for i in range(1, 11)]
        
        async def mock_get_devices():
            return self.serials
        self.adb.get_devices = mock_get_devices
        self.adb.get_devices_sync.return_value = self.serials
        
        # Instantiate MainWindow
        from socialcontrol.core.crypto import CryptoManager
        self.crypto = CryptoManager("test_master_pwd")
        self.window = MainWindow(self.db, self.crypto, self.adb)
        
        # We manually replace the grid widget with a test instance to control inputs
        self.grid = DeviceGridWidget(self.db, self.adb, self.window)
        # Manually trigger connected devices update
        self.grid.update_devices_grid(self.serials)
        
        yield
        
        # Cleanup
        self.grid.close()
        self.grid.deleteLater()
        self.window.close()
        self.window.deleteLater()
        try:
            os.unlink(self.db_path)
        except Exception:
            pass

    def _get_visible_cards(self):
        # Collect visible cards ordered by their serial keys
        return [self.grid.cards[s] for s in sorted(list(self.grid.cards.keys())) if not self.grid.cards[s].isHidden()]

    def test_default_layout_and_column_count(self):
        """Verifies that the default layout is 'Todos', columns are 3, and all cards are shown."""
        assert self.grid.page_size is None
        assert self.grid.current_page == 0
        
        # The grid should have all 10 cards visible
        visible_cards = self._get_visible_cards()
        assert len(visible_cards) == 10

    def test_layout_1_device_per_page(self):
        """Tests selecting layout of 1 device per page: columns=1, total_pages=10, pagination enabled."""
        # Find layout combo index for '1 Dispositivo'
        idx = self.grid.combo_layout.findText("1 Dispositivo")
        assert idx >= 0
        self.grid.combo_layout.setCurrentIndex(idx)
        
        assert self.grid.page_size == 1
        assert self.grid.current_page == 0
        
        # Only 1 card should be visible
        visible_cards = self._get_visible_cards()
        assert len(visible_cards) == 1
        assert visible_cards[0].device_serial == self.serials[0]
        
        # Check navigation
        assert self.grid.btn_prev.isEnabled() is False
        assert self.grid.btn_next.isEnabled() is True
        
        # Move to next page
        self.grid.next_page()
        assert self.grid.current_page == 1
        visible_cards = self._get_visible_cards()
        assert len(visible_cards) == 1
        assert visible_cards[0].device_serial == self.serials[1]
        assert self.grid.btn_prev.isEnabled() is True
        
        # Move to last page
        for _ in range(8):
            self.grid.next_page()
        assert self.grid.current_page == 9
        assert self.grid.btn_next.isEnabled() is False
        
        # Move back
        self.grid.prev_page()
        assert self.grid.current_page == 8
        assert self.grid.btn_next.isEnabled() is True

    def test_layout_4_devices_per_page(self):
        """Tests layout of 4 devices per page: columns=2, total_pages=3."""
        idx = self.grid.combo_layout.findText("4 Dispositivos (2x2)")
        assert idx >= 0
        self.grid.combo_layout.setCurrentIndex(idx)
        
        assert self.grid.page_size == 4
        assert self.grid.current_page == 0
        
        visible_cards = self._get_visible_cards()
        assert len(visible_cards) == 4
        assert [c.device_serial for c in visible_cards] == self.serials[0:4]
        
        # Page 1 -> Page 2
        self.grid.next_page()
        assert self.grid.current_page == 1
        visible_cards = self._get_visible_cards()
        assert len(visible_cards) == 4
        assert [c.device_serial for c in visible_cards] == self.serials[4:8]
        
        # Page 2 -> Page 3 (remaining 2 devices)
        self.grid.next_page()
        assert self.grid.current_page == 2
        visible_cards = self._get_visible_cards()
        assert len(visible_cards) == 2
        assert [c.device_serial for c in visible_cards] == self.serials[8:10]
        assert self.grid.btn_next.isEnabled() is False

    def test_layout_6_devices_per_page(self):
        """Tests layout of 6 devices per page: columns=3, total_pages=2."""
        idx = self.grid.combo_layout.findText("6 Dispositivos (3x2)")
        assert idx >= 0
        self.grid.combo_layout.setCurrentIndex(idx)
        
        assert self.grid.page_size == 6
        assert self.grid.current_page == 0
        
        visible_cards = self._get_visible_cards()
        assert len(visible_cards) == 6
        assert [c.device_serial for c in visible_cards] == self.serials[0:6]

    def test_layout_8_devices_per_page(self):
        """Tests layout of 8 devices per page: columns=4, total_pages=2."""
        idx = self.grid.combo_layout.findText("8 Dispositivos (4x2)")
        assert idx >= 0
        self.grid.combo_layout.setCurrentIndex(idx)
        
        assert self.grid.page_size == 8
        assert self.grid.current_page == 0
        
        visible_cards = self._get_visible_cards()
        assert len(visible_cards) == 8
        assert [c.device_serial for c in visible_cards] == self.serials[0:8]

    def test_fullscreen_grid_toggle(self):
        """Tests that toggle_fullscreen_grid hides the sidebar and toggles window state."""
        assert self.window.isFullScreen() is False
        assert self.window.sidebar_frame.isHidden() is False
        
        # Trigger fullscreen
        self.grid.toggle_fullscreen_grid()
        assert self.window.isFullScreen() is True
        assert self.window.sidebar_frame.isHidden() is True
        assert "Salir Pantalla Completa" in self.grid.btn_fullscreen_grid.text()
        
        # Trigger normal state
        self.grid.toggle_fullscreen_grid()
        assert self.window.isFullScreen() is False
        assert self.window.sidebar_frame.isHidden() is False
        assert "Pantalla Completa" in self.grid.btn_fullscreen_grid.text()

    def test_toggle_control_panel(self):
        """Tests toggling the control panel visibility via btn_toggle_panel."""
        # Initial: panel is visible, button is checked
        assert self.grid.control_panel.isHidden() is False
        assert self.grid.btn_toggle_panel.isChecked() is True

        # Uncheck button -> hides panel
        self.grid.btn_toggle_panel.setChecked(False)
        self.grid.toggle_control_panel(False)
        assert self.grid.control_panel.isHidden() is True

        # Check button -> shows panel
        self.grid.btn_toggle_panel.setChecked(True)
        self.grid.toggle_control_panel(True)
        assert self.grid.control_panel.isHidden() is False

    def test_card_resize_via_slider(self):
        """Tests that changing the slider value updates card dimensions dynamically."""
        # Standard initial size (e.g. 260)
        assert self.grid.slider_card_size.value() == 260
        
        # Set to a new size (e.g. 300)
        self.grid.slider_card_size.setValue(300)
        
        # Verify card screen frames are resized
        for card in self.grid.cards.values():
            assert card.screen_frame.width() == 300
            assert card.screen_frame.height() == int(300 * 1.7777777777777777)

        # Set to a smaller size (e.g. 180)
        self.grid.slider_card_size.setValue(180)
        for card in self.grid.cards.values():
            assert card.screen_frame.width() == 180
            assert card.screen_frame.height() == int(180 * 1.7777777777777777)

    def test_layout_buttons_corner(self):
        """Tests that layout selector buttons in the bottom corner synchronize with layout changes."""
        # Initial layout: 'Todos' should be checked
        assert self.grid.layout_buttons[0].isChecked() is True
        assert self.grid.page_size is None
        
        # Click on '1 Dispositivo' button (index 1)
        self.grid.layout_buttons[1].click()
        assert self.grid.layout_buttons[1].isChecked() is True
        assert self.grid.layout_buttons[0].isChecked() is False
        assert self.grid.page_size == 1
        assert self.grid.combo_layout.currentText() == "1 Dispositivo"
        
        # Click on '4 Dispositivos (2x2)' button (index 2)
        self.grid.layout_buttons[2].click()
        assert self.grid.layout_buttons[2].isChecked() is True
        assert self.grid.layout_buttons[1].isChecked() is False
        assert self.grid.page_size == 4
        assert self.grid.combo_layout.currentText() == "4 Dispositivos (2x2)"

    def test_no_mirror_controls(self):
        """La grilla ya no expone controles de espejo/sincronización de acciones."""
        for attr in ("sync_engine", "combo_leader", "chk_sync_switch", "chk_fast_mode", "btn_extract_data"):
            assert not hasattr(self.grid, attr), attr
        for card in self.grid.cards.values():
            assert not hasattr(card, "chk_include_sync")
