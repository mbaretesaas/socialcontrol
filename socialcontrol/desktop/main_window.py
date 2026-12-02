from PyQt6.QtWidgets import (
    QMainWindow, QVBoxLayout, QHBoxLayout, QWidget, QLabel,
    QListWidget, QStackedWidget, QFrame, QPushButton, QListWidgetItem
)
from PyQt6.QtCore import QSize, Qt
from socialcontrol.desktop.widgets.device_grid import DeviceGridWidget
from socialcontrol.desktop.widgets.flow_manager_widget import FlowManagerWidget
from socialcontrol.desktop.widgets.box_controller_widget import BoxControllerWidget
from socialcontrol.desktop.widgets.inspector_widget import AndroidInspectorWidget
from socialcontrol.desktop.widgets.remote_control_widget import RemoteControlWidget
from socialcontrol.core.database import DatabaseManager
from socialcontrol.core.crypto import CryptoManager
from socialcontrol.farm.adb_client import ADBClient


class TabsFacade:
    """Compatibility facade to allow existing tests that query QTabWidget to pass without changes."""
    def __init__(self, sidebar: QListWidget, stack: QStackedWidget):
        self._sidebar = sidebar
        self._stack = stack

    def count(self) -> int:
        return self._sidebar.count()

    def tabText(self, index: int) -> str:
        main_win = self._sidebar.window()
        if hasattr(main_win, "menu_items") and index < len(main_win.menu_items):
            icon, name = main_win.menu_items[index]
            return f"{icon} {name}"
        item = self._sidebar.item(index)
        return item.text() if item else ""

    def widget(self, index: int) -> QWidget:
        return self._stack.widget(index)


