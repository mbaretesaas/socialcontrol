"""Hoja de estilos oscura global de la consola de granja de socialcontrol.
Ensures high contrast legibility for all dialogs, pop-ups, message boxes, and widgets.
"""

GLOBAL_DARK_THEME = """
/* Global Window & Dialog Theme */
QWidget {
    font-family: 'Segoe UI', system-ui, -apple-system, Roboto, Helvetica, Arial, sans-serif;
    font-size: 13px;
    color: #F8FAFC;
}

QDialog, QMessageBox, QInputDialog, QFileDialog {
    background-color: #0F172A;
    color: #F8FAFC;
}

/* Dialog Titles & Labels */
QDialog QLabel, QMessageBox QLabel, QInputDialog QLabel, QFileDialog QLabel {
    color: #F8FAFC;
    font-size: 13px;
    background: transparent;
}

/* Standard Labels */
QLabel {
    color: #F8FAFC;
}

/* Input Fields (QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox) */
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox {
    background-color: #111827;
    color: #F8FAFC;
    border: 1px solid #374151;
    border-radius: 6px;
    padding: 6px 10px;
    selection-background-color: #6366F1;
    selection-color: #FFFFFF;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #6366F1;
}

QLineEdit:disabled, QTextEdit:disabled, QPlainTextEdit:disabled {
    background-color: #1F2937;
    color: #6B7280;
}

/* Combo Boxes */
QComboBox {
    background-color: #111827;
    color: #F8FAFC;
    border: 1px solid #374151;
    border-radius: 6px;
    padding: 6px 10px;
    font-weight: 600;
}

QComboBox:focus {
    border-color: #6366F1;
}

QComboBox QAbstractItemView {
    background-color: #0F172A;
    color: #F8FAFC;
    selection-background-color: #4F46E5;
    selection-color: #FFFFFF;
    border: 1px solid #374151;
}

/* Checkboxes & Radio Buttons */
QCheckBox, QRadioButton {
    color: #F8FAFC;
    font-weight: 500;
    spacing: 6px;
}

QCheckBox::indicator, QRadioButton::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #4B5563;
    background-color: #111827;
}

QCheckBox::indicator:checked {
    background-color: #6366F1;
    border-color: #6366F1;
}

/* Group Boxes */
QGroupBox {
    color: #818CF8;
    font-weight: bold;
    border: 1px solid #1E293B;
    border-radius: 8px;
    margin-top: 10px;
    padding-top: 10px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 6px;
    background-color: #0F172A;
}

/* Push Buttons (Default & Dialog Action Buttons) */
QPushButton {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #374151;
    border-radius: 6px;
    padding: 7px 16px;
    font-weight: 600;
    font-size: 13px;
    min-height: 20px;
}

QPushButton:hover {
    background-color: #334155;
    color: #FFFFFF;
    border-color: #6366F1;
}

QPushButton:pressed {
    background-color: #475569;
}

QPushButton:disabled {
    background-color: #1E293B;
    color: #64748B;
    border-color: #334155;
}

/* QDialogButtonBox Buttons */
QDialogButtonBox QPushButton {
    min-width: 80px;
}

/* Tables */
QTableWidget, QTableView {
    background-color: #111827;
    color: #F8FAFC;
    gridline-color: #1F2937;
    border: 1px solid #1F2937;
    border-radius: 6px;
}

QTableWidget::item, QTableView::item {
    color: #F8FAFC;
    padding: 6px;
}

QTableWidget::item:selected, QTableView::item:selected {
    background-color: #312E81;
    color: #818CF8;
}

QHeaderView::section {
    background-color: #0F172A;
    color: #94A3B8;
    font-weight: bold;
    padding: 6px;
    border: none;
    border-bottom: 1px solid #1F2937;
}

/* Context Menus */
QMenu {
    background-color: #0F172A;
    color: #F8FAFC;
    border: 1px solid #1E293B;
    border-radius: 6px;
    padding: 4px;
}

QMenu::item {
    padding: 6px 20px;
    border-radius: 4px;
    color: #F8FAFC;
}

QMenu::item:selected {
    background-color: #312E81;
    color: #818CF8;
}

/* ToolTips */
QToolTip {
    background-color: #1E293B;
    color: #F8FAFC;
    border: 1px solid #374151;
    border-radius: 4px;
    padding: 4px 8px;
}
"""
