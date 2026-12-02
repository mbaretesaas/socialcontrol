# socialcontrol — Sistema de diseño UI/UX y referencia QSS
**Author:** Senior UX/UI Designer
**Specialization:** Modern Dark-Mode Desktop GUIs (PyQt6 & QSS)

This document establishes the UI/UX design system for **socialcontrol** (consola de granja de escritorio). It focuses on modern design patterns: clean typography, elegant spacing, harmonic HSL-tailored colors, subtle borders, card structures, and responsive interactive states.

---

## 1. Harmonious Color Palette (Modern Cyber-Dark)

| Variable | HEX Code | Purpose |
| :--- | :--- | :--- |
| **Canvas Background** | `#0B0F19` | Main window canvas, deep dark base. |
| **Surface/Card Background** | `#111827` | Sidebars, container frames, table cards. |
| **Surface Hover** | `#1F2937` | Hover states for list items, list rows, selected cells. |
| **Border Muted** | `#374151` | Subtle container and input borders (1px solid). |
| **Border Highlight** | `#4F46E5` | Active input or primary element focus rings. |
| **Primary Accent** | `#6366F1` | Primary actions, highlights, selected tabs. |
| **Primary Accent Hover**| `#818CF8` | Hover state for primary buttons. |
| **Success/Active** | `#10B981` | Positive feedback, active device connection, profits. |
| **Warning** | `#F59E0B` | Incomplete actions, caution logs, warnings. |
| **Danger/Alert** | `#EF4444` | Terminated processes, failed connections, losses. |
| **Text Primary** | `#F9FAFB` | Headings, labels, primary data (high contrast). |
| **Text Secondary** | `#9CA3AF` | Captions, secondary info, placeholder hints. |

---

## 2. Typography & Hierarchy

* **Font Family:** `'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif`
* **Scale:**
  - **Title Large:** 20px, Semi-Bold (`font-weight: 600`) - Main headers.
  - **Title Medium:** 14px, Bold (`font-weight: 700`) - Card section headers.
  - **Body Normal:** 12px, Regular (`font-weight: 400`) - Labels, input values.
  - **Caption/Muted:** 11px, Semi-Bold (`font-weight: 500`) - Column titles, logs.

---

## 3. QSS Component Stylesheets

Below are production-ready QSS rules to achieve a premium, modern design in PyQt6.

### Window & Dialogs
```css
QMainWindow, QDialog {
    background-color: #0B0F19;
}
```

### Tab Widget (Modern Segmented / Underlined)
```css
QTabWidget::pane {
    border: 1px solid #1F2937;
    background: #111827;
    border-radius: 12px;
}
QTabBar::tab {
    background: transparent;
    color: #9CA3AF;
    padding: 10px 20px;
    font-weight: 600;
    border-bottom: 2px solid transparent;
    margin-right: 8px;
}
QTabBar::tab:hover {
    color: #F9FAFB;
    background: rgba(255, 255, 255, 0.03);
    border-radius: 6px 6px 0 0;
}
QTabBar::tab:selected {
    color: #6366F1;
    border-bottom: 2px solid #6366F1;
}
```

### Table Widgets (Seamless Dark Mode)
```css
QTableWidget {
    background-color: #111827;
    border: 1px solid #1F2937;
    gridline-color: #1F2937;
    border-radius: 8px;
    color: #F9FAFB;
}
QHeaderView::section {
    background-color: #1F2937;
    color: #9CA3AF;
    padding: 8px;
    font-weight: bold;
    border: none;
    border-bottom: 1px solid #374151;
}
QTableWidget::item:selected {
    background-color: #374151;
    color: #FFFFFF;
}
```

### Interactive Buttons (Primary & Secondary Actions)
```css
QPushButton {
    background-color: #1F2937;
    border: 1px solid #374151;
    color: #F9FAFB;
    padding: 8px 16px;
    border-radius: 8px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #374151;
    border-color: #4B5563;
}
QPushButton:pressed {
    background-color: #111827;
}

/* Primary Accent Buttons (Action calls) */
QPushButton#PrimaryBtn {
    background-color: #6366F1;
    border: none;
    color: white;
}
QPushButton#PrimaryBtn:hover {
    background-color: #818CF8;
}
QPushButton#PrimaryBtn:pressed {
    background-color: #4F46E5;
}

/* Danger / Stop Actions */
QPushButton#DangerBtn {
    background-color: #EF4444;
    border: none;
    color: white;
}
QPushButton#DangerBtn:hover {
    background-color: #F87171;
}
QPushButton#DangerBtn:pressed {
    background-color: #DC2626;
}
```

### Text Fields & Dropdowns (Clean Borders)
```css
QLineEdit, QComboBox, QSpinBox {
    background-color: #030712;
    border: 1px solid #1F2937;
    border-radius: 8px;
    color: #F9FAFB;
    padding: 6px 12px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border-color: #6366F1;
}
```

### Custom Scrollbars (Thin & Elegant)
```css
QScrollBar:vertical {
    border: none;
    background: #0B0F19;
    width: 8px;
    margin: 0px;
}
QScrollBar::handle:vertical {
    background: #374151;
    min-height: 20px;
    border-radius: 4px;
}
QScrollBar::handle:vertical:hover {
    background: #4B5563;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    border: none;
    background: none;
}
```

---

## 4. UI/UX Golden Rules for socialcontrol

1. **Card Separation:** Group device row information inside unified frames (`QFrame`) with rounded borders, padding, and subtle shadows/semi-transparent background to emulate glassmorphism.
2. **Color Semantics:** Always keep status colors semantic. Green is online/ready, amber is processing, red is offline/error/blocked. Avoid generic vibrant hues.
3. **Paddings and Margins:** Do not clamp widgets together. Ensure a layout margin of `12px` to `16px` between input fields and buttons.
4. **Readability first:** Log text areas (`QTextEdit`) must have high contrast and generous line-height with monospace styling or modern sans-serif.

---

## 5. AI Iconography & UI Asset Integration

To maintain a professional product look, UI elements (buttons, sidebars, window headers) should use custom-designed, flat modern icons generated via AI image models.

### Integration Pipeline
1. **Generation Guidelines:**
   - Prompts must specify a clean, flat style with dark background matching HSL hex values (e.g. `#0B0F19`, `#6366F1`).
   - Use keywords like: `Flat modern vector icon`, `minimalistic tech logo`, `512x512`, `consistent neon accent`.
2. **PyQt6 Asset Loading:**
   - Always load resources dynamically using absolute or relative paths checking file existence.
   - For Window Icons: Use `self.setWindowIcon(QIcon("resources/logo.png"))`.
   - For Header Logo Labels: Size down custom logos to `32x32` or `48x48` using `QPixmap("resources/logo.png").scaled(...)` with aspect ratio preservation.
3. **Layout Alignments:**
   - Keep a `8px` text-to-icon horizontal spacer (`QHBoxLayout`) to ensure standard visual alignment.

