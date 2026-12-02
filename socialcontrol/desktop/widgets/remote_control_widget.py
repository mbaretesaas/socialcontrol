"""Panel de escritorio para el servidor de control remoto de la granja (estado, URLs, API key, puesta en marcha)."""
from __future__ import annotations

import asyncio
import webbrowser

import structlog
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (QApplication, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                             QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

logger = structlog.get_logger(__name__)


class RemoteControlWidget(QWidget):
    def __init__(self, adb_client, remote_server=None, parent=None):
        super().__init__(parent)
        self.adb = adb_client
        self.server = remote_server
        self._init_ui()
        self._refresh_status()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._refresh_status)
        self.timer.start(5000)

    # ── UI ──────────────────────────────────────────────────────────────────
    def _init_ui(self):
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        title = QLabel("<h2>🌐 Control Remoto de la Granja</h2>"
                       "<span style='color:#94A3B8'>Controla los dispositivos desde el navegador, en este PC, "
                       "en la red local o por internet a través de Tailscale.</span>")
        title.setWordWrap(True)
        lay.addWidget(title)

        g_srv = QGroupBox("Servidor")
        v = QVBoxLayout(g_srv)
        self.lbl_status = QLabel()
        v.addWidget(self.lbl_status)
        self.lbl_urls = QLabel()
        self.lbl_urls.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.lbl_urls.setOpenExternalLinks(True)
        v.addWidget(self.lbl_urls)
        row = QHBoxLayout()
        self.btn_start = QPushButton("▶ Iniciar servidor")
        self.btn_start.clicked.connect(self._start_server)
        self.btn_open = QPushButton("🖥 Abrir panel web")
        self.btn_open.clicked.connect(self._open_dashboard)
        row.addWidget(self.btn_start)
        row.addWidget(self.btn_open)
        row.addStretch()
        v.addLayout(row)
        lay.addWidget(g_srv)

        g_key = QGroupBox("API key (necesaria para entrar al panel web)")
        h = QHBoxLayout(g_key)
        self.txt_key = QLineEdit()
        self.txt_key.setReadOnly(True)
        self.txt_key.setEchoMode(QLineEdit.EchoMode.Password)
        btn_show = QPushButton("👁")
        btn_show.setCheckable(True)
        btn_show.toggled.connect(lambda on: self.txt_key.setEchoMode(
            QLineEdit.EchoMode.Normal if on else QLineEdit.EchoMode.Password))
        btn_copy = QPushButton("📋 Copiar")
        btn_copy.clicked.connect(lambda: QApplication.clipboard().setText(self.txt_key.text()))
        btn_rot = QPushButton("♻ Regenerar")
        btn_rot.clicked.connect(self._rotate_key)
        for w in (self.txt_key, btn_show, btn_copy, btn_rot):
            h.addWidget(w)
        lay.addWidget(g_key)

        g_farm = QGroupBox("Puesta en marcha de la granja (USB + RJ45)")
        v2 = QVBoxLayout(g_farm)
        row2 = QHBoxLayout()
        for text, fn in (("📋 Inventario", self._inventory), ("USB → LAN (tcpip 5555)", self._bringup),
                         ("🔁 Reconectar guardados", self._reconnect), ("🔎 Escanear LAN", self._scan)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row2.addWidget(b)
        row2.addStretch()
        v2.addLayout(row2)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)
        v2.addWidget(self.log)
        lay.addWidget(g_farm, 1)

        help_lbl = QLabel(
            "<b>Acceso por internet:</b> instala Tailscale en el equipo remoto con la misma cuenta y abre la URL "
            "<i>Tailscale</i> de arriba. No abras puertos en el router. "
            "<b>RJ45:</b> la red del box necesita DHCP (conecta el uplink del box al router) para que los "
            "teléfonos tengan IP; luego usa «USB → LAN».")
        help_lbl.setWordWrap(True)
        help_lbl.setStyleSheet("color:#94A3B8")
        lay.addWidget(help_lbl)

    # ── Servidor ────────────────────────────────────────────────────────────
    def _running(self) -> bool:
        return bool(self.server and self.server.is_alive() and not self.server.error)

    def _refresh_status(self):
        from socialcontrol.farm.agent_api.server import access_urls
        if self._running():
            self.lbl_status.setText(f"<b style='color:#22C55E'>● En ejecución</b> — puerto {self.server.port}")
            urls = access_urls(self.server.port)
            self.lbl_urls.setText("<br>".join(
                f"<a style='color:#60A5FA' href='{u.split()[0]}'>{u.split()[0]}</a> {' '.join(u.split()[1:])}" for u in urls))
            self.txt_key.setText(self.server.api_key)
            self.btn_start.setEnabled(False)
            self.btn_open.setEnabled(True)
        else:
            err = self.server.error if self.server and self.server.error else "detenido"
            self.lbl_status.setText(f"<b style='color:#EF4444'>● {err}</b>")
            self.lbl_urls.setText("")
            self.btn_start.setEnabled(True)
            self.btn_open.setEnabled(False)

    def _start_server(self):
        from socialcontrol.farm.agent_api.server import RemoteServerThread
        try:
            self.server = RemoteServerThread()
            self.server.start()
        except Exception as e:  # noqa: BLE001
            QMessageBox.critical(self, "Servidor remoto", str(e))
        QTimer.singleShot(1200, self._refresh_status)

    def _open_dashboard(self):
        if self._running():
            webbrowser.open(f"http://127.0.0.1:{self.server.port}/")

    def _rotate_key(self):
        if QMessageBox.question(self, "Regenerar API key",
                                "Los navegadores conectados tendrán que usar la nueva clave. ¿Continuar?") \
                != QMessageBox.StandardButton.Yes:
            return
        from socialcontrol.farm.agent_api.security import rotate_api_key
        key = rotate_api_key()
        if self.server:
            self.server.app.state.api_key = key
        self.txt_key.setText(key)

    # ── Granja ──────────────────────────────────────────────────────────────
    def _farm(self):
        from socialcontrol.farm.farm_manager import FarmManager
        return FarmManager(self.adb)

    def _run(self, label: str, coro_factory):
        self.log.appendPlainText(f"⏳ {label}…")

        async def runner():
            try:
                result = await coro_factory()
                self.log.appendPlainText(f"✅ {label}:\n{result}")
            except Exception as e:  # noqa: BLE001
                self.log.appendPlainText(f"❌ {label}: {e}")

        try:
            asyncio.get_event_loop().create_task(runner())
        except RuntimeError as e:
            self.log.appendPlainText(f"❌ sin event loop: {e}")

    def _inventory(self):
        async def go():
            devs = await self._farm().list_devices(enrich=True)
            lines = [f"{d.serial:<24} {d.state:<13} {d.transport:<4} {d.model:<18} "
                     f"bat={d.battery if d.battery is not None else '?':<4} ip={d.lan_ip or '-'} {d.alias}" for d in devs]
            online = sum(1 for d in devs if d.state == "device")
            return f"{online} en línea / {len(devs)} detectados\n" + "\n".join(lines)
        self._run("Inventario", go)

    def _bringup(self):
        async def go():
            res = await self._farm().bring_up_usb_to_lan()
            return "\n".join(f"{r['serial']}: {'OK ' + r.get('lan_ip', '') if r['ok'] else r.get('error')}" for r in res) or "No hay dispositivos USB en línea"
        self._run("USB → LAN", go)

    def _reconnect(self):
        async def go():
            res = await self._farm().reconnect_known()
            return "\n".join(f"{r['lan_ip']}: {'OK' if r['ok'] else 'falló'}" for r in res) or "Nada que reconectar"
        self._run("Reconectar", go)

    def _scan(self):
        async def go():
            res = await self._farm().scan_and_connect()
            return f"{len(res)} conectados: {', '.join(res)}" if res else "No se encontraron dispositivos con ADB TCP"
        self._run("Escaneo LAN", go)
