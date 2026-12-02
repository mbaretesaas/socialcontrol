import asyncio
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QTextEdit, QCheckBox, QScrollArea, QWidget,
    QListWidget, QMessageBox
)

class ADBCommandDialog(QDialog):
    """Dialog to execute custom ADB shell commands on one or multiple devices in parallel."""
    def __init__(self, devices_list, adb_client, parent=None):
        super().__init__(parent)
        self.devices_list = devices_list
        self.adb = adb_client
        self.setWindowTitle("Consola ADB manual - socialcontrol")
        self.setMinimumSize(550, 450)
        self.resize(600, 500)
        self.setStyleSheet("background-color: #0B0F19; color: #F3F4F6; font-family: 'Segoe UI', sans-serif;")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        
        # 1. Device Selection
        lbl_select = QLabel("<b>Seleccionar dispositivos destino:</b>", self)
        layout.addWidget(lbl_select)
        
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFixedHeight(100)
        scroll.setStyleSheet("QScrollArea { border: 1px solid #1F2937; background-color: #111827; border-radius: 6px; }")
        
        scroll_widget = QWidget()
        scroll_widget.setStyleSheet("background-color: #111827;")
        scroll_layout = QVBoxLayout(scroll_widget)
        scroll_layout.setContentsMargins(6, 6, 6, 6)
        scroll_layout.setSpacing(4)
        
        self.checkboxes = {}
        for serial in self.devices_list:
            chk = QCheckBox(serial, scroll_widget)
            chk.setChecked(True)
            chk.setStyleSheet("QCheckBox { color: #D1D5DB; font-size: 11px; }")
            scroll_layout.addWidget(chk)
            self.checkboxes[serial] = chk
            
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)
        
        # 2. Command Line Input
        cmd_layout = QHBoxLayout()
        self.txt_command = QLineEdit(self)
        self.txt_command.setPlaceholderText("Ingresa comando shell (ej: getprop ro.product.model)")
        self.txt_command.setStyleSheet("""
            QLineEdit {
                background-color: #1F2937;
                border: 1px solid #374151;
                border-radius: 6px;
                color: #F3F4F6;
                padding: 6px 10px;
                font-size: 12px;
            }
        """)
        cmd_layout.addWidget(self.txt_command)
        
        self.btn_run = QPushButton("Ejecutar", self)
        self.btn_run.setStyleSheet("""
            QPushButton {
                background-color: #6366F1;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 6px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #4F46E5;
            }
        """)
        self.btn_run.clicked.connect(self._on_run_clicked)
        cmd_run_layout = QHBoxLayout()
        cmd_run_layout.addWidget(self.btn_run)
        
        # Self-select helpers
        self.btn_select_all = QPushButton("Todos", self)
        self.btn_select_all.setStyleSheet("QPushButton { background-color: #374151; color: white; border: none; border-radius: 6px; padding: 6px 12px; }")
        self.btn_select_all.clicked.connect(self._on_select_all)
        cmd_run_layout.addWidget(self.btn_select_all)
        
        cmd_layout.addLayout(cmd_run_layout)
        layout.addLayout(cmd_layout)
        
        # 3. Output Log Text Box
        lbl_log = QLabel("<b>Consola de Salida:</b>", self)
        layout.addWidget(lbl_log)
        
        self.txt_log = QTextEdit(self)
        self.txt_log.setReadOnly(True)
        self.txt_log.setStyleSheet("""
            QTextEdit {
                background-color: #030712;
                border: 1px solid #1F2937;
                border-radius: 6px;
                color: #10B981;
                font-family: 'Consolas', monospace;
                font-size: 11px;
            }
        """)
        layout.addWidget(self.txt_log)
        
    def _on_select_all(self):
        for chk in self.checkboxes.values():
            chk.setChecked(True)
            
    def _on_run_clicked(self):
        cmd_str = self.txt_command.text().strip()
        if not cmd_str:
            return
        
        selected_serials = [serial for serial, chk in self.checkboxes.items() if chk.isChecked()]
        if not selected_serials:
            self.txt_log.append("⚠️ Error: No has seleccionado ningún dispositivo.\n")
            return
            
        self.txt_log.append(f"⚡ Ejecutando: '{cmd_str}' en {len(selected_serials)} dispositivos...\n")
        
        async def run_cmds():
            for serial in selected_serials:
                device = self.adb.get_device(serial)
                stdout, stderr, code = await device.shell(cmd_str)
                header = f"=== [{serial}] ==="
                self.txt_log.append(f"<font color='#818CF8'>{header}</font>")
                if code == 0:
                    self.txt_log.append(stdout if stdout.strip() else "(Sin salida de texto)")
                else:
                    self.txt_log.append(f"<font color='#EF4444'>ERROR (code {code}): {stderr or stdout}</font>")
                self.txt_log.append("")
        
        asyncio.create_task(run_cmds())


