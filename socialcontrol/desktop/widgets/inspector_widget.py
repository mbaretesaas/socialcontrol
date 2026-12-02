import inspect
import os
import xml.etree.ElementTree as ET
import json
import structlog
from typing import Optional, List

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QFrame, QSplitter, QTableWidget, QTableWidgetItem,
    QHeaderView, QCheckBox, QLineEdit, QScrollArea, QMessageBox, QApplication, QTabWidget, QListWidget, QInputDialog,
    QTreeWidget, QTreeWidgetItem, QTreeWidgetItemIterator
)
from PyQt6.QtGui import QPixmap, QPainter, QPen, QColor, QFont, QCursor, QLinearGradient, QKeyEvent
from PyQt6.QtCore import Qt, QRect, QPoint, pyqtSignal, QSize, QTimer, QThread

from socialcontrol.farm.hierarchy_parser import parse_uiautomator_xml, UIElementNode, UIHierarchyParser
from socialcontrol.core.orchestrator.flow_engine import FlowStep, FlowDefinition, FlowEngine

logger = structlog.get_logger(__name__)


def create_boolean_pill(val: bool) -> QWidget:
    """Renders sleek dark green/red pill badges for boolean XML element flags."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(4, 2, 4, 2)
    lay.setSpacing(0)
    lbl = QLabel(" true " if val else " false ")
    if val:
        lbl.setStyleSheet("background-color: #064E3B; color: #34D399; font-weight: bold; border-radius: 4px; padding: 2px 8px; font-size: 11px;")
    else:
        lbl.setStyleSheet("background-color: #451A03; color: #F87171; font-weight: bold; border-radius: 4px; padding: 2px 8px; font-size: 11px;")
    lay.addWidget(lbl)
    lay.addStretch()
    return w


def create_mouse_pos_widget(x: int, y: int, on_click_callback) -> QWidget:
    """Renders the exact GenFarmer Gen3 '# mouse pos' row with inline '🪄 Click' action button."""
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(4, 2, 4, 2)
    lay.setSpacing(10)
    lbl = QLabel(f"x: {x} y: {y}")
    lbl.setStyleSheet("color: #F8FAFC; font-weight: bold; font-size: 11px;")
    lay.addWidget(lbl)

    btn = QPushButton("🪄 Click")
    btn.setStyleSheet("""
        QPushButton {
            background-color: #1E1B4B;
            color: #818CF8;
            border: 1px solid #4338CA;
            border-radius: 4px;
            padding: 2px 12px;
            font-weight: bold;
            font-size: 11px;
        }
        QPushButton:hover {
            background-color: #312E81;
            color: #A5B4FC;
        }
    """)
    btn.clicked.connect(on_click_callback)
    lay.addWidget(btn)
    lay.addStretch()
    return w


class InspectorCaptureWorker(QThread):
    """Two-phase thread-safe background worker:
    Phase 1: Emits screenshot_captured(pixmap) INSTANTLY (~180ms).
    Phase 2: Dumps XML UI hierarchy in background with strict 1.5s timeout and emits raw_xml and parsed elements.
    """
    screenshot_captured = pyqtSignal(object)  # Emits QPixmap instantly in ~180ms
    hierarchy_parsed = pyqtSignal(list, str, str)  # Emits (elements_list, raw_xml, error_message)

    def __init__(self, adb_client, device_serial: str, skip_xml: bool = False):
        super().__init__()
        self.adb = adb_client
        self.device_serial = device_serial
        self.skip_xml = skip_xml

    def run(self):
        try:
            # PHASE 1: Ultra-Fast RAM screenshot streaming (~180ms)
            pixmap = QPixmap()
            if hasattr(self.adb, "take_screenshot_bytes_sync"):
                raw_bytes = self.adb.take_screenshot_bytes_sync(self.device_serial)
                if raw_bytes:
                    pixmap.loadFromData(raw_bytes, "PNG")

            if pixmap.isNull():
                temp_png = os.path.abspath(f"inspector_{self.device_serial}.png")
                self.adb.take_screenshot(self.device_serial, temp_png)
                pixmap = QPixmap(temp_png)

            # Emit screenshot instantly to GUI!
            if not pixmap.isNull():
                self.screenshot_captured.emit(pixmap)

            if self.skip_xml:
                self.hierarchy_parsed.emit([], "", "")
                return

            # PHASE 2: Dump XML UI Hierarchy with strict 1.5s timeout guard
            temp_xml = os.path.abspath(f"inspector_{self.device_serial}.xml")
            elements = []
            raw_xml = ""
            try:
                import subprocess
                cmd1 = [self.adb.adb_path, "-s", self.device_serial, "shell", "uiautomator", "dump", "/sdcard/window_dump.xml"]
                subprocess.run(cmd1, capture_output=True, timeout=1.5)
                cmd2 = [self.adb.adb_path, "-s", self.device_serial, "pull", "/sdcard/window_dump.xml", temp_xml]
                subprocess.run(cmd2, capture_output=True, timeout=1.5)

                if not os.path.exists(temp_xml) or os.path.getsize(temp_xml) == 0:
                    cmd3 = [self.adb.adb_path, "-s", self.device_serial, "shell", "uiautomator", "dump", "/data/local/tmp/flow_dump.xml"]
                    subprocess.run(cmd3, capture_output=True, timeout=1.5)
                    cmd4 = [self.adb.adb_path, "-s", self.device_serial, "pull", "/data/local/tmp/flow_dump.xml", temp_xml]
                    subprocess.run(cmd4, capture_output=True, timeout=1.5)

                if os.path.exists(temp_xml) and os.path.getsize(temp_xml) > 0:
                    with open(temp_xml, "r", encoding="utf-8", errors="ignore") as f:
                        raw_xml = f.read()
                    elements = parse_uiautomator_xml(raw_xml)
            except Exception as xml_err:
                logger.warning("inspector_xml_dump_timeout_or_err", err=str(xml_err))

            self.hierarchy_parsed.emit(elements, raw_xml, "")
        except Exception as e:
            self.hierarchy_parsed.emit([], "", str(e))


class InspectorActionWorker(QThread):
    """Background worker thread to execute taps, text typing, or keyevents on the physical device
    asynchronously without blocking the main UI thread.
    """
    finished = pyqtSignal(str)

    def __init__(self, action_type: str, adb_client, device_serial: str, *args):
        super().__init__()
        self.action_type = action_type
        self.adb = adb_client
        self.device_serial = device_serial
        self.args = args

    def run(self):
        try:
            if self.action_type == "CLICK":
                x, y = self.args
                self.adb.click(self.device_serial, x, y)
            elif self.action_type == "TYPE":
                text = self.args[0]
                self.adb.type_text(self.device_serial, text)
            elif self.action_type == "KEY":
                keycode = self.args[0]
                self.adb.send_keyevent(self.device_serial, keycode)
            elif self.action_type == "SWIPE":
                x1, y1, x2, y2 = self.args
                cmd = f"shell input swipe {x1} {y1} {x2} {y2} 300"
                self.adb.execute_command(self.device_serial, cmd)
            self.finished.emit("")
        except Exception as e:
            self.finished.emit(str(e))


class InteractiveScreenLabel(QWidget):
    """GenFarmer Pro GUI Canvas displaying Android screenshot inside smartphone mockup,
    rendering dashed bounding boxes, cursor crosshair indicators, and live touch interactivity.
    """
    element_selected = pyqtSignal(object)  # Emits UIElementNode
    coordinates_clicked = pyqtSignal(int, int)  # Emits x, y in physical coords
    text_typed = pyqtSignal(str)  # Emits text typed on physical keyboard
    key_pressed = pyqtSignal(int)  # Emits Android Keycode

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pixmap_data = None
        self.elements: List[UIElementNode] = []
        self.selected_element: Optional[UIElementNode] = None
        self.hovered_element: Optional[UIElementNode] = None
        self.click_point: Optional[QPoint] = None  # Position of cursor indicator
        self.show_grid = True
        self.show_boxes = True
        
        # Physical device dimensions and scaling
        self.img_width = 1080
        self.img_height = 1920
        self.scale_x = 1.0
        self.scale_y = 1.0
        self.offset_x = 0
        self.offset_y = 0
        self.scaled_w = 0
        self.scaled_h = 0

        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))
        self.setMinimumSize(QSize(320, 560))

    def set_data(self, pixmap: QPixmap, elements: list):
        self.elements = elements
        if pixmap and not pixmap.isNull():
            self.pixmap_data = pixmap
            self.img_width = pixmap.width()
            self.img_height = pixmap.height()
        self.update()

    def pixmap(self) -> Optional[QPixmap]:
        return self.pixmap_data

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        lbl_w = self.width()
        lbl_h = self.height()

        # Fill background
        painter.fillRect(0, 0, lbl_w, lbl_h, QColor("#090D16"))

        if not self.pixmap_data or self.pixmap_data.isNull():
            # Smartphone frame placeholder
            frame_w = min(lbl_w - 40, 360)
            frame_h = min(lbl_h - 40, 640)
            fx = (lbl_w - frame_w) // 2
            fy = (lbl_h - frame_h) // 2

            painter.setPen(QPen(QColor("#1E293B"), 2))
            painter.setBrush(QColor("#0F172A"))
            painter.drawRoundedRect(fx, fy, frame_w, frame_h, 20, 20)

            painter.setBrush(QColor("#334155"))
            painter.drawRoundedRect(fx + frame_w // 2 - 25, fy + 12, 50, 5, 3, 3)

            painter.setPen(QColor("#94A3B8"))
            font = QFont("Segoe UI", 11, QFont.Weight.Bold)
            painter.setFont(font)
            prompt = "📱 Sin Captura de Pantalla\n\n1. Selecciona un dispositivo\n2. Haz clic en '🔄 Reload Device'"
            painter.drawText(QRect(fx + 20, fy + 50, frame_w - 40, frame_h - 100), Qt.AlignmentFlag.AlignCenter, prompt)
            return

        # Compute scaling preserving aspect ratio
        pm_w = self.pixmap_data.width()
        pm_h = self.pixmap_data.height()

        margin_x = 20
        margin_y = 28

        avail_w = max(100, lbl_w - margin_x * 2)
        avail_h = max(100, lbl_h - margin_y * 2)

        scale = min(avail_w / pm_w, avail_h / pm_h)
        self.scaled_w = int(pm_w * scale)
        self.scaled_h = int(pm_h * scale)

        self.offset_x = (lbl_w - self.scaled_w) // 2
        self.offset_y = (lbl_h - self.scaled_h) // 2

        self.scale_x = pm_w / self.scaled_w if self.scaled_w > 0 else 1.0
        self.scale_y = pm_h / self.scaled_h if self.scaled_h > 0 else 1.0

        # --- 1. Sleek Smartphone Frame ---
        phone_margin = 10
        phone_x = self.offset_x - phone_margin
        phone_y = self.offset_y - phone_margin - 10
        phone_w = self.scaled_w + phone_margin * 2
        phone_h = self.scaled_h + phone_margin * 2 + 20

        grad = QLinearGradient(phone_x, phone_y, phone_x + phone_w, phone_y + phone_h)
        grad.setColorAt(0.0, QColor("#1E293B"))
        grad.setColorAt(1.0, QColor("#0F172A"))

        painter.setPen(QPen(QColor("#334155"), 2))
        painter.setBrush(grad)
        painter.drawRoundedRect(phone_x, phone_y, phone_w, phone_h, 20, 20)

        # Notch
        notch_w = min(80, phone_w // 4)
        painter.setBrush(QColor("#475569"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(self.offset_x + self.scaled_w // 2 - notch_w // 2, phone_y + 6, notch_w, 4, 2, 2)

        # --- 2. Render Device Screenshot ---
        painter.drawPixmap(self.offset_x, self.offset_y, self.scaled_w, self.scaled_h, self.pixmap_data)

        # Viewport Border
        painter.setPen(QPen(QColor("#475569"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(self.offset_x, self.offset_y, self.scaled_w, self.scaled_h)

        # --- 3. Alignment Grid Overlay ---
        if self.show_grid:
            grid_pen = QPen(QColor(255, 255, 255, 30), 1, Qt.PenStyle.DashLine)
            painter.setPen(grid_pen)
            cols, rows = 6, 10
            for i in range(1, cols):
                x = self.offset_x + int(self.scaled_w * (i / cols))
                painter.drawLine(x, self.offset_y, x, self.offset_y + self.scaled_h)
            for j in range(1, rows):
                y = self.offset_y + int(self.scaled_h * (j / rows))
                painter.drawLine(self.offset_x, y, self.offset_x + self.scaled_w, y)

        # --- 4. Render Dashed Bounding Boxes (GenFarmer Style) ---
        if self.show_boxes and self.elements:
            dashed_pen = QPen(QColor(220, 225, 235, 130), 1, Qt.PenStyle.DashLine)
            painter.setPen(dashed_pen)

            for el in self.elements:
                rx = self.offset_x + int(el.bounds[0] / self.scale_x)
                ry = self.offset_y + int(el.bounds[1] / self.scale_y)
                rw = int((el.bounds[2] - el.bounds[0]) / self.scale_x)
                rh = int((el.bounds[3] - el.bounds[1]) / self.scale_y)
                
                if rw <= 0 or rh <= 0:
                    continue

                if el == self.selected_element:
                    sel_pen = QPen(QColor(239, 68, 68, 255), 2)  # Bright Red Active Highlight
                    painter.setPen(sel_pen)
                    painter.setBrush(QColor(239, 68, 68, 45))
                    painter.drawRect(rx, ry, rw, rh)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.setPen(dashed_pen)
                elif el == self.hovered_element:
                    hov_pen = QPen(QColor(56, 189, 248, 240), 2)  # Cyan Hover
                    painter.setPen(hov_pen)
                    painter.setBrush(QColor(56, 189, 248, 35))
                    painter.drawRect(rx, ry, rw, rh)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.setPen(dashed_pen)
                else:
                    painter.drawRect(rx, ry, rw, rh)

        # --- 5. Target Cursor Indicator ---
        if self.click_point:
            cx, cy = self.click_point.x(), self.click_point.y()
            cursor_pen = QPen(QColor(239, 68, 68, 255), 2) # Red Crosshair
            painter.setPen(cursor_pen)
            painter.drawEllipse(QPoint(cx, cy), 8, 8)
            painter.drawLine(cx - 14, cy, cx + 14, cy)
            painter.drawLine(cx, cy - 14, cx, cy + 14)

    def mouseMoveEvent(self, event):
        pos = event.position()
        if not self.pixmap_data or self.scaled_w == 0 or self.scaled_h == 0:
            return

        if not (self.offset_x <= pos.x() <= self.offset_x + self.scaled_w and self.offset_y <= pos.y() <= self.offset_y + self.scaled_h):
            if self.hovered_element:
                self.hovered_element = None
                self.update()
            return

        phys_x = int((pos.x() - self.offset_x) * self.scale_x)
        phys_y = int((pos.y() - self.offset_y) * self.scale_y)

        found = None
        smallest_area = float('inf')
        for el in self.elements:
            x1, y1, x2, y2 = el.bounds
            if x1 <= phys_x <= x2 and y1 <= phys_y <= y2:
                area = (x2 - x1) * (y2 - y1)
                if area < smallest_area and area > 0:
                    smallest_area = area
                    found = el

        if found != self.hovered_element:
            self.hovered_element = found
            self.update()

    def mousePressEvent(self, event):
        self.setFocus()
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position()
            if not self.pixmap_data or self.scaled_w == 0 or self.scaled_h == 0:
                return

            if self.offset_x <= pos.x() <= self.offset_x + self.scaled_w and self.offset_y <= pos.y() <= self.offset_y + self.scaled_h:
                self.click_point = QPoint(int(pos.x()), int(pos.y()))
                phys_x = int((pos.x() - self.offset_x) * self.scale_x)
                phys_y = int((pos.y() - self.offset_y) * self.scale_y)

                self.coordinates_clicked.emit(phys_x, phys_y)

                if self.hovered_element:
                    self.selected_element = self.hovered_element
                    self.element_selected.emit(self.selected_element)
                self.update()

    def keyPressEvent(self, event: QKeyEvent):
        key = event.key()
        if key == Qt.Key.Key_Backspace:
            self.key_pressed.emit(67)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.key_pressed.emit(66)
        elif key == Qt.Key.Key_Escape:
            self.key_pressed.emit(111)
        elif key == Qt.Key.Key_Tab:
            self.key_pressed.emit(61)
        else:
            text = event.text()
            if text and text.isprintable():
                self.text_typed.emit(text)
            else:
                super().keyPressEvent(event)


class AndroidInspectorWidget(QWidget):
    """GenFarmer Pro GUI Inspector Widget matching exact GenFarmer 3-Panel design:
    Top Header: Device Selector + '🔄 Reload Device' Button
    Panel 1: Smartphone Screen Canvas with Dashed Bounding Boxes & Cursor Target
    Panel 2: Center 21-Row 'Prop' | 'Value' Table matching GenFarmer Screenshots (with '🪄 Click' & Pill Badges)
    Panel 3: Interactive XML Hierarchy Tree ('Find by string or tag', '📋 Copy XML') + Live Flow Auto-Recorder
    """

    def __init__(self, adb_client, parent=None):
        super().__init__(parent)
        self.adb = adb_client
        self.current_elements: List[UIElementNode] = []
        self.selected_element: Optional[UIElementNode] = None
        self.raw_xml: str = ""
        self.is_recording: bool = False
        self.recorded_steps: List[FlowStep] = []
        self.capture_worker: Optional[InspectorCaptureWorker] = None
        self.action_worker: Optional[InspectorActionWorker] = None
        self.pending_refresh = False

        # Debounced typing buffer
        self.type_buffer = ""
        self.type_timer = QTimer(self)
        self.type_timer.setSingleShot(True)
        self.type_timer.timeout.connect(self._flush_type_buffer)

        self._init_ui()
        self.refresh_devices()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(6)

        # Top Control Bar (GenFarmer Header)
        top_bar = QFrame(self)
        top_bar.setStyleSheet("background-color: #0F172A; border-radius: 6px; border: 1px solid #1E293B;")
        top_bar_layout = QHBoxLayout(top_bar)
        top_bar_layout.setContentsMargins(12, 4, 12, 4)
        top_bar_layout.setSpacing(10)

        top_bar_layout.addStretch()

        self.combo_devices = QComboBox(top_bar)
        self.combo_devices.setFixedWidth(220)
        self.combo_devices.setStyleSheet("""
            QComboBox {
                background-color: #1E293B;
                color: #F8FAFC;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 5px 10px;
                font-weight: bold;
                font-size: 12px;
            }
        """)
        top_bar_layout.addWidget(self.combo_devices)

        self.btn_reload = QPushButton("🔄 Reload Device", top_bar)
        self.btn_reload.setStyleSheet("""
            QPushButton {
                background-color: #1E293B;
                color: #F8FAFC;
                border: 1px solid #475569;
                border-radius: 4px;
                padding: 5px 14px;
                font-weight: bold;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #334155;
                border-color: #64748B;
            }
        """)
        self.btn_reload.clicked.connect(lambda: self.capture_screen_and_xml(skip_xml=False))
        top_bar_layout.addWidget(self.btn_reload)

        top_bar_layout.addStretch()

        top_bar.setFixedHeight(44)
        main_layout.addWidget(top_bar, 0)

        # 3-Panel Splitter (GenFarmer Inspector Layout)
        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        splitter.setStyleSheet("QSplitter::handle { background-color: #1E293B; width: 4px; }")

        # PANEL 1 (LEFT): Smartphone Screen Canvas & Floating Overlay
        panel1 = QFrame(splitter)
        panel1.setStyleSheet("background-color: #090D16; border-radius: 6px; border: 1px solid #1E293B;")
        panel1_layout = QVBoxLayout(panel1)
        panel1_layout.setContentsMargins(4, 4, 4, 4)
        panel1_layout.setSpacing(4)

        # Top Overlay Control Strip
        ctrl_strip = QHBoxLayout()
        ctrl_strip.setContentsMargins(6, 2, 6, 2)
        
        lbl_tools = QLabel("🪄 ✂️ 🎯", panel1)
        lbl_tools.setStyleSheet("font-size: 14px; background-color: #1E293B; border-radius: 12px; padding: 2px 8px;")
        ctrl_strip.addWidget(lbl_tools)
        
        ctrl_strip.addStretch()

        self.chk_grid_pill = QCheckBox("Grid", panel1)
        self.chk_grid_pill.setChecked(True)
        self.chk_grid_pill.setStyleSheet("""
            QCheckBox {
                color: white;
                background-color: #2563EB;
                border-radius: 10px;
                padding: 2px 10px;
                font-weight: bold;
                font-size: 11px;
            }
        """)
        self.chk_grid_pill.stateChanged.connect(self._toggle_grid)
        ctrl_strip.addWidget(self.chk_grid_pill)

        panel1_layout.addLayout(ctrl_strip)

        scroll_area = QScrollArea(panel1)
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("background-color: #090D16; border: none;")
        
        self.canvas = InteractiveScreenLabel(scroll_area)
        self.canvas.element_selected.connect(self._on_element_selected)
        self.canvas.coordinates_clicked.connect(self._on_coords_clicked)
        self.canvas.text_typed.connect(self._on_text_typed)
        self.canvas.key_pressed.connect(self._on_key_pressed)

        scroll_area.setWidget(self.canvas)
        panel1_layout.addWidget(scroll_area, 1)

        splitter.addWidget(panel1)

        # PANEL 2 (CENTER): Prop | Value Attributes Table (21 Rows matching user screenshots)
        panel2 = QFrame(splitter)
        panel2.setStyleSheet("background-color: #0F172A; border-radius: 6px; border: 1px solid #1E293B;")
        panel2_layout = QVBoxLayout(panel2)
        panel2_layout.setContentsMargins(6, 6, 6, 6)
        panel2_layout.setSpacing(6)

        self.table_attrs = QTableWidget(21, 2, panel2)
        self.table_attrs.setHorizontalHeaderLabels(["Prop", "Value"])
        self.table_attrs.setColumnWidth(0, 115)
        self.table_attrs.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table_attrs.setStyleSheet("""
            QTableWidget {
                background-color: #090D16;
                color: #F8FAFC;
                gridline-color: #1E293B;
                border: 1px solid #1E293B;
                border-radius: 4px;
                font-size: 11px;
            }
            QHeaderView::section {
                background-color: #1E293B;
                color: #94A3B8;
                font-weight: bold;
                padding: 4px;
                border: none;
            }
        """)
        
        _props_names = [
            "Resource ID", "Text", "ClassName", "XPath", "Activity", "XPathLite", "Full Xpath",
            "# mouse pos", "# element rect", "index", "text", "resource-id", "package", "description",
            "checkable", "checked", "clickable", "enabled", "focusable", "focused",
            "scrollable", "long-clickable", "password", "selected"
        ]
        
        # Exact 21 GenFarmer rows matching screenshots:
        genfarmer_props = [
            "Activity", "XPathLite", "Full Xpath", "ClassName", "# mouse pos", "# element rect",
            "index", "text", "resource-id", "package", "description",
            "checkable", "checked", "clickable", "enabled", "focusable", "focused",
            "scrollable", "long-clickable", "password", "selected"
        ]

        for idx, prop in enumerate(genfarmer_props):
            item_key = QTableWidgetItem(prop)
            item_key.setFlags(Qt.ItemFlag.ItemIsEnabled)
            item_key.setForeground(QColor("#94A3B8"))
            self.table_attrs.setItem(idx, 0, item_key)
            item_val = QTableWidgetItem("")
            item_val.setForeground(QColor("#38BDF8"))
            self.table_attrs.setItem(idx, 1, item_val)

        panel2_layout.addWidget(self.table_attrs, 1)

        # Live Click & Keyboard Controls
        live_box = QFrame(panel2)
        live_box.setStyleSheet("background-color: #1E293B; border-radius: 4px; padding: 4px;")
        live_layout = QVBoxLayout(live_box)
        live_layout.setSpacing(4)

        self.chk_live_click = QCheckBox("⚡ Live Click Directo en Teléfono", live_box)
        self.chk_live_click.setChecked(True)
        self.chk_live_click.setStyleSheet("color: #10B981; font-weight: bold; font-size: 11px;")
        live_layout.addWidget(self.chk_live_click)

        input_row = QHBoxLayout()
        self.input_send_text = QLineEdit(live_box)
        self.input_send_text.setPlaceholderText("Escribir texto en teléfono...")
        self.input_send_text.setStyleSheet("background-color: #090D16; color: white; border: 1px solid #334155; padding: 3px; font-size: 11px;")
        self.input_send_text.returnPressed.connect(self.send_custom_text)
        input_row.addWidget(self.input_send_text)

        btn_send_txt = QPushButton("⌨️ Enviar", live_box)
        btn_send_txt.setStyleSheet("background-color: #4F46E5; color: white; font-weight: bold; padding: 3px 8px; font-size: 11px;")
        btn_send_txt.clicked.connect(self.send_custom_text)
        input_row.addWidget(btn_send_txt)
        live_layout.addLayout(input_row)

        panel2_layout.addWidget(live_box, 0)

        splitter.addWidget(panel2)

        # PANEL 3 (RIGHT): Interactive XML Hierarchy Tree & Event Recorder Tabs
        panel3 = QFrame(splitter)
        panel3.setStyleSheet("background-color: #0F172A; border-radius: 6px; border: 1px solid #1E293B;")
        panel3_layout = QVBoxLayout(panel3)
        panel3_layout.setContentsMargins(6, 6, 6, 6)
        panel3_layout.setSpacing(6)

        self.right_tabs = QTabWidget(panel3)
        self.right_tabs.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #1E293B;
                background-color: #0F172A;
                border-radius: 4px;
            }
            QTabBar::tab {
                background-color: #1E293B;
                color: #94A3B8;
                padding: 6px 12px;
                font-weight: bold;
                font-size: 11px;
            }
            QTabBar::tab:selected {
                background-color: #334155;
                color: #F8FAFC;
                border-bottom: 2px solid #6366F1;
            }
        """)

        # TAB 1: XML Hierarchy Tree (GenFarmer Design)
        tab_xml_widget = QWidget()
        tab_xml_layout = QVBoxLayout(tab_xml_widget)
        tab_xml_layout.setContentsMargins(6, 6, 6, 6)
        tab_xml_layout.setSpacing(6)

        search_xml_row = QHBoxLayout()
        self.input_search_xml = QLineEdit(tab_xml_widget)
        self.input_search_xml.setPlaceholderText("Find by string or tag")
        self.input_search_xml.setStyleSheet("""
            QLineEdit {
                background-color: #090D16;
                color: #F8FAFC;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 4px 8px;
                font-size: 11px;
            }
        """)
        self.input_search_xml.textChanged.connect(self._filter_xml_tree)
        search_xml_row.addWidget(self.input_search_xml)

        self.btn_copy_xml = QPushButton("📋 Copy XML", tab_xml_widget)
        self.btn_copy_xml.setStyleSheet("""
            QPushButton {
                background-color: #1E293B;
                color: #F8FAFC;
                border: 1px solid #475569;
                border-radius: 4px;
                padding: 4px 10px;
                font-weight: bold;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #334155;
            }
        """)
        self.btn_copy_xml.clicked.connect(self.copy_full_xml)
        search_xml_row.addWidget(self.btn_copy_xml)

        tab_xml_layout.addLayout(search_xml_row)

        self.tree_xml = QTreeWidget(tab_xml_widget)
        self.tree_xml.setHeaderHidden(True)
        self.tree_xml.setStyleSheet("""
            QTreeWidget {
                background-color: #090D16;
                color: #EF4444;
                border: 1px solid #1E293B;
                border-radius: 4px;
                font-family: Consolas, monospace;
                font-size: 11px;
            }
            QTreeWidget::item {
                padding: 2px 4px;
            }
            QTreeWidget::item:selected {
                background-color: #334155;
                color: #38BDF8;
            }
        """)
        self.tree_xml.itemClicked.connect(self._on_tree_item_clicked)
        tab_xml_layout.addWidget(self.tree_xml)

        self.right_tabs.addTab(tab_xml_widget, "💻 XML Hierarchy")

        # TAB 2: Live Event Auto-Recorder
        tab_rec_widget = QWidget()
        tab_rec_layout = QVBoxLayout(tab_rec_widget)
        tab_rec_layout.setContentsMargins(6, 6, 6, 6)
        tab_rec_layout.setSpacing(6)

        rec_top_row = QHBoxLayout()
        self.btn_record = QPushButton("🔴 Grabar Flujo (REC)", tab_rec_widget)
        self.btn_record.setStyleSheet("background-color: #DC2626; color: white; font-weight: bold; padding: 6px; border-radius: 4px; font-size: 11px;")
        self.btn_record.clicked.connect(self.toggle_recording)
        rec_top_row.addWidget(self.btn_record)
        tab_rec_layout.addLayout(rec_top_row)

        self.list_recorded_steps = QListWidget(tab_rec_widget)
        self.list_recorded_steps.setStyleSheet("background-color: #090D16; color: #F8FAFC; border: 1px solid #1E293B; border-radius: 4px; font-size: 11px;")
        tab_rec_layout.addWidget(self.list_recorded_steps)

        btn_save_rec = QPushButton("💾 GUARDAR COMO FLUJO NO-CODE", tab_rec_widget)
        btn_save_rec.setStyleSheet("background-color: #059669; color: white; font-weight: bold; padding: 6px; border-radius: 4px; font-size: 11px;")
        btn_save_rec.clicked.connect(self.save_recorded_flow)
        tab_rec_layout.addWidget(btn_save_rec)

        self.right_tabs.addTab(tab_rec_widget, "🔴 Eventos Grabados")

        panel3_layout.addWidget(self.right_tabs)
        splitter.addWidget(panel3)

        splitter.setSizes([340, 340, 360])
        main_layout.addWidget(splitter, 1)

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
                if inspect.iscoroutine(res):
                    res.close()  # async API: no se puede esperar aquí; get_devices_sync cubre el caso real
                elif isinstance(res, list):
                    devs = res

            if not devs:
                self.combo_devices.addItem("Sin dispositivos conectados")
            else:
                for dev in devs:
                    self.combo_devices.addItem(dev)
        except Exception as e:
            logger.error("inspector_failed_get_devices", err=str(e))
            self.combo_devices.addItem("Error al obtener dispositivos")

    def _get_selected_serial(self) -> str:
        txt = self.combo_devices.currentText()
        if not txt or "Sin" in txt or "Error" in txt:
            return ""
        if " - " in txt:
            return txt.split(" - ")[1].strip()
        return txt.strip()

    def capture_screen_and_xml(self, skip_xml: bool = False):
        """Asynchronous 2-Phase capture with queued refresh mechanism to prevent stale screen images."""
        device_serial = self._get_selected_serial()
        if not device_serial:
            return

        if self.capture_worker and self.capture_worker.isRunning():
            self.pending_refresh = True
            return

        self.pending_refresh = False
        self.btn_reload.setEnabled(False)
        self.btn_reload.setText("⚡ Reloading...")

        self.capture_worker = InspectorCaptureWorker(self.adb, device_serial, skip_xml=skip_xml)
        self.capture_worker.screenshot_captured.connect(self._on_screenshot_captured_instant)
        self.capture_worker.hierarchy_parsed.connect(self._on_hierarchy_parsed)
        self.capture_worker.start()

    def _on_screenshot_captured_instant(self, pixmap):
        """Phase 1: Renders the new screen image INSTANTLY in ~180ms!"""
        self.canvas.set_data(pixmap, self.current_elements)

    def _on_hierarchy_parsed(self, elements, raw_xml, err):
        """Phase 2: Updates XML bounding boxes, builds GenFarmer XML Tree View, and completes capture."""
        self.btn_reload.setEnabled(True)
        self.btn_reload.setText("🔄 Reload Device")

        if raw_xml:
            self.raw_xml = raw_xml
            self._build_xml_tree(raw_xml)

        if elements:
            self.current_elements = elements
            self.canvas.set_data(self.canvas.pixmap(), elements)

        if self.pending_refresh:
            self.pending_refresh = False
            QTimer.singleShot(40, lambda: self.capture_screen_and_xml(skip_xml=True))

    def _build_xml_tree(self, raw_xml: str):
        """Builds interactive QTreeWidget matching exact GenFarmer hierarchy design."""
        self.tree_xml.clear()
        if not raw_xml:
            return

        try:
            root_elem = ET.fromstring(raw_xml)
            root_item = QTreeWidgetItem([root_elem.tag or "hierarchy"])
            root_item.setForeground(0, QColor("#F97316"))  # Orange
            self.tree_xml.addTopLevelItem(root_item)

            def add_children(et_node, tree_item):
                for child in et_node:
                    cls_name = child.attrib.get("class", child.tag)
                    res_id = child.attrib.get("resource-id", "")
                    label = cls_name
                    if res_id:
                        label += f" ({res_id.split('/')[-1]})"

                    item = QTreeWidgetItem([label])
                    item.setData(0, Qt.ItemDataRole.UserRole, child.attrib)

                    # GenFarmer color scheme: red/orange
                    if "button" in cls_name.lower() or "viewgroup" in cls_name.lower():
                        item.setForeground(0, QColor("#EF4444"))
                    else:
                        item.setForeground(0, QColor("#F87171"))

                    tree_item.addChild(item)
                    add_children(child, item)

            add_children(root_elem, root_item)
            self.tree_xml.expandToDepth(2)
        except Exception as e:
            logger.warn("build_xml_tree_error", err=str(e))

    def _on_tree_item_clicked(self, item: QTreeWidgetItem, column: int):
        attribs = item.data(0, Qt.ItemDataRole.UserRole)
        if not attribs:
            return

        bounds_str = attribs.get("bounds", "")
        bounds = UIHierarchyParser.parse_bounds(bounds_str)
        if bounds:
            cx, cy = UIHierarchyParser.get_center(bounds)
            class_name = attribs.get("class", "")
            res_id = attribs.get("resource-id", "")
            text_val = attribs.get("text", "")
            package = attribs.get("package", "")

            # Highlight element on canvas
            node = UIElementNode(
                element_id="tree_sel",
                resource_id=res_id,
                class_name=class_name,
                text=text_val,
                bounds=bounds,
                package=package,
                content_desc=attribs.get("content-desc", ""),
                checkable=attribs.get("checkable") == "true",
                checked=attribs.get("checked") == "true",
                clickable=attribs.get("clickable") == "true",
                enabled=attribs.get("enabled") != "false",
                focusable=attribs.get("focusable") == "true",
                focused=attribs.get("focused") == "true",
                scrollable=attribs.get("scrollable") == "true",
                long_clickable=attribs.get("long-clickable") == "true",
                password=attribs.get("password") == "true",
                selected=attribs.get("selected") == "true",
                index=attribs.get("index", "0")
            )
            self.canvas.selected_element = node
            self.canvas.update()

            self._update_prop_table(node)

    def _filter_xml_tree(self, text: str):
        query = text.lower().strip()
        if not query:
            self.tree_xml.clear()
            if self.raw_xml:
                self._build_xml_tree(self.raw_xml)
            return

        iterator = QTreeWidgetItemIterator(self.tree_xml)
        while iterator.value():
            item = iterator.value()
            match = query in item.text(0).lower()
            item.setHidden(not match)
            if match and item.parent():
                p = item.parent()
                while p:
                    p.setHidden(False)
                    p.setExpanded(True)
                    p = p.parent()
            iterator += 1

    def copy_full_xml(self):
        if self.raw_xml:
            QApplication.clipboard().setText(self.raw_xml)
            QMessageBox.information(self, "XML Copiado", "El archivo XML completo de la pantalla ha sido copiado al portapapeles.")
        else:
            QMessageBox.warning(self, "Sin XML", "No hay datos XML capturados aún. Presiona '🔄 Reload Device'.")

    def _execute_async_action(self, action_type: str, *args):
        device_serial = self._get_selected_serial()
        if not device_serial:
            return

        if self.action_worker and self.action_worker.isRunning():
            return

        self.action_worker = InspectorActionWorker(action_type, self.adb, device_serial, *args)
        self.action_worker.finished.connect(self._on_action_finished)
        self.action_worker.start()

    def _on_action_finished(self, err_msg: str):
        if err_msg:
            logger.error("inspector_action_failed", err=err_msg)
        QTimer.singleShot(80, lambda: self.capture_screen_and_xml(skip_xml=True))

    def _toggle_grid(self, state):
        self.canvas.show_grid = (state == Qt.CheckState.Checked.value or state == 2 or state == True)
        self.canvas.update()

    def _on_element_selected(self, element: UIElementNode):
        self.selected_element = element
        if not element:
            return

        self._update_prop_table(element)

        if self.is_recording:
            self._record_element_click(element)

    def _update_prop_table(self, element: UIElementNode):
        """Populates exact 21 Prop/Value rows matching user GenFarmer screenshots."""
        cx, cy = element.center_point
        res_id = element.resource_id or ""
        text_val = element.text or ""
        class_name = element.class_name or ""
        _bounds_str = str(element.bounds)
        package = element.package or ""
        content_desc = element.content_desc or ""

        xpath_lite = f"//*[@content-desc=\"{content_desc}\"]" if content_desc else (f"//*[@resource-id=\"{res_id}\"]" if res_id else f"//*[@text=\"{text_val}\"]")
        full_xpath = element.full_xpath or f"/hierarchy/{class_name}[1]"
        
        x1, y1, x2, y2 = element.bounds
        w_px, h_px = max(0, x2 - x1), max(0, y2 - y1)
        rect_json = json.dumps({"x": x1, "y": y1, "width": w_px, "height": h_px})

        # Clear cell widgets first
        for row in range(21):
            self.table_attrs.setCellWidget(row, 1, None)

        # Row 0: Activity
        self.table_attrs.item(0, 1).setText(package.split(".")[-1] if package else "MainActivity")
        # Row 1: XPathLite
        self.table_attrs.item(1, 1).setText(xpath_lite)
        # Row 2: Full Xpath
        self.table_attrs.item(2, 1).setText(full_xpath)
        # Row 3: ClassName
        self.table_attrs.item(3, 1).setText(class_name)
        # Row 4: # mouse pos with inline '🪄 Click' button
        mouse_widget = create_mouse_pos_widget(cx, cy, lambda: self._execute_async_action("CLICK", cx, cy))
        self.table_attrs.setCellWidget(4, 1, mouse_widget)
        # Row 5: # element rect (JSON)
        self.table_attrs.item(5, 1).setText(rect_json)
        # Row 6: index
        self.table_attrs.item(6, 1).setText(str(getattr(element, "index", "0")))
        # Row 7: text
        self.table_attrs.item(7, 1).setText(text_val)
        # Row 8: resource-id
        self.table_attrs.item(8, 1).setText(res_id)
        # Row 9: package
        self.table_attrs.item(9, 1).setText(package)
        # Row 10: description
        self.table_attrs.item(10, 1).setText(content_desc)

        # Rows 11-20: Boolean flags rendered as Pill Badges!
        bool_flags = [
            (11, getattr(element, "checkable", False)),
            (12, getattr(element, "checked", False)),
            (13, getattr(element, "clickable", False)),
            (14, getattr(element, "enabled", True)),
            (15, getattr(element, "focusable", False)),
            (16, getattr(element, "focused", False)),
            (17, getattr(element, "scrollable", False)),
            (18, getattr(element, "long_clickable", False)),
            (19, getattr(element, "password", False)),
            (20, getattr(element, "selected", False)),
        ]

        for row_idx, flag_val in bool_flags:
            self.table_attrs.item(row_idx, 1).setText("")
            pill_w = create_boolean_pill(flag_val)
            self.table_attrs.setCellWidget(row_idx, 1, pill_w)

    def _on_coords_clicked(self, x: int, y: int):
        self.table_attrs.setCellWidget(4, 1, None)
        self.table_attrs.item(4, 1).setText(f"x: {x} y: {y}")

        if self.chk_live_click.isChecked():
            self._execute_async_action("CLICK", x, y)

        if self.is_recording and not self.selected_element:
            step_id = str(len(self.recorded_steps) + 1)
            step = FlowStep(step_id, "CLICK_ELEMENT", target_selector=f"({x}, {y})", description=f"Clic en ({x}, {y})")
            self.recorded_steps.append(step)
            self.refresh_recorded_steps_list()

    def _on_text_typed(self, text: str):
        self.type_buffer += text
        self.type_timer.start(80)

    def _flush_type_buffer(self):
        if not self.type_buffer:
            return
        full_text = self.type_buffer
        self.type_buffer = ""

        self._execute_async_action("TYPE", full_text)

        if self.is_recording:
            step_id = str(len(self.recorded_steps) + 1)
            step = FlowStep(step_id, "TYPE_TEXT", target_value=full_text, description=f"Escribir '{full_text}'")
            self.recorded_steps.append(step)
            self.refresh_recorded_steps_list()

    def _on_key_pressed(self, keycode: int):
        self._execute_async_action("KEY", keycode)
        if self.is_recording:
            step_id = str(len(self.recorded_steps) + 1)
            step = FlowStep(step_id, "KEYEVENT", target_value=str(keycode), description=f"Tecla {keycode}")
            self.recorded_steps.append(step)
            self.refresh_recorded_steps_list()

    def send_custom_text(self):
        text = self.input_send_text.text()
        if text:
            self._execute_async_action("TYPE", text)
            if self.is_recording:
                step_id = str(len(self.recorded_steps) + 1)
                step = FlowStep(step_id, "TYPE_TEXT", target_value=text, description=f"Escribir '{text}'")
                self.recorded_steps.append(step)
                self.refresh_recorded_steps_list()
            self.input_send_text.clear()

    def toggle_recording(self):
        self.is_recording = not self.is_recording
        if self.is_recording:
            self.btn_record.setText("⏹️ Detener Grabación")
            self.btn_record.setStyleSheet("background-color: #059669; color: white; font-weight: bold; padding: 6px;")
            self.right_tabs.setCurrentIndex(1)
        else:
            self.btn_record.setText("🔴 Grabar Flujo (REC)")
            self.btn_record.setStyleSheet("background-color: #DC2626; color: white; font-weight: bold; padding: 6px;")

    def _record_element_click(self, element: UIElementNode):
        if not self.is_recording or not element:
            return

        cx, cy = element.center_point
        if element.resource_id:
            selector = element.resource_id
        elif element.text:
            selector = f"{element.text} | ({cx}, {cy})"
        elif element.content_desc:
            selector = f"{element.content_desc} | ({cx}, {cy})"
        else:
            selector = f"({cx}, {cy})"
        step_id = str(len(self.recorded_steps) + 1)

        is_input = ("edittext" in element.class_name.lower()) or ("usuario" in selector.lower()) or ("password" in selector.lower()) or ("text" in selector.lower() and "input" in selector.lower())

        if is_input:
            items = ["1. Clic simple en campo", "2. Ingreso de Usuario ({username})", "3. Ingreso de Contraseña ({password})", "4. Texto Personalizado"]
            item, ok = QInputDialog.getItem(self, "Grabar Paso de Entrada", f"Elemento: '{selector}'\n¿Cómo deseas registrar la acción?", items, 1, False)
            if ok and item:
                if "Usuario" in item:
                    step = FlowStep(step_id, "TYPE_TEXT", target_selector=selector, target_value="{username}", description=f"Escribir Usuario en '{selector}'")
                elif "Contraseña" in item:
                    step = FlowStep(step_id, "TYPE_TEXT", target_selector=selector, target_value="{password}", description=f"Escribir Contraseña en '{selector}'")
                elif "Personalizado" in item:
                    custom_txt, ok_txt = QInputDialog.getText(self, "Texto Personalizado", "Ingresa el texto a escribir:")
                    if ok_txt and custom_txt:
                        step = FlowStep(step_id, "TYPE_TEXT", target_selector=selector, target_value=custom_txt, description=f"Escribir '{custom_txt}' en '{selector}'")
                    else:
                        return
                else:
                    step = FlowStep(step_id, "CLICK_ELEMENT", target_selector=selector, description=f"Clic en '{selector}'")
                self.recorded_steps.append(step)
                self.refresh_recorded_steps_list()
                return

        # Normal element click
        step = FlowStep(step_id, "CLICK_ELEMENT", target_selector=selector, description=f"Clic en '{element.text or selector}'")
        self.recorded_steps.append(step)
        self.refresh_recorded_steps_list()

    def refresh_recorded_steps_list(self):
        self.list_recorded_steps.clear()
        for idx, s in enumerate(self.recorded_steps, 1):
            s.step_id = str(idx)
            item_text = f"{idx}. [{s.action_type}] Selector: '{s.target_selector}' | Valor: '{s.target_value}' — {s.description}"
            self.list_recorded_steps.addItem(item_text)

    def save_recorded_flow(self):
        if not self.recorded_steps:
            QMessageBox.warning(self, "Sin Pasos Grabados", "No hay pasos grabados en la lista para guardar.")
            return

        name, ok1 = QInputDialog.getText(self, "Guardar Flujo No-Code", "Nombre del Flujo:")
        if not ok1 or not name.strip():
            return

        target_app, ok2 = QInputDialog.getText(self, "App objetivo", "Nombre de la app objetivo (ej. instagram):", text="general")
        if not ok2 or not target_app.strip():
            target_app = "general"

        flow_id = name.lower().replace(" ", "_").replace(".", "_")
        flow = FlowDefinition(
            flow_id=flow_id,
            name=name.strip(),
            description=f"Flujo grabado automáticamente desde Inspector para {target_app}",
            target_app=target_app.strip(),
            steps=[FlowStep(str(idx), s.action_type, s.target_selector, s.target_value, s.timeout_s, s.optional, s.description) for idx, s in enumerate(self.recorded_steps, 1)]
        )

        engine = FlowEngine(self.adb)
        filepath = engine.save_flow(flow)

        QMessageBox.information(
            self, "Flujo Guardado",
            f"¡Flujo '{flow.name}' guardado exitosamente con {len(flow.steps)} pasos!\n\nUbicación: {filepath}\n\nYa está disponible en la pestaña '⚡ Automatizaciones No-Code'."
        )
