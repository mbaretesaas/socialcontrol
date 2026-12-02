import asyncio
import json
import time
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QFrame, QSplitter, QTableWidget, QTableWidgetItem,
    QHeaderView, QTextEdit, QMessageBox, QTabWidget, QListWidget, QListWidgetItem
)
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtCore import Qt, QThread, pyqtSignal

from socialcontrol.core.orchestrator.flow_engine import FlowEngine, FlowDefinition, FlowStep, FlowExecutionResult

import structlog
logger = structlog.get_logger(__name__)


class FlowExecutionWorker(QThread):
    """Background thread worker to execute No-Code flows asynchronously without freezing the PyQt GUI event loop."""
    finished = pyqtSignal(object)  # Emits FlowExecutionResult

    def __init__(self, engine, flow, device_serial: str, context_vars=None):
        super().__init__()
        self.engine = engine
        self.flow = flow
        self.device_serial = device_serial
        self.context_vars = context_vars

    def run(self):
        try:
            res = self.engine.execute_flow(self.flow, self.device_serial, self.context_vars)
            self.finished.emit(res)
        except Exception as e:
            res = FlowExecutionResult(
                execution_id="err",
                flow_id=self.flow.flow_id,
                flow_name=self.flow.name,
                device_serial=self.device_serial,
                status="FAILED",
                started_at=time.strftime("%Y-%m-%d %H:%M:%S"),
                error_message=str(e)
            )
            self.finished.emit(res)