class MainWindow(QMainWindow):
    """Ventana principal de la consola de granja: dispositivos, inspector,
    automatizaciones, Box Controller y control remoto."""

    def __init__(self, db_manager: DatabaseManager, crypto_manager: CryptoManager, adb_client: ADBClient, parent=None,
                 remote_server=None):
        super().__init__(parent)
        self.remote_server = remote_server
        self.db = db_manager
        self.crypto = crypto_manager
        self.adb = adb_client
        
        self.setWindowTitle("socialcontrol — Consola de Granja")
        self.setMinimumSize(QSize(1024, 768))
        
        self.sidebar_collapsed = False
        self.menu_items = [
            ("📱", "Dispositivos"),
            ("🔍", "Inspector"),
            ("⚡", "Automatizaciones"),
            ("📦", "Box Controller"),
            ("🌐", "Control Remoto"),
        ]
        self._init_ui()

    def _init_ui(self):
        # Premium cyber-dark dashboard theme styling
        self.setStyleSheet("""
            QMainWindow {
                background-color: #0B0F19;
            }
            QListWidget {
                background-color: #0F172A;
                border: none;
                border-right: 1px solid #1E293B;
                padding-top: 10px;
            }
            QListWidget::item {
                color: #94A3B8;
                padding: 12px 16px;
                border-radius: 6px;
                margin: 4px 8px;
                font-weight: bold;
                font-size: 12px;
            }
            QListWidget::item:hover {
                background-color: #1E293B;
                color: #F8FAFC;
            }
            QListWidget::item:selected {
                background-color: #312E81;
                color: #818CF8;
                border-left: 3px solid #6366F1;
            }
            QComboBox {
                background-color: #1F2937;
                color: #F9FAFB;
                border: 1px solid #374151;
                border-radius: 4px;
                padding: 4px 8px;
                font-weight: bold;
            }
            QComboBox QAbstractItemView {
                background-color: #1F2937;
                color: #F9FAFB;
                selection-background-color: #4F46E5;
                selection-color: #FFFFFF;
                border: 1px solid #374151;
            }
            QScrollBar:vertical {
                border: none;
                background-color: #0B0F19;
                width: 10px;
                margin: 0px 0px 0px 0px;
            }
            QScrollBar::handle:vertical {
                background-color: #1F2937;
                min-height: 20px;
                border-radius: 5px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #4F46E5;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                border: none;
                background: none;
            }
            QScrollBar::up-arrow:vertical, QScrollBar::down-arrow:vertical {
                border: none;
                background: none;
            }
            QScrollBar:horizontal {
                border: none;
                background-color: #0B0F19;
                height: 10px;
                margin: 0px 0px 0px 0px;
            }
            QScrollBar::handle:horizontal {
                background-color: #1F2937;
                min-width: 20px;
                border-radius: 5px;
            }
            QScrollBar::handle:horizontal:hover {
                background-color: #4F46E5;
            }
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                border: none;
                background: none;
            }
        """)

        # Main Layout
        central_widget = QWidget(self)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Left Sidebar Frame (Logo/Header + List)
        self.sidebar_frame = QFrame(self)
        self.sidebar_frame.setObjectName("SidebarFrame")
        self.sidebar_frame.setStyleSheet("""
            QFrame#SidebarFrame {
                background-color: #0F172A;
                border-right: 1px solid #1E293B;
            }
        """)
        sidebar_layout = QVBoxLayout(self.sidebar_frame)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(0)

        # Top logo & toggle bar (Sandwich button ☰ + Title)
        self.top_sidebar_bar = QWidget(self.sidebar_frame)
        self.top_sidebar_bar.setStyleSheet("background-color: #0B0F19; border-bottom: 1px solid #1E293B;")
        top_bar_layout = QHBoxLayout(self.top_sidebar_bar)
        top_bar_layout.setContentsMargins(8, 8, 8, 8)
        top_bar_layout.setSpacing(8)

        # Sandwich toggle button
        self.btn_toggle_sidebar = QPushButton("☰", self.top_sidebar_bar)
        self.btn_toggle_sidebar.setFixedSize(32, 32)
        self.btn_toggle_sidebar.setStyleSheet("""
            QPushButton {
                background: transparent;
                color: #F8FAFC;
                font-size: 18px;
                font-weight: bold;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #1E293B;
            }
        """)
        self.btn_toggle_sidebar.clicked.connect(self.toggle_sidebar)
        self.btn_toggle_sidebar.setToolTip("Expandir/Colapsar Menú")
        top_bar_layout.addWidget(self.btn_toggle_sidebar)

        # App title logo label (Hides when collapsed)
        self.logo_label = QLabel("socialcontrol · Granja", self.top_sidebar_bar)
        self.logo_label.setStyleSheet("color: #F8FAFC; font-size: 13px; font-weight: bold; background: transparent; border: none;")
        top_bar_layout.addWidget(self.logo_label)
        sidebar_layout.addWidget(self.top_sidebar_bar)

        # Sidebar navigation list
        self.sidebar = QListWidget(self)
        self.sidebar.setObjectName("SidebarList")
        sidebar_layout.addWidget(self.sidebar)

        # Right view container (Stacked Widget)
        self.stack = QStackedWidget(self)
        self.stack.setStyleSheet("background-color: #0B0F19;")

        # Populate Views (Do not add items here, update_sidebar_items handles it)
        self.tab_devices = DeviceGridWidget(self.db, self.adb, self)
        self.stack.addWidget(self.tab_devices)

        self.tab_inspector = AndroidInspectorWidget(self.adb, self)
        self.stack.addWidget(self.tab_inspector)

        self.tab_flows = FlowManagerWidget(self.adb, self)
        self.stack.addWidget(self.tab_flows)

        self.tab_box = BoxControllerWidget(self)
        self.stack.addWidget(self.tab_box)

        self.tab_remote = RemoteControlWidget(self.adb, self.remote_server, self)
        self.stack.addWidget(self.tab_remote)

        # Connect navigation triggers
        self.sidebar.currentRowChanged.connect(self.stack.setCurrentIndex)
        
        # Initial populate and default display settings
        self.update_sidebar_items(collapsed=False)
        self.sidebar.setCurrentRow(0)

        # Assemble layout
        self.sidebar_frame.setFixedWidth(220)
        main_layout.addWidget(self.sidebar_frame)
        main_layout.addWidget(self.stack, 1)

        self.setCentralWidget(central_widget)
        
        # Collapse sidebar by default to save space on startup
        self.toggle_sidebar()

        # Compatibility Facade for automated tests
        self.tabs = TabsFacade(self.sidebar, self.stack)

    def toggle_fullscreen(self, enabled: bool):
        if enabled:
            self.sidebar_frame.hide()
            self.showFullScreen()
        else:
            self.sidebar_frame.show()
            self.showNormal()

    def keyPressEvent(self, event):
        from PyQt6.QtCore import Qt
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.toggle_fullscreen(False)
            if hasattr(self, "tab_devices"):
                self.tab_devices.btn_fullscreen_grid.setText("⛶ Pantalla Completa")
            event.accept()
        super().keyPressEvent(event)

    def toggle_sidebar(self):
        self.sidebar_collapsed = not self.sidebar_collapsed
        if not self.sidebar_collapsed:
            # Expand it
            self.sidebar_frame.setFixedWidth(220)
            self.logo_label.show()
            self.sidebar.setStyleSheet("""
                QListWidget#SidebarList {
                    background-color: #0F172A;
                    border: none;
                    padding-top: 10px;
                }
                QListWidget#SidebarList::item {
                    color: #94A3B8;
                    padding: 12px 16px;
                    border-radius: 6px;
                    margin: 4px 8px;
                    font-weight: bold;
                    font-size: 12px;
                }
                QListWidget#SidebarList::item:hover {
                    background-color: #1E293B;
                    color: #F8FAFC;
                }
                QListWidget#SidebarList::item:selected {
                    background-color: #312E81;
                    color: #818CF8;
                    border-left: 3px solid #6366F1;
                }
            """)
            self.update_sidebar_items(collapsed=False)
        else:
            # Collapse it
            self.sidebar_frame.setFixedWidth(50)
            self.logo_label.hide()
            self.sidebar.setStyleSheet("""
                QListWidget#SidebarList {
                    background-color: #0F172A;
                    border: none;
                    padding-top: 10px;
                }
                QListWidget#SidebarList::item {
                    color: #94A3B8;
                    padding: 12px 0px;
                    border-radius: 6px;
                    margin: 4px 4px;
                    font-size: 16px;
                }
                QListWidget#SidebarList::item:hover {
                    background-color: #1E293B;
                    color: #F8FAFC;
                }
                QListWidget#SidebarList::item:selected {
                    background-color: #312E81;
                    color: #818CF8;
                    border-left: 3px solid #6366F1;
                }
            """)
            self.update_sidebar_items(collapsed=True)

    def update_sidebar_items(self, collapsed=True):
        self.sidebar.blockSignals(True)
        curr_row = self.sidebar.currentRow()
        self.sidebar.clear()
        
        for icon, name in self.menu_items:
            text = icon if collapsed else f"{icon}  {name}"
            item = QListWidgetItem(text)
            if collapsed:
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            item.setToolTip(name)
            self.sidebar.addItem(item)
            
        self.sidebar.setCurrentRow(curr_row if curr_row >= 0 else 0)
        self.sidebar.blockSignals(False)

    def closeEvent(self, event):
        # Clean up child panels that have active threads, processes or timers
        if hasattr(self, "tab_devices") and self.tab_devices:
            # Close all active floating windows
            for card in list(self.tab_devices.cards.values()):
                if getattr(card, "floating_win", None):
                    try:
                        card.floating_win.close()
                    except Exception:
                        pass
            try:
                self.tab_devices.scan_timer.stop()
            except Exception:
                pass
            try:
                self.tab_devices.stop_all_screens()
            except Exception:
                pass


        if getattr(self, "tab_remote", None):
            try:
                self.tab_remote.timer.stop()
                if self.tab_remote.server:
                    self.tab_remote.server.stop()
            except Exception:
                pass

        super().closeEvent(event)
