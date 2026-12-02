"""Các widget phụ trợ: bảng thông tin, bảng thông số, bảng keyframe, hộp thoại FFmpeg."""

from __future__ import annotations

import os
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QGroupBox, QLabel, QSpinBox, QSlider, QComboBox,
    QPushButton, QRadioButton, QButtonGroup,
    QListWidget, QListWidgetItem, QDialog, QFileDialog,
    QMessageBox, QSizePolicy,
)


# ======================================================================
# Bảng thông tin video
# ======================================================================
class InfoPanel(QGroupBox):
    def __init__(self, parent=None):
        super().__init__("📋 Thông tin video", parent)
        lay = QGridLayout(self)
        lay.setSpacing(4)
        self._labels: dict[str, QLabel] = {}
        rows = [
            ("file", "Tên file:"),
            ("res",  "Độ phân giải:"),
            ("fps",  "FPS:"),
            ("dur",  "Thời lượng:"),
            ("codec","Codec:"),
            ("audio","Âm thanh:"),
            ("rot",  "Xoay:"),
        ]
        for i, (key, text) in enumerate(rows):
            lbl = QLabel(text)
            val = QLabel("—")
            val.setObjectName("info_label")
            val.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            val.setWordWrap(True)
            lay.addWidget(lbl, i, 0)
            lay.addWidget(val, i, 1)
            self._labels[key] = val

    def update_info(self, info):
        """Cập nhật từ VideoInfo."""
        name = os.path.basename(info.path)
        if len(name) > 35:
            name = name[:32] + "…"
        self._labels["file"].setText(name)
        self._labels["file"].setToolTip(info.path)
        self._labels["res"].setText(f"{info.display_width}×{info.display_height}")
        self._labels["fps"].setText(str(info.fps))
        m, s = divmod(int(info.duration), 60)
        h, m = divmod(m, 60)
        dur_txt = f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
        self._labels["dur"].setText(f"{dur_txt}  ({info.total_frames} khung)")
        self._labels["codec"].setText(info.video_codec)
        audio_txt = info.audio_codec if info.has_audio else "Không có"
        self._labels["audio"].setText(audio_txt)
        self._labels["rot"].setText(f"{info.rotation}°" if info.rotation else "0°")

    def clear_info(self):
        for v in self._labels.values():
            v.setText("—")


