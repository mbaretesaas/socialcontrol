import structlog
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QGroupBox, QLineEdit, QPlainTextEdit
)
from PyQt6.QtCore import QTimer

logger = structlog.get_logger(__name__)


def get_available_com_ports() -> list:
    """Helper to detect active serial COM ports on Windows."""
    ports = []
    try:
        import serial.tools.list_ports
        for p in serial.tools.list_ports.comports():
            ports.append(p.device)
    except Exception as e:
        logger.warn("serial_list_ports_unavailable", err=str(e))
        # Fallback list for simulation / testing
        ports = []
    return ports


class BoxControllerWidget(QWidget):
    """GUI Controller for Physical Phone Farm Boxes (GenFarmer Box Controller replica).
    Controls hardware via Serial COM ports: Fan speeds, Power cycling, and USB/OTG mode switching.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.serial_obj = None
        self.connected_com = None
        
        self._init_ui()
        self.refresh_ports()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 12, 12, 12)
        main_layout.setSpacing(12)

        # Header Title
        lbl_header = QLabel("<h2>📦 GenFarmer Box Controller — Gestión de Hardware Phone Farm</h2>")
        lbl_header.setStyleSheet("color: #F8FAFC;")
        main_layout.addWidget(lbl_header)

        # 1. Connection Section Frame
        conn_group = QGroupBox("1. Administración de Conexión Serie (COM)", self)
        conn_group.setStyleSheet("""
            QGroupBox {
                background-color: #111827;
                color: #F3F4F6;
                font-weight: bold;
                border: 1px solid #374151;
                border-radius: 6px;
                margin-top: 6px;
                padding: 12px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """)
        conn_layout = QHBoxLayout(conn_group)

        conn_layout.addWidget(QLabel("Puerto COM:"))
        self.combo_ports = QComboBox(conn_group)
        self.combo_ports.setMinimumWidth(150)
        self.combo_ports.setStyleSheet("background-color: #1F2937; color: white; padding: 4px;")
        conn_layout.addWidget(self.combo_ports)

        self.btn_refresh_ports = QPushButton("🔄 Buscar Puertos", conn_group)
        self.btn_refresh_ports.setStyleSheet("background-color: #374151; color: white; padding: 6px 12px;")
        self.btn_refresh_ports.clicked.connect(self.refresh_ports)
        conn_layout.addWidget(self.btn_refresh_ports)

        conn_layout.addWidget(QLabel("Baudios:"))
        self.combo_baud = QComboBox(conn_group)
        self.combo_baud.addItems(["115200", "9600", "19200", "38400", "57600"])
        self.combo_baud.setStyleSheet("background-color: #1F2937; color: white; padding: 4px;")
        conn_layout.addWidget(self.combo_baud)

        self.btn_connect = QPushButton("🔌 Conectar al Box", conn_group)
        self.btn_connect.setStyleSheet("background-color: #10B981; color: white; font-weight: bold; padding: 6px 16px;")
        self.btn_connect.clicked.connect(self.toggle_connection)
        conn_layout.addWidget(self.btn_connect)

        self.lbl_status = QLabel("Estado: <b>Desconectado</b>")
        self.lbl_status.setStyleSheet("color: #EF4444; font-size: 13px;")
        conn_layout.addWidget(self.lbl_status)

        conn_layout.addStretch()
        main_layout.addWidget(conn_group)

        # 2. Box Device Config Section
        config_group = QGroupBox("2. Configuración del Box Hardware", self)
        config_group.setStyleSheet(conn_group.styleSheet())
        config_layout = QHBoxLayout(config_group)

        config_layout.addWidget(QLabel("Nombre del Dispositivo:"))
        self.txt_box_name = QLineEdit("Box 01", config_group)
        self.txt_box_name.setStyleSheet("background-color: #1F2937; color: white; padding: 4px;")
        config_layout.addWidget(self.txt_box_name)

        config_layout.addWidget(QLabel("Velocidad Ventiladores:"))
        self.combo_fans = QComboBox(config_group)
        self.combo_fans.addItems(["Baja (Silencioso - L)", "Media (M)", "Alta (Refrigeración - H)"])
        self.combo_fans.setStyleSheet("background-color: #1F2937; color: white; padding: 4px;")
        config_layout.addWidget(self.combo_fans)

        config_layout.addWidget(QLabel("Modo Predeterminado:"))
        self.combo_default_mode = QComboBox(config_group)
        self.combo_default_mode.addItems(["Modo USB Cable", "Modo OTG / LAN Inalámbrico"])
        self.combo_default_mode.setStyleSheet("background-color: #1F2937; color: white; padding: 4px;")
        config_layout.addWidget(self.combo_default_mode)

        self.btn_apply_config = QPushButton("💾 Aplicar Ajustes", config_group)
        self.btn_apply_config.setStyleSheet("background-color: #2563EB; color: white; font-weight: bold; padding: 6px 12px;")
        self.btn_apply_config.clicked.connect(self.apply_box_config)
        config_layout.addWidget(self.btn_apply_config)

        main_layout.addWidget(config_group)

        # 3. Global Control Panel Actions
        ctrl_group = QGroupBox("3. Panel de Control y Modos Globales", self)
        ctrl_group.setStyleSheet(conn_group.styleSheet())
        ctrl_layout = QVBoxLayout(ctrl_group)
        ctrl_layout.setSpacing(10)

        row1 = QHBoxLayout()
        self.btn_power_on_all = QPushButton("⚡ Encender Todos los Teléfonos", ctrl_group)
        self.btn_power_on_all.setStyleSheet("background-color: #059669; color: white; font-weight: bold; padding: 10px; font-size: 13px;")
        self.btn_power_on_all.clicked.connect(lambda: self.send_box_cmd("AT+POWER=1"))
        row1.addWidget(self.btn_power_on_all)

        self.btn_power_off_all = QPushButton("🔌 Apagar Todos los Teléfonos", ctrl_group)
        self.btn_power_off_all.setStyleSheet("background-color: #DC2626; color: white; font-weight: bold; padding: 10px; font-size: 13px;")
        self.btn_power_off_all.clicked.connect(lambda: self.send_box_cmd("AT+POWER=0"))
        row1.addWidget(self.btn_power_off_all)

        ctrl_layout.addLayout(row1)

        row2 = QHBoxLayout()
        self.btn_mode_usb = QPushButton("🔗 Cambiar Todo a Modo USB Directo", ctrl_group)
        self.btn_mode_usb.setStyleSheet("background-color: #4F46E5; color: white; font-weight: bold; padding: 10px; font-size: 13px;")
        self.btn_mode_usb.clicked.connect(lambda: self.send_box_cmd("AT+MODE=USB"))
        row2.addWidget(self.btn_mode_usb)

        self.btn_mode_otg = QPushButton("🌐 Cambiar Todo a Modo OTG / LAN", ctrl_group)
        self.btn_mode_otg.setStyleSheet("background-color: #7C3AED; color: white; font-weight: bold; padding: 10px; font-size: 13px;")
        self.btn_mode_otg.clicked.connect(lambda: self.send_box_cmd("AT+MODE=OTG"))
        row2.addWidget(self.btn_mode_otg)

        ctrl_layout.addLayout(row2)

        main_layout.addWidget(ctrl_group)

        # 4. Consola serie: comandos personalizados + respuestas del box
        console_group = QGroupBox("4. Consola Serie (comandos personalizados)", self)
        console_group.setStyleSheet(conn_group.styleSheet())
        console_layout = QVBoxLayout(console_group)
        hint = QLabel("El protocolo del box depende del fabricante: los comandos AT+… de los botones son "
                      "plantillas. Verifica los comandos reales con el proveedor y envíalos desde aquí.")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #94A3B8; font-weight: normal;")
        console_layout.addWidget(hint)
        cmd_row = QHBoxLayout()
        self.txt_custom_cmd = QLineEdit(console_group)
        self.txt_custom_cmd.setPlaceholderText("Comando (se envía terminado en CR+LF)")
        self.txt_custom_cmd.setStyleSheet("background-color: #1F2937; color: white; padding: 4px;")
        self.txt_custom_cmd.returnPressed.connect(self._send_custom)
        cmd_row.addWidget(self.txt_custom_cmd)
        btn_send = QPushButton("📤 Enviar", console_group)
        btn_send.clicked.connect(self._send_custom)
        cmd_row.addWidget(btn_send)
        console_layout.addLayout(cmd_row)
        self.txt_console = QPlainTextEdit(console_group)
        self.txt_console.setReadOnly(True)
        self.txt_console.setMaximumBlockCount(500)
        self.txt_console.setStyleSheet("background-color: #0B0F19; color: #A7F3D0; font-family: Consolas;")
        console_layout.addWidget(self.txt_console)
        main_layout.addWidget(console_group, 1)

        self.read_timer = QTimer(self)
        self.read_timer.timeout.connect(self._poll_serial)

    def refresh_ports(self):
        self.combo_ports.clear()
        ports = get_available_com_ports()
        for p in ports:
            self.combo_ports.addItem(p)

    def _log(self, text: str):
        if hasattr(self, "txt_console"):
            self.txt_console.appendPlainText(text)

    def _set_status(self, text: str, ok: bool):
        self.lbl_status.setText(f"Estado: <b>{text}</b>")
        self.lbl_status.setStyleSheet(f"color: {'#10B981' if ok else '#EF4444'}; font-size: 13px;")

    def toggle_connection(self):
        if self.connected_com:
            self.read_timer.stop()
            try:
                if self.serial_obj and self.serial_obj.is_open:
                    self.serial_obj.close()
            except Exception as e:
                logger.warn("serial_close_failed", err=str(e))
            self.serial_obj = None
            self.connected_com = None
            self.btn_connect.setText("🔌 Conectar al Box")
            self.btn_connect.setStyleSheet("background-color: #10B981; color: white; font-weight: bold; padding: 6px 16px;")
            self._set_status("Desconectado", False)
            self._log("— desconectado —")
            return

        port = self.combo_ports.currentText()
        if not port:
            self._set_status("Selecciona un puerto COM válido", False)
            return
        try:
            import serial
            self.serial_obj = serial.Serial(port, int(self.combo_baud.currentText()), timeout=0.2, write_timeout=1)
        except Exception as e:
            self.serial_obj = None
            self._set_status(f"Error abriendo {port}: {e}", False)
            self._log(f"❌ No se pudo abrir {port}: {e}")
            logger.error("serial_open_failed", port=port, err=str(e))
            return

        self.connected_com = port
        self.btn_connect.setText("❌ Desconectar")
        self.btn_connect.setStyleSheet("background-color: #DC2626; color: white; font-weight: bold; padding: 6px 16px;")
        self._set_status(f"Conectado a {port} @ {self.combo_baud.currentText()}", True)
        self._log(f"✅ Conectado a {port}")
        self.read_timer.start(300)

    def _poll_serial(self):
        try:
            if self.serial_obj and self.serial_obj.is_open and self.serial_obj.in_waiting:
                data = self.serial_obj.read(self.serial_obj.in_waiting)
                self._log("⬅ " + data.decode("utf-8", errors="replace").strip())
        except Exception as e:
            self._log(f"❌ Error leyendo el puerto: {e}")
            self.read_timer.stop()

    def _send_custom(self):
        cmd = self.txt_custom_cmd.text().strip()
        if cmd:
            self.send_box_cmd(cmd)
            self.txt_custom_cmd.clear()

    def apply_box_config(self):
        if not self.connected_com:
            self._set_status("Conéctate al puerto COM primero", False)
            return

        name = self.txt_box_name.text()
        fan_speed = ("L", "M", "H")[max(0, self.combo_fans.currentIndex())]
        mode = "USB" if "USB" in self.combo_default_mode.currentText() else "OTG"

        cmd = f"AT+SETNAME={name};AT+FAN={fan_speed};AT+DEFAULT={mode}"
        if self.send_box_cmd(cmd):
            self._set_status(f"Ajustes enviados a '{name}' (ventilador {fan_speed}, modo {mode})", True)

    def send_box_cmd(self, command: str) -> bool:
        if not self.connected_com or not self.serial_obj:
            self._set_status("Conéctate al puerto COM primero", False)
            return False
        try:
            self.serial_obj.write((command + "\r\n").encode())
            self._log("➡ " + command)
            logger.info("sent_box_command", port=self.connected_com, cmd=command)
            return True
        except Exception as e:
            self._log(f"❌ Error enviando: {e}")
            logger.error("failed_send_box_cmd", err=str(e))
            return False