class FlowManagerWidget(QWidget):
    """GUI Widget to manage No-Code Automation Flows and monitor Execution Runs (inspired by GenFarmer Automation & Runs)."""

    def __init__(self, adb_client, parent=None):
        super().__init__(parent)
        self.adb = adb_client
        self.engine = FlowEngine(self.adb)
        self.exec_worker = None

        self._init_ui()
        self.refresh_flows()
        self.refresh_devices()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(8)

        # Tab Widget: "Mis Automatizaciones (Flows)" and "Historial de Ejecuciones (Runs)"
        self.tabs = QTabWidget(self)
        self.tabs.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #374151;
                background-color: #0B0F19;
                border-radius: 6px;
            }
            QTabBar::tab {
                background-color: #1F2937;
                color: #9CA3AF;
                padding: 8px 16px;
                margin-right: 4px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                font-weight: bold;
            }
            QTabBar::tab:selected {
                background-color: #374151;
                color: #F3F4F6;
                border-bottom: 2px solid #6366F1;
            }
        """)

        # TAB 1: Library & Editor
        self.tab_library = QWidget()
        self._init_library_tab(self.tab_library)
        self.tabs.addTab(self.tab_library, "⚡ Mis Automatizaciones (No-Code Flows)")

        # TAB 2: Execution Runs Dashboard (GenFarmer Runs)
        self.tab_runs = QWidget()
        self._init_runs_tab(self.tab_runs)
        self.tabs.addTab(self.tab_runs, "📊 Historial de Ejecuciones (Runs)")

        main_layout.addWidget(self.tabs)

    def _init_library_tab(self, parent_widget):
        layout = QHBoxLayout(parent_widget)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        splitter = QSplitter(Qt.Orientation.Horizontal, parent_widget)

        # Left Column: List of Flows
        left_frame = QFrame(splitter)
        left_frame.setStyleSheet("background-color: #111827; border-radius: 6px; border: 1px solid #374151;")
        left_layout = QVBoxLayout(left_frame)
        left_layout.setContentsMargins(8, 8, 8, 8)
        left_layout.setSpacing(6)

        left_layout.addWidget(QLabel("<b>Biblioteca de Flujos:</b>"))

        self.list_flows = QListWidget(left_frame)
        self.list_flows.setStyleSheet("""
            QListWidget {
                background-color: #1F2937;
                color: #F3F4F6;
                border: 1px solid #374151;
                border-radius: 4px;
            }
            QListWidget::item {
                padding: 8px;
                border-bottom: 1px solid #374151;
            }
            QListWidget::item:selected {
                background-color: #4F46E5;
                color: white;
            }
        """)
        self.list_flows.itemSelectionChanged.connect(self._on_flow_selected)
        left_layout.addWidget(self.list_flows)

        btn_row = QHBoxLayout()
        self.btn_new_flow = QPushButton("➕ Nuevo Flujo", left_frame)
        self.btn_new_flow.setStyleSheet("background-color: #10B981; color: white; font-weight: bold; padding: 6px;")
        self.btn_new_flow.clicked.connect(self.create_sample_flow)
        btn_row.addWidget(self.btn_new_flow)

        self.btn_refresh_flows = QPushButton("🔄 Recargar", left_frame)
        self.btn_refresh_flows.setStyleSheet("background-color: #374151; color: white; padding: 6px;")
        self.btn_refresh_flows.clicked.connect(self.refresh_flows)
        btn_row.addWidget(self.btn_refresh_flows)

        left_layout.addLayout(btn_row)
        splitter.addWidget(left_frame)

        # Right Column: Flow Editor & Execution Control
        right_frame = QFrame(splitter)
        right_frame.setStyleSheet("background-color: #111827; border-radius: 6px; border: 1px solid #374151;")
        right_layout = QVBoxLayout(right_frame)
        right_layout.setContentsMargins(12, 12, 12, 12)
        right_layout.setSpacing(8)

        # Top execution bar
        exec_bar = QFrame(right_frame)
        exec_bar.setStyleSheet("background-color: #1F2937; border-radius: 6px; padding: 6px;")
        exec_bar_layout = QHBoxLayout(exec_bar)
        exec_bar_layout.setContentsMargins(8, 4, 8, 4)

        exec_bar_layout.addWidget(QLabel("📱 <b>Dispositivo:</b>"))
        self.combo_devices = QComboBox(exec_bar)
        self.combo_devices.setMinimumWidth(160)
        self.combo_devices.setStyleSheet("background-color: #111827; color: white; padding: 4px;")
        exec_bar_layout.addWidget(self.combo_devices)

        self.btn_run_flow = QPushButton("🚀 EJECUTAR FLUJO", exec_bar)
        self.btn_run_flow.setStyleSheet("background-color: #6366F1; color: white; font-weight: bold; padding: 6px 16px; font-size: 13px;")
        self.btn_run_flow.clicked.connect(self.run_selected_flow)
        exec_bar_layout.addWidget(self.btn_run_flow)

        right_layout.addWidget(exec_bar)

        # Flow JSON Metadata Editor
        right_layout.addWidget(QLabel("<b>Definición del Flujo (JSON No-Code):</b>"))
        
        self.txt_json_editor = QTextEdit(right_frame)
        self.txt_json_editor.setFont(QFont("Consolas", 10))
        self.txt_json_editor.setStyleSheet("""
            QTextEdit {
                background-color: #0B0F19;
                color: #A7F3D0;
                border: 1px solid #374151;
                border-radius: 4px;
                padding: 8px;
            }
        """)
        right_layout.addWidget(self.txt_json_editor)

        btn_save_json = QPushButton("💾 Guardar Cambios de Flujo", right_frame)
        btn_save_json.setStyleSheet("background-color: #059669; color: white; font-weight: bold; padding: 8px;")
        btn_save_json.clicked.connect(self.save_edited_json)
        right_layout.addWidget(btn_save_json)

        splitter.addWidget(right_frame)
        splitter.setSizes([300, 700])
        layout.addWidget(splitter)

    def _init_runs_tab(self, parent_widget):
        layout = QVBoxLayout(parent_widget)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # Runs table
        self.table_runs = QTableWidget(0, 8, parent_widget)
        self.table_runs.setHorizontalHeaderLabels([
            "ID Ejecución", "Flujo", "Dispositivo", "Estado", "Inicio", "Fin", "Duración (s)", "Acciones"
        ])
        self.table_runs.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table_runs.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table_runs.setStyleSheet("""
            QTableWidget {
                background-color: #111827;
                color: #F3F4F6;
                gridline-color: #374151;
                border: 1px solid #374151;
                border-radius: 4px;
            }
            QHeaderView::section {
                background-color: #1F2937;
                color: #F3F4F6;
                font-weight: bold;
            }
        """)
        layout.addWidget(self.table_runs)

        # Log viewer area below runs
        layout.addWidget(QLabel("<b>Registro Detallado de Pasos (Logs):</b>"))
        self.txt_run_log = QTextEdit(parent_widget)
        self.txt_run_log.setReadOnly(True)
        self.txt_run_log.setFont(QFont("Consolas", 9))
        self.txt_run_log.setStyleSheet("background-color: #0B0F19; color: #D1D5DB; border: 1px solid #374151; padding: 6px;")
        layout.addWidget(self.txt_run_log)

    def refresh_devices(self):
        self.combo_devices.clear()
        try:
            devs = []
            if hasattr(self.adb, "get_devices_sync"):
                res = self.adb.get_devices_sync()
                if isinstance(res, list):
                    devs = res

            if not devs and hasattr(self.adb, "get_devices"):
                res = self.adb.get_devices()
                if isinstance(res, list):
                    devs = res
                elif asyncio.iscoroutine(res):
                    try:
                        devs = asyncio.run(res)
                    except Exception:
                        pass

            if not devs:
                self.combo_devices.addItem("Sin dispositivos conectados")
            else:
                for d in devs:
                    self.combo_devices.addItem(d)
        except Exception as e:
            logger.error("failed_get_devices_flow_mgr", err=str(e))
            self.combo_devices.addItem("Error al obtener dispositivos")

    def refresh_flows(self):
        self.list_flows.clear()
        flows = self.engine.list_flows()
        if not flows:
            # Create a default flow if empty
            self.create_sample_flow()
            flows = self.engine.list_flows()

        for f in flows:
            item = QListWidgetItem(f"⚡ {f.name} ({f.target_app})")
            item.setData(Qt.ItemDataRole.UserRole, f.flow_id)
            self.list_flows.addItem(item)

        if self.list_flows.count() > 0:
            self.list_flows.setCurrentRow(0)

    def _on_flow_selected(self):
        item = self.list_flows.currentItem()
        if not item:
            return
        flow_id = item.data(Qt.ItemDataRole.UserRole)
        flow = self.engine.load_flow(flow_id)
        if flow:
            self.txt_json_editor.setPlainText(json.dumps(flow.to_dict(), indent=2, ensure_ascii=False))

    def create_sample_flow(self):
        sample = FlowDefinition(
            flow_id="maintenance_sample",
            name="Mantenimiento de ejemplo",
            description="Vuelve a la pantalla de inicio y limpia la navegación",
            target_app="sistema",
            steps=[
                FlowStep("1", "KEYEVENT", target_value="3", description="Ir a Inicio"),
                FlowStep("2", "SLEEP", target_value="1.0", description="Pausa corta"),
                FlowStep("3", "KEYEVENT", target_value="4", description="Atrás"),
            ]
        )
        self.engine.save_flow(sample)
        self.refresh_flows()

    def save_edited_json(self):
        raw_text = self.txt_json_editor.toPlainText()
        try:
            data = json.loads(raw_text)
            flow = FlowDefinition.from_dict(data)
            self.engine.save_flow(flow)
            QMessageBox.information(self, "Flujo Guardado", f"Flujo '{flow.name}' guardado exitosamente.")
            self.refresh_flows()
        except Exception as e:
            QMessageBox.critical(self, "Error de Formato JSON", f"El JSON no es válido:\n{str(e)}")

    def run_selected_flow(self):
        device_serial = self.combo_devices.currentText()
        if not device_serial or "Sin" in device_serial or "Error" in device_serial:
            QMessageBox.warning(self, "Dispositivo No Seleccionado", "Selecciona un dispositivo válido.")
            return

        item = self.list_flows.currentItem()
        if not item:
            QMessageBox.warning(self, "Flujo No Seleccionado", "Selecciona un flujo para ejecutar.")
            return

        flow_id = item.data(Qt.ItemDataRole.UserRole)
        flow = self.engine.load_flow(flow_id)
        if not flow:
            return

        self.btn_run_flow.setEnabled(False)
        self.btn_run_flow.setText("⏳ Ejecutando Flujo...")

        self.exec_worker = FlowExecutionWorker(self.engine, flow, device_serial)
        self.exec_worker.finished.connect(lambda res: self._on_flow_execution_finished(res, flow))
        self.exec_worker.start()

    def _on_flow_execution_finished(self, res: FlowExecutionResult, flow):
        self.btn_run_flow.setEnabled(True)
        self.btn_run_flow.setText("🚀 EJECUTAR FLUJO")

        self._add_execution_to_runs_table(res)

        if res.status == "SUCCESS":
            QMessageBox.information(self, "Ejecución Completada", f"¡Flujo '{flow.name}' ejecutado con ÉXITO en {res.duration_s}s!")
        else:
            QMessageBox.warning(self, "Ejecución Fallida", f"El flujo falló:\n{res.error_message}")

        self.tabs.setCurrentIndex(1)  # Switch to Runs tab to see logs

    def _add_execution_to_runs_table(self, res: FlowExecutionResult):
        row_idx = self.table_runs.rowCount()
        self.table_runs.insertRow(row_idx)

        item_id = QTableWidgetItem(res.execution_id)
        item_flow = QTableWidgetItem(res.flow_name)
        item_dev = QTableWidgetItem(res.device_serial)
        item_status = QTableWidgetItem(res.status)
        item_start = QTableWidgetItem(res.started_at)
        item_end = QTableWidgetItem(res.finished_at)
        item_dur = QTableWidgetItem(str(res.duration_s))

        if res.status == "SUCCESS":
            item_status.setForeground(QColor("#10B981"))  # Green
        else:
            item_status.setForeground(QColor("#EF4444"))  # Red

        self.table_runs.setItem(row_idx, 0, item_id)
        self.table_runs.setItem(row_idx, 1, item_flow)
        self.table_runs.setItem(row_idx, 2, item_dev)
        self.table_runs.setItem(row_idx, 3, item_status)
        self.table_runs.setItem(row_idx, 4, item_start)
        self.table_runs.setItem(row_idx, 5, item_end)
        self.table_runs.setItem(row_idx, 6, item_dur)

        # Show logs when selecting row
        self.table_runs.cellClicked.connect(lambda r, c: self._show_run_logs(res))
        self._show_run_logs(res)

    def _show_run_logs(self, res: FlowExecutionResult):
        log_text = "\n".join(res.logs)
        self.txt_run_log.setPlainText(log_text)