# ======================================================================
# Bảng vùng chọn (x, y, w, h – nhập tay)
# ======================================================================
class RegionPanel(QGroupBox):
    region_edited = Signal(int, int, int, int)

    def __init__(self, parent=None):
        super().__init__("📐 Vùng logo (pixel)", parent)
        lay = QGridLayout(self)
        lay.setSpacing(4)
        self._spins: dict[str, QSpinBox] = {}
        for i, (key, label) in enumerate([("x","X:"),("y","Y:"),("w","W:"),("h","H:")]):
            lay.addWidget(QLabel(label), i // 2, (i % 2) * 2)
            sp = QSpinBox()
            sp.setRange(0, 99999)
            sp.setFixedWidth(90)
            sp.valueChanged.connect(self._on_changed)
            lay.addWidget(sp, i // 2, (i % 2) * 2 + 1)
            self._spins[key] = sp

    def set_values(self, x: int, y: int, w: int, h: int):
        for sp in self._spins.values():
            sp.blockSignals(True)
        self._spins["x"].setValue(x)
        self._spins["y"].setValue(y)
        self._spins["w"].setValue(w)
        self._spins["h"].setValue(h)
        for sp in self._spins.values():
            sp.blockSignals(False)

    def get_values(self):
        return (self._spins["x"].value(), self._spins["y"].value(),
                self._spins["w"].value(), self._spins["h"].value())

    def _on_changed(self):
        self.region_edited.emit(*self.get_values())


# ======================================================================
# Bảng chế độ + thông số xử lý
# ======================================================================
class ParamPanel(QGroupBox):
    mode_changed = Signal(str)   # "delogo" / "inpaint"

    def __init__(self, parent=None):
        super().__init__("⚙️ Chế độ xử lý", parent)
        lay = QVBoxLayout(self)
        lay.setSpacing(6)

        # Radio buttons
        rlay = QHBoxLayout()
        self._bg = QButtonGroup(self)
        self._rb_fast = QRadioButton("⚡ Nhanh (delogo)")
        self._rb_hq   = QRadioButton("✨ Chất lượng cao")
        self._rb_fast.setChecked(True)
        self._bg.addButton(self._rb_fast)
        self._bg.addButton(self._rb_hq)
        rlay.addWidget(self._rb_fast)
        rlay.addWidget(self._rb_hq)
        lay.addLayout(rlay)
        self._rb_fast.toggled.connect(self._on_mode)

        # --- Sliders ---
        self._sliders: dict[str, QSlider] = {}
        self._slider_labels: dict[str, QLabel] = {}

        params = [
            ("band",           "Độ rộng viền (band):", 0, 10, 1),
            ("mask_expand",    "Mở rộng mask:",        0, 30, 3),
            ("feather",        "Mịn viền (feather):",  0, 30, 5),
            ("inpaint_radius", "Bán kính inpaint:",    1, 30, 5),
        ]
        for key, label, lo, hi, default in params:
            hlay = QHBoxLayout()
            lbl = QLabel(label)
            sl = QSlider(Qt.Orientation.Horizontal)
            sl.setRange(lo, hi)
            sl.setValue(default)
            val_lbl = QLabel(str(default))
            val_lbl.setFixedWidth(26)
            sl.valueChanged.connect(lambda v, l=val_lbl: l.setText(str(v)))
            hlay.addWidget(lbl)
            hlay.addWidget(sl, 1)
            hlay.addWidget(val_lbl)
            lay.addLayout(hlay)
            self._sliders[key] = sl
            self._slider_labels[key] = val_lbl

        # Thuật toán inpaint
        hlay = QHBoxLayout()
        hlay.addWidget(QLabel("Thuật toán:"))
        self._algo_combo = QComboBox()
        self._algo_combo.addItems(["Telea", "Navier-Stokes"])
        hlay.addWidget(self._algo_combo)
        lay.addLayout(hlay)

        self._update_enabled()

    def _on_mode(self):
        self._update_enabled()
        self.mode_changed.emit(self.mode())

    def _update_enabled(self):
        fast = self._rb_fast.isChecked()
        self._sliders["band"].setEnabled(fast)
        self._sliders["mask_expand"].setEnabled(not fast)
        self._sliders["feather"].setEnabled(not fast)
        self._sliders["inpaint_radius"].setEnabled(not fast)
        self._algo_combo.setEnabled(not fast)

    def mode(self) -> str:
        return "delogo" if self._rb_fast.isChecked() else "inpaint"

    def values(self) -> dict:
        return {
            "band": self._sliders["band"].value(),
            "mask_expand": self._sliders["mask_expand"].value(),
            "feather": self._sliders["feather"].value(),
            "inpaint_radius": self._sliders["inpaint_radius"].value(),
            "algorithm": "telea" if self._algo_combo.currentIndex() == 0 else "ns",
        }


# ======================================================================
# Bảng Encoder / Chất lượng
# ======================================================================
class EncoderPanel(QGroupBox):
    def __init__(self, parent=None):
        super().__init__("🎬 Bộ mã hóa", parent)
        lay = QGridLayout(self)
        lay.setSpacing(4)

        lay.addWidget(QLabel("Encoder:"), 0, 0)
        self._enc_combo = QComboBox()
        self._enc_combo.addItems(["Tự động", "CPU (libx264)", "GPU (NVENC)"])
        lay.addWidget(self._enc_combo, 0, 1)

        lay.addWidget(QLabel("Chất lượng:"), 1, 0)
        self._q_combo = QComboBox()
        self._q_combo.addItems(["Rất cao (CRF 15)", "Cao (CRF 17)", "Cân bằng (CRF 20)"])
        self._q_combo.setCurrentIndex(1)
        lay.addWidget(self._q_combo, 1, 1)

    def encoder_choice(self) -> str:
        """auto / cpu / gpu"""
        idx = self._enc_combo.currentIndex()
        return ["auto", "cpu", "gpu"][idx]

    def crf(self) -> int:
        idx = self._q_combo.currentIndex()
        return [15, 17, 20][idx]

    def set_nvenc_available(self, available: bool):
        # Nếu không có NVENC, disable tùy chọn GPU
        model = self._enc_combo.model()
        item = model.item(2)
        if item:
            if available:
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEnabled)
            else:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)


# ======================================================================
# Bảng Keyframe
# ======================================================================
class KeyframePanel(QGroupBox):
    add_requested = Signal()
    remove_requested = Signal(int)
    clear_requested = Signal()
    item_selected = Signal(int)

    def __init__(self, parent=None):
        super().__init__("🔑 Keyframe (logo di chuyển)", parent)
        lay = QVBoxLayout(self)
        lay.setSpacing(4)

        self._list = QListWidget()
        self._list.setMaximumHeight(130)
        self._list.currentRowChanged.connect(self.item_selected.emit)
        lay.addWidget(self._list)

        blay = QHBoxLayout()
        btn_add = QPushButton("➕ Thêm")
        btn_add.clicked.connect(self.add_requested.emit)
        btn_del = QPushButton("🗑 Xóa")
        btn_del.clicked.connect(self._on_remove)
        btn_clr = QPushButton("Xóa tất cả")
        btn_clr.clicked.connect(self.clear_requested.emit)
        blay.addWidget(btn_add)
        blay.addWidget(btn_del)
        blay.addWidget(btn_clr)
        lay.addLayout(blay)

        note = QLabel("⚠ Chỉ dùng với chế độ Chất lượng cao")
        note.setStyleSheet("color: #e9a560; font-size: 11px;")
        note.setWordWrap(True)
        lay.addWidget(note)

    def refresh(self, keyframes):
        """Cập nhật danh sách từ KeyframeManager."""
        self._list.clear()
        for kf in keyframes:
            m, s = divmod(int(kf.timestamp), 60)
            ms = int((kf.timestamp % 1) * 100)
            txt = f"{m}:{s:02d}.{ms:02d}  →  ({kf.x}, {kf.y}, {kf.w}, {kf.h})"
            self._list.addItem(txt)

    def _on_remove(self):
        row = self._list.currentRow()
        if row >= 0:
            self.remove_requested.emit(row)


