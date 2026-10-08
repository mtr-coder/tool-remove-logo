"""Dark-theme tối giản, sang trọng tông Đen - Vàng (Yellow-Black Modern Design)."""

DARK_STYLE = """
/* ============================================================
   GLOBAL
   ============================================================ */
* {
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Roboto", sans-serif;
    font-size: 13px;
    color: #e6e6e6;
}

QMainWindow, QDialog {
    background-color: #0f0f12;
}

QWidget {
    background-color: transparent;
}

/* ============================================================
   SIDEBAR / CARDS
   ============================================================ */
#sidebar {
    background-color: #16161a;
    border-right: 1px solid #23232a;
    min-width: 280px;
    max-width: 320px;
}

#instruction_card {
    background-color: #1c1c22;
    border: 1px solid #2a2a34;
    border-radius: 4px;
    padding: 24px 16px;
}

#title_label {
    font-size: 18px;
    font-weight: bold;
    color: #ffffff;
    padding: 4px 0px;
}

#title_btn {
    font-size: 18px;
    font-weight: bold;
    color: #ffffff;
    background: transparent;
    border: none;
    text-align: left;
    padding: 8px 0px;
}
#title_btn:hover {
    color: #fcd535;
}

/* ============================================================
   BUTTONS
   ============================================================ */
QPushButton {
    border-radius: 3px;
    padding: 8px 16px;
    font-weight: 600;
    font-size: 13px;
}

QPushButton#upload_btn {
    background-color: #24242c;
    color: #fcd535;
    border: 1px solid #fcd535;
    border-radius: 3px;
    padding: 6px 14px;
    font-weight: 600;
    font-size: 12px;
}
QPushButton#upload_btn:hover {
    background-color: #fcd535;
    color: #111111;
}
QPushButton#upload_btn:disabled {
    background-color: #1e1e24;
    color: #666666;
    border-color: #444444;
}

/* Nút Vàng chủ đạo (Áp dụng / Xuất video) */
QPushButton#primary_btn {
    background-color: #fcd535;
    color: #111111;
    border: none;
}
QPushButton#primary_btn:hover {
    background-color: #ffe054;
}
QPushButton#primary_btn:pressed {
    background-color: #e5bf26;
}
QPushButton#primary_btn:disabled {
    background-color: #3a382c;
    color: #777259;
}

/* Nút Thứ cấp (Hủy bỏ / Phụ) */
QPushButton#secondary_btn {
    background-color: #24242c;
    color: #cccccc;
    border: 1px solid #33333d;
}
QPushButton#secondary_btn:hover {
    background-color: #2e2e38;
    color: #ffffff;
    border-color: #444452;
}
QPushButton#secondary_btn:pressed {
    background-color: #1a1a20;
}

/* ============================================================
   TIMELINE & SLIDER
   ============================================================ */
QSlider::groove:horizontal {
    height: 4px;
    background: #2b2b36;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #fcd535;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #fcd535;
    width: 14px;
    height: 14px;
    margin-top: -5px;
    margin-bottom: -5px;
    border-radius: 7px;
}
QSlider::handle:horizontal:hover {
    background: #ffffff;
    width: 16px;
    height: 16px;
    margin-top: -6px;
    margin-bottom: -6px;
    border-radius: 8px;
}

/* ============================================================
   PROGRESS BAR
   ============================================================ */
QProgressBar {
    background-color: #1c1c22;
    border: 1px solid #2a2a34;
    border-radius: 3px;
    text-align: center;
    color: #ffffff;
    font-size: 12px;
    height: 18px;
}
QProgressBar::chunk {
    background-color: #fcd535;
    border-radius: 2px;
}

/* ============================================================
   SCROLLBAR
   ============================================================ */
QScrollBar:vertical {
    border: none;
    background: #121216;
    width: 6px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #2a2a34;
    min-height: 20px;
    border-radius: 3px;
}
QScrollBar::handle:vertical:hover {
    background: #fcd535;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""