class AppManagerDialog(QDialog):
    """Dialog to list, launch, stop and uninstall applications on a specific device."""
    def __init__(self, device_serial, adb_client, parent=None):
        super().__init__(parent)
        self.device_serial = device_serial
        self.adb = adb_client
        self.setWindowTitle(f"Administrador de Apps: {device_serial}")
        self.setMinimumSize(400, 450)
        self.setStyleSheet("background-color: #0B0F19; color: #F3F4F6; font-family: 'Segoe UI', sans-serif;")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)
        
        self.lbl_status = QLabel("<b>Cargando aplicaciones instaladas...</b>", self)
        layout.addWidget(self.lbl_status)
        
        self.list_apps = QListWidget(self)
        self.list_apps.setStyleSheet("""
            QListWidget {
                background-color: #111827;
                border: 1px solid #1F2937;
                border-radius: 6px;
                color: #E5E7EB;
                padding: 4px;
                font-size: 11px;
            }
            QListWidget::item {
                padding: 6px;
                border-bottom: 1px solid #1F2937;
            }
            QListWidget::item:selected {
                background-color: #4F46E5;
                color: white;
            }
        """)
        layout.addWidget(self.list_apps)
        
        btn_layout = QHBoxLayout()
        self.btn_run = QPushButton("▶️ Abrir", self)
        self.btn_run.setStyleSheet("""
            QPushButton { background-color: #059669; color: white; border: none; border-radius: 6px; padding: 6px 12px; font-weight: bold; }
            QPushButton:hover { background-color: #047857; }
        """)
        self.btn_run.clicked.connect(self._on_run_clicked)
        btn_layout.addWidget(self.btn_run)
        
        self.btn_stop = QPushButton("⏹️ Detener", self)
        self.btn_stop.setStyleSheet("""
            QPushButton { background-color: #D97706; color: white; border: none; border-radius: 6px; padding: 6px 12px; font-weight: bold; }
            QPushButton:hover { background-color: #B45309; }
        """)
        self.btn_stop.clicked.connect(self._on_stop_clicked)
        btn_layout.addWidget(self.btn_stop)
        
        self.btn_uninstall = QPushButton("🗑️ Desinstalar", self)
        self.btn_uninstall.setStyleSheet("""
            QPushButton { background-color: #DC2626; color: white; border: none; border-radius: 6px; padding: 6px 12px; font-weight: bold; }
            QPushButton:hover { background-color: #B91C1C; }
        """)
        self.btn_uninstall.clicked.connect(self._on_uninstall_clicked)
        btn_layout.addWidget(self.btn_uninstall)
        
        self.btn_refresh = QPushButton("🔄 Refrescar", self)
        self.btn_refresh.setStyleSheet("""
            QPushButton { background-color: #4B5563; color: white; border: none; border-radius: 6px; padding: 6px 12px; font-weight: bold; }
            QPushButton:hover { background-color: #374151; }
        """)
        self.btn_refresh.clicked.connect(self.load_apps)
        btn_layout.addWidget(self.btn_refresh)
        
        layout.addLayout(btn_layout)
        
        self.load_apps()
        
    def load_apps(self):
        self.list_apps.clear()
        self.lbl_status.setText("Cargando aplicaciones...")
        
        async def run_load():
            device = self.adb.get_device(self.device_serial)
            stdout, _, code = await device.shell("pm list packages -3")
            if code == 0 and stdout:
                packages = []
                for line in stdout.splitlines():
                    if line.startswith("package:"):
                        packages.append(line.replace("package:", "").strip())
                packages.sort()
                for pkg in packages:
                    self.list_apps.addItem(pkg)
                self.lbl_status.setText(f"<b>Aplicaciones de terceros ({len(packages)}):</b>")
            else:
                self.lbl_status.setText("<b>No se encontraron aplicaciones instaladas.</b>")
        
        asyncio.create_task(run_load())
        
    def _on_run_clicked(self):
        selected = self.list_apps.currentItem()
        if not selected:
            return
        pkg = selected.text()
        async def run_app():
            device = self.adb.get_device(self.device_serial)
            await device.start_app(pkg)
            QMessageBox.information(self, "Ejecutar App", f"Comando de inicio enviado para {pkg}.")
        asyncio.create_task(run_app())
        
    def _on_stop_clicked(self):
        selected = self.list_apps.currentItem()
        if not selected:
            return
        pkg = selected.text()
        async def stop_app():
            device = self.adb.get_device(self.device_serial)
            await device.stop_app(pkg)
            QMessageBox.information(self, "Detener App", f"Se envió señal de detención forzada para {pkg}.")
        asyncio.create_task(stop_app())
        
    def _on_uninstall_clicked(self):
        selected = self.list_apps.currentItem()
        if not selected:
            return
        pkg = selected.text()
        confirm = QMessageBox.question(self, "Confirmar Desinstalación", f"¿Estás seguro de que deseas desinstalar la aplicación {pkg} del celular?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if confirm == QMessageBox.StandardButton.Yes:
            async def uninstall_app():
                device = self.adb.get_device(self.device_serial)
                stdout, stderr, code = await device.shell(f"pm uninstall {pkg}")
                if code == 0 or "success" in stdout.lower():
                    QMessageBox.information(self, "Desinstalación Exitosa", f"Se desinstaló {pkg} con éxito.")
                    self.load_apps()
                else:
                    QMessageBox.critical(self, "Error", f"No se pudo desinstalar {pkg}: {stderr or stdout}")
            asyncio.create_task(uninstall_app())