# ======================================================================
# Bảng hàng đợi (Queue)
# ======================================================================
class QueuePanel(QGroupBox):
    add_current = Signal()
    add_files = Signal()
    remove_selected = Signal()
    export_all = Signal()

    def __init__(self, parent=None):
        super().__init__("📂 Hàng đợi", parent)
        lay = QVBoxLayout(self)
        lay.setSpacing(4)

        self._list = QListWidget()
        self._list.setMaximumHeight(120)
        lay.addWidget(self._list)

        blay = QHBoxLayout()
        btn_add_cur = QPushButton("＋ Video hiện tại")
        btn_add_cur.clicked.connect(self.add_current.emit)
        btn_add_files = QPushButton("＋ Chọn file...")
        btn_add_files.clicked.connect(self.add_files.emit)
        btn_del = QPushButton("🗑")
        btn_del.setFixedWidth(36)
        btn_del.clicked.connect(self.remove_selected.emit)
        blay.addWidget(btn_add_cur)
        blay.addWidget(btn_add_files)
        blay.addWidget(btn_del)
        lay.addLayout(blay)

        self._btn_export = QPushButton("▶ Xuất tất cả")
        self._btn_export.setObjectName("primary_btn")
        self._btn_export.clicked.connect(self.export_all.emit)
        lay.addWidget(self._btn_export)

    def add_item(self, text: str):
        self._list.addItem(text)

    def remove_current(self):
        row = self._list.currentRow()
        if row >= 0:
            self._list.takeItem(row)

    def current_row(self) -> int:
        return self._list.currentRow()

    def clear(self):
        self._list.clear()

    def count(self) -> int:
        return self._list.count()

    def set_item_status(self, row: int, text: str):
        item = self._list.item(row)
        if item:
            item.setText(text)


# ======================================================================
# Hộp thoại FFmpeg không tìm thấy
# ======================================================================
class FFmpegDialog(QDialog):
    """Hiển thị khi không tìm thấy FFmpeg, cho chọn thư mục thủ công."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("⚠ Không tìm thấy FFmpeg")
        self.setMinimumWidth(500)
        self.selected_path: Optional[str] = None

        lay = QVBoxLayout(self)

        msg = QLabel(
            "<h3>⚠ Không tìm thấy FFmpeg / ffprobe!</h3>"
            "<p>Chương trình cần <b>FFmpeg</b> để đọc thông tin và xử lý xóa logo trên video.</p>"
            "<p><b>Cách khắc phục đơn giản nhất:</b></p>"
            "<ul>"
            "<li>Đóng ứng dụng và chạy lại file <b>run.bat</b> (hoặc chạy lệnh <code>python download_ffmpeg.py</code>). Hệ thống sẽ tự động tải và cài đặt FFmpeg cho bạn.</li>"
            "<li>Hoặc tải thủ công từ <a href='https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'>Gyan.dev FFmpeg</a>, sau đó copy <code>ffmpeg.exe</code> và <code>ffprobe.exe</code> vào thư mục <code>ffmpeg/</code> cạnh ứng dụng.</li>"
            "</ul>"
            "<p>Nếu bạn đã có sẵn FFmpeg trên máy, hãy bấm nút chọn thư mục bên dưới:</p>"
        )
        msg.setWordWrap(True)
        msg.setOpenExternalLinks(True)
        lay.addWidget(msg)

        blay = QHBoxLayout()
        btn_browse = QPushButton("📂 Chọn thư mục chứa ffmpeg...")
        btn_browse.clicked.connect(self._browse)
        btn_close = QPushButton("Đóng")
        btn_close.clicked.connect(self.reject)
        blay.addWidget(btn_browse)
        blay.addStretch()
        blay.addWidget(btn_close)
        lay.addLayout(blay)

    def _browse(self):
        d = QFileDialog.getExistingDirectory(self, "Chọn thư mục chứa ffmpeg")
        if d:
            self.selected_path = d
            self.accept()
