"""Giao diện chính tối giản, tinh tế theo phong cách Đen - Vàng (đúng chuẩn ảnh tham khảo)."""

from __future__ import annotations

import os
import sys
from typing import List, Optional, Tuple

import cv2
import numpy as np
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QIcon, QPainter, QColor, QFont, QPen
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QSlider, QProgressBar,
    QFileDialog, QMessageBox, QApplication,
)

from core.ffmpeg_utils import find_ffmpeg, check_nvenc
from core.probe import probe_video, VideoInfo
from core.processor import read_frame_at, build_multi_delogo_cmd, build_multi_blur_cmd, rotate_frame
from ui.video_canvas import VideoCanvas
from workers import ProbeWorker, FrameWorker, ExportWorker


VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".flv", ".ts")


class IconCardWidget(QWidget):
    """Widget hiển thị icon khung chữ nhật vàng nét đứt + con trỏ chuột giống hệt ảnh mẫu."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(120)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self.width() / 2.0
        cy = self.height() / 2.0

        # Vẽ hình chữ nhật nét vàng
        rw, rh = 54, 40
        rx = cx - rw / 2.0
        ry = cy - rh / 2.0

        pen = QPen(QColor("#fcd535"), 1.8)
        p.setPen(pen)
        p.setBrush(QColor(252, 213, 53, 20))
        p.drawRect(rx, ry, rw, rh)

        # Vẽ dấu '+' ở tâm hình chữ nhật
        p.setPen(QPen(QColor("#fcd535"), 2))
        p.drawLine(int(cx - 5), int(cy), int(cx + 5), int(cy))
        p.drawLine(int(cx), int(cy - 5), int(cx), int(cy + 5))

        # Vẽ con trỏ chuột màu vàng ở góc dưới bên phải hình chữ nhật
        px = rx + rw - 2
        py = ry + rh - 2
        p.setPen(QPen(QColor("#fcd535"), 1.5))
        p.setBrush(QColor("#fcd535"))
        # Tam giác con trỏ
        cursor_poly = [
            (px, py), (px + 12, py + 8), (px + 7, py + 10),
            (px + 10, py + 16), (px + 7, py + 17), (px + 4, py + 11),
            (px, py + 14)
        ]
        from PySide6.QtGui import QPolygonF
        from PySide6.QtCore import QPointF
        poly = QPolygonF([QPointF(x, y) for x, y in cursor_poly])
        p.drawPolygon(poly)


class MainWindow(QMainWindow):
    """Cửa sổ chính của ứng dụng - phong cách tối giản tuyệt đối."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("mtr-remove-logo-video")
        self.resize(1100, 680)
        self.setAcceptDrops(True)

        self._ffmpeg_path: Optional[str] = None
        self._ffprobe_path: Optional[str] = None
        self._nvenc_available = False

        self._video_path: Optional[str] = None
        self._video_info: Optional[VideoInfo] = None
        self._current_ts = 0.0

        self._probe_worker: Optional[ProbeWorker] = None
        self._frame_worker: Optional[FrameWorker] = None
        self._export_worker: Optional[ExportWorker] = None
        self._is_applied = False

        # Trạng thái phát video (Playback)
        self._is_playing = False
        self._play_cap: Optional[cv2.VideoCapture] = None
        self._play_timer = QTimer(self)
        self._play_timer.timeout.connect(self._on_play_tick)

        self._init_ui()
        self._setup_ffmpeg()

    # ==================================================================
    # Khởi tạo giao diện
    # ==================================================================
    def _init_ui(self):
        # Màn hình làm việc trực tiếp (Single screen)
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)

        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # ---- Sidebar bên trái ----
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        s_layout = QVBoxLayout(sidebar)
        s_layout.setContentsMargins(20, 24, 20, 24)
        s_layout.setSpacing(20)

        # Tiêu đề bên trái (không icon)
        self._lbl_title = QLabel("Xóa logo")
        self._lbl_title.setObjectName("title_label")
        s_layout.addWidget(self._lbl_title)

        # Card hướng dẫn trực quan
        card = QWidget()
        card.setObjectName("instruction_card")
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(16, 20, 16, 20)
        c_layout.setSpacing(12)

        icon_card = IconCardWidget()
        self._lbl_hint = QLabel("Chọn một hoặc nhiều vùng bạn muốn\nloại bỏ khỏi video của mình")
        self._lbl_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_hint.setStyleSheet("color: #b0b0b8; line-height: 1.4; font-size: 13px;")

        c_layout.addWidget(icon_card)
        c_layout.addWidget(self._lbl_hint)
        s_layout.addWidget(card)

        # Nhãn trạng thái số vùng đang chọn
        self._lbl_count = QLabel("Chưa chọn vùng nào")
        self._lbl_count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_count.setStyleSheet("color: #888888; font-size: 13px;")
        s_layout.addWidget(self._lbl_count)

        s_layout.addStretch()

        # Thanh tiến trình xuất (ẩn khi bình thường)
        self._progress_bar = QProgressBar()
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setVisible(False)
        self._lbl_progress_txt = QLabel("")
        self._lbl_progress_txt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._lbl_progress_txt.setStyleSheet("color: #aaaaaa; font-size: 12px;")
        self._lbl_progress_txt.setVisible(False)
        s_layout.addWidget(self._lbl_progress_txt)
        s_layout.addWidget(self._progress_bar)

        # 2 nút bấm dưới cùng: [ Hủy bỏ ] và [ Áp dụng ] (không icon)
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(10)

        self._btn_cancel = QPushButton("Hủy bỏ")
        self._btn_cancel.setObjectName("secondary_btn")
        self._btn_cancel.clicked.connect(self._on_cancel_clicked)

        self._btn_apply = QPushButton("Áp dụng")
        self._btn_apply.setObjectName("primary_btn")
        self._btn_apply.clicked.connect(self._on_apply_clicked)

        btn_layout.addWidget(self._btn_cancel, 1)
        btn_layout.addWidget(self._btn_apply, 1)
        s_layout.addLayout(btn_layout)

        main_layout.addWidget(sidebar)

        # ---- Khung hiển thị Video bên phải ----
        right_container = QWidget()
        r_layout = QVBoxLayout(right_container)
        r_layout.setContentsMargins(14, 12, 14, 12)
        r_layout.setSpacing(10)

        # Top Bar: Tên video bên trái + Nút "Tải video lên" ở góc trên bên phải
        top_bar = QWidget()
        top_layout = QHBoxLayout(top_bar)
        top_layout.setContentsMargins(2, 0, 2, 0)
        top_layout.setSpacing(10)

        self._lbl_video_name = QLabel("")
        self._lbl_video_name.setStyleSheet("color: #888899; font-size: 13px; font-weight: 500;")

        self._btn_upload = QPushButton("Tải video lên")
        self._btn_upload.setObjectName("upload_btn")
        self._btn_upload.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_upload.clicked.connect(self._browse_video)

        top_layout.addWidget(self._lbl_video_name, 1)
        top_layout.addWidget(self._btn_upload, 0, Qt.AlignmentFlag.AlignRight)
        r_layout.addWidget(top_bar)

        # Video Canvas
        self._canvas = VideoCanvas(self)
        self._canvas.regions_changed.connect(self._on_regions_changed)
        r_layout.addWidget(self._canvas, 1)

        # Timeline Bar bên dưới video (chỉ giữ Play, Slider, Time - đã bỏ 2 nút tua)
        tl_bar = QWidget()
        tl_layout = QHBoxLayout(tl_bar)
        tl_layout.setContentsMargins(4, 0, 4, 4)
        tl_layout.setSpacing(10)

        # Nút Play/Pause
        self._btn_play = QPushButton("▶")
        self._btn_play.setObjectName("primary_btn")
        self._btn_play.setFixedSize(40, 32)
        self._btn_play.setToolTip("Phát / Tạm dừng video (Phím Space)")
        self._btn_play.clicked.connect(self._toggle_play)
        self._btn_play.setEnabled(False)

        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(0, 1000)
        self._slider.setValue(0)
        self._slider.setEnabled(False)
        self._slider.sliderMoved.connect(self._on_slider_moved)

        self._lbl_time = QLabel("00:00 / 00:00")
        self._lbl_time.setStyleSheet("color: #aaaaaa; font-family: monospace; font-size: 13px; font-weight: 500;")

        tl_layout.addWidget(self._btn_play)
        tl_layout.addWidget(self._slider, 1)
        tl_layout.addWidget(self._lbl_time)

        r_layout.addWidget(tl_bar)
        main_layout.addWidget(right_container, 1)

    # ==================================================================
    # Cấu hình FFmpeg
    # ==================================================================
    def _setup_ffmpeg(self):
        ff, fp = find_ffmpeg()
        self._ffmpeg_path = ff
        self._ffprobe_path = fp
        self._nvenc_available = False

    # ==================================================================
    # Chọn & Mở video
    # ==================================================================
    def _browse_video(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Chọn video", "",
            "Video Files (*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.flv *.ts);;Tất cả file (*.*)"
        )
        if file_path:
            self.load_video(file_path)

    def load_video(self, file_path: str):
        if not os.path.isfile(file_path):
            QMessageBox.critical(self, "Lỗi", f"File không tồn tại:\n{file_path}")
            return
        if not self._ffprobe_path:
            self._setup_ffmpeg()
            if not self._ffprobe_path:
                from ui.widgets import FFmpegDialog
                dlg = FFmpegDialog(self)
                if dlg.exec() and dlg.selected_path:
                    ff, fp = find_ffmpeg(dlg.selected_path)
                    if ff and fp:
                        self._ffmpeg_path = ff
                        self._ffprobe_path = fp
                if not self._ffprobe_path:
                    return

        self._video_path = file_path
        self._lbl_video_name.setText(os.path.basename(file_path))
        self._canvas.clear_all_regions()
        self._is_applied = False
        self._canvas.set_applied(False)
        self._btn_apply.setText("Áp dụng")
        self._btn_cancel.setText("Hủy bỏ")
        self._btn_play.setEnabled(True)
        self._slider.setEnabled(True)

        # Đọc metadata
        self._probe_worker = ProbeWorker(self._ffprobe_path, file_path, self)
        self._probe_worker.result_ready.connect(self._on_probe_ready)
        self._probe_worker.error_occurred.connect(self._on_probe_error)
        self._probe_worker.start()

    def _on_probe_ready(self, info: VideoInfo):
        self._video_info = info
        self._canvas.set_video_size(info.display_width, info.display_height)

        # Cài đặt timeline
        self._slider.blockSignals(True)
        self._slider.setRange(0, max(1, int(info.duration * 10)))
        self._slider.setValue(0)
        self._slider.blockSignals(False)

        self._current_ts = 0.0
        self._update_time_label()

        # Hiển thị frame đầu tiên
        self._request_frame(0.0)

    def _on_probe_error(self, err_msg: str):
        QMessageBox.critical(self, "Lỗi đọc video", f"Không thể đọc thông tin video:\n{err_msg}")

    # ==================================================================
    # Phát video (Playback) & Điều hướng khung hình
    # ==================================================================
    def _toggle_play(self):
        if not self._video_path or not self._video_info:
            return
        if self._is_playing:
            self._stop_play()
        else:
            self._start_play()

    def _start_play(self):
        if not self._video_path or not self._video_info:
            return

        # Nếu đã ở cuối video thì quay về đầu
        if self._current_ts >= self._video_info.duration - 0.2:
            self._current_ts = 0.0

        if self._play_cap is None or not self._play_cap.isOpened():
            self._play_cap = cv2.VideoCapture(self._video_path)
            if not self._play_cap.isOpened():
                self._play_cap = cv2.VideoCapture(self._video_path, cv2.CAP_FFMPEG)

        if self._play_cap and self._play_cap.isOpened():
            self._play_cap.set(cv2.CAP_PROP_POS_MSEC, self._current_ts * 1000.0)

        fps = self._video_info.fps if self._video_info.fps > 0 else 30.0
        interval = max(15, int(1000.0 / fps))
        self._play_timer.start(interval)
        self._is_playing = True
        self._btn_play.setText("⏸")
        self._btn_play.setToolTip("Tạm dừng (Phím Space)")

    def _stop_play(self):
        self._play_timer.stop()
        self._is_playing = False
        self._btn_play.setText("▶")
        self._btn_play.setToolTip("Phát xem video (Phím Space)")

    def _on_play_tick(self):
        if not self._play_cap or not self._play_cap.isOpened() or not self._video_info:
            self._stop_play()
            return

        ok, frame = self._play_cap.read()
        if not ok or frame is None:
            self._stop_play()
            return

        if self._video_info.rotation != 0:
            frame = rotate_frame(frame, self._video_info.rotation)

        self._canvas.set_frame(frame)
        self._current_ts += 1.0 / self._video_info.fps

        if self._current_ts >= self._video_info.duration:
            self._current_ts = self._video_info.duration
            self._stop_play()

        self._slider.blockSignals(True)
        self._slider.setValue(int(self._current_ts * 10))
        self._slider.blockSignals(False)
        self._update_time_label()

    def _request_frame(self, ts: float):
        if not self._video_path or not self._video_info:
            return
        ts = max(0.0, min(ts, self._video_info.duration))
        self._current_ts = ts

        self._frame_worker = FrameWorker(
            self._video_path, ts, self._video_info.rotation, self
        )
        self._frame_worker.frame_ready.connect(lambda frame, _: self._canvas.set_frame(frame))
        self._frame_worker.start()

    def _on_slider_moved(self, val: int):
        if not self._video_info:
            return
        if self._is_playing:
            self._stop_play()
        ts = val / 10.0
        self._current_ts = ts
        if self._play_cap and self._play_cap.isOpened():
            self._play_cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)
        self._update_time_label()
        self._request_frame(ts)

    def _step_time(self, delta: float):
        if not self._video_info:
            return
        if self._is_playing:
            self._stop_play()
        new_ts = max(0.0, min(self._video_info.duration, self._current_ts + delta))
        self._slider.setValue(int(new_ts * 10))
        self._on_slider_moved(int(new_ts * 10))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Space:
            self._toggle_play()
            return
        super().keyPressEvent(event)

    def _update_time_label(self):
        if not self._video_info:
            self._lbl_time.setText("00:00 / 00:00")
            return
        cur_m, cur_s = divmod(int(self._current_ts), 60)
        tot_m, tot_s = divmod(int(self._video_info.duration), 60)
        self._lbl_time.setText(f"{cur_m:02d}:{cur_s:02d} / {tot_m:02d}:{tot_s:02d}")

    # ==================================================================
    # Cập nhật số lượng vùng chọn
    # ==================================================================
    def _on_regions_changed(self, count: int):
        if count == 0:
            self._lbl_count.setText("Chưa chọn vùng nào")
            self._lbl_count.setStyleSheet("color: #888888; font-size: 13px;")
        elif count == 1:
            self._lbl_count.setText("Đã chọn: 1 vùng logo")
            self._lbl_count.setStyleSheet("color: #fcd535; font-size: 13px; font-weight: 500;")
        else:
            self._lbl_count.setText(f"Đã chọn: {count} vùng logo")
            self._lbl_count.setStyleSheet("color: #fcd535; font-size: 13px; font-weight: 500;")

    # ==================================================================
    # Xử lý nút Hủy & Áp dụng / Xuất video (Quy trình 2 bước)
    # ==================================================================
    def _on_cancel_clicked(self):
        # 1. Nếu đang trong tiến trình xuất video -> Dừng lại
        if self._export_worker and self._export_worker.isRunning():
            self._export_worker.cancel()
            self._set_exporting_ui(False)
            return

        # 2. Nếu đang ở trạng thái đã Áp dụng -> Quay về chế độ Chỉnh sửa lại
        if self._is_applied:
            self._is_applied = False
            self._canvas.set_applied(False)
            self._btn_apply.setText("Áp dụng")
            self._btn_cancel.setText("Hủy bỏ")
            self._on_regions_changed(len(self._canvas.get_regions()))
            return

        # 3. Nếu chưa áp dụng -> Xóa toàn bộ các vùng chọn
        self._canvas.clear_all_regions()

    def _on_apply_clicked(self):
        if not self._video_path or not self._video_info:
            QMessageBox.information(
                self, "Chưa có video",
                "Vui lòng bấm 'Tải video lên' hoặc kéo thả video vào trước khi áp dụng."
            )
            return

        regions = self._canvas.get_regions()
        if not regions:
            QMessageBox.information(
                self, "Chưa chọn vùng",
                "Vui lòng dùng chuột kéo chọn ít nhất 1 vùng logo cần xóa trên video."
            )
            return

        # BƯỚC 1: Nếu chưa Áp dụng -> Áp dụng xóa logo lên video xem trước
        if not self._is_applied:
            self._is_applied = True
            self._canvas.set_applied(True)
            self._btn_apply.setText("Xuất video")
            self._btn_cancel.setText("Chỉnh sửa lại")
            n = len(regions)
            self._lbl_count.setText(f"Đã áp dụng xóa {n} vùng logo")
            self._lbl_count.setStyleSheet("color: #4cd964; font-size: 13px; font-weight: bold;")
            return

        # BƯỚC 2: Nếu đã Áp dụng -> Bắt đầu chọn nơi lưu và Xuất video
        if not self._video_path or not self._video_info or not self._ffmpeg_path:
            return

        # Gợi ý tên file xuất
        dir_name = os.path.dirname(self._video_path)
        base, _ = os.path.splitext(os.path.basename(self._video_path))
        default_out = os.path.join(dir_name, f"{base}_no_logo.mp4")

        out_path, _ = QFileDialog.getSaveFileName(
            self, "Lưu video đã xóa logo", default_out,
            "MP4 Video (*.mp4);;MKV Video (*.mkv);;Tất cả file (*.*)"
        )
        if not out_path:
            return

        # Đảm bảo file luôn có phần mở rộng .mp4 nếu người dùng không gõ đuôi
        root, ext = os.path.splitext(out_path)
        if not ext:
            out_path = root + ".mp4"

        # Bắt đầu xuất video (Mặc định chuẩn 123Apps không lộ viền)
        self._set_exporting_ui(True)

        self._export_worker = ExportWorker(self)
        self._export_worker.setup(
            ffmpeg_path=self._ffmpeg_path,
            info=self._video_info,
            mode="delogo",
            x=regions[0][0], y=regions[0][1], w=regions[0][2], h=regions[0][3],
            band=1, mask_expand=2, feather=5, inpaint_radius=5, algorithm="telea",
            encoder="libx264", crf=17, use_nvenc=False,
            output_path=out_path,
            regions=regions,
        )
        cmd = build_multi_delogo_cmd(
            self._ffmpeg_path, self._video_info, self._video_path, out_path,
            regions=regions,
            encoder="libx264", crf=17, use_nvenc=False,
        )
        self._export_worker._run_delogo_cmd = cmd

        self._export_worker.progress_updated.connect(self._on_export_progress)
        self._export_worker.export_finished.connect(self._on_export_finished)
        self._export_worker.error_occurred.connect(self._on_export_error)
        self._export_worker.start()

    def _set_exporting_ui(self, exporting: bool):
        self._progress_bar.setVisible(exporting)
        self._progress_bar.setValue(0)
        self._lbl_progress_txt.setVisible(exporting)
        self._lbl_progress_txt.setText("Đang xử lý..." if exporting else "")

        self._btn_apply.setEnabled(not exporting)
        self._btn_cancel.setText("Dừng lại" if exporting else "Hủy bỏ")
        self._btn_upload.setEnabled(not exporting)
        self._slider.setEnabled(not exporting)

    def _on_export_progress(self, pct: int):
        self._progress_bar.setValue(pct)
        self._lbl_progress_txt.setText(f"Đang xuất video: {pct}%")

    def _on_export_finished(self, out_path: str):
        self._set_exporting_ui(False)

        ans = QMessageBox.information(
            self, "Xuất thành công",
            f"Video đã được xóa logo thành công tại:\n{out_path}\n\nBạn có muốn mở xem video ngay?",
            QMessageBox.StandardButton.Open | QMessageBox.StandardButton.Ok,
            QMessageBox.StandardButton.Open
        )
        if ans == QMessageBox.StandardButton.Open:
            if sys.platform == "win32":
                os.startfile(out_path)
            else:
                import subprocess
                subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", out_path])

    def _on_export_error(self, err_msg: str):
        self._set_exporting_ui(False)
        QMessageBox.critical(self, "Lỗi xuất video", f"Không thể xuất video:\n{err_msg}")

    # ==================================================================
    # Drag & Drop trực tiếp
    # ==================================================================
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            if any(os.path.splitext(u.toLocalFile())[1].lower() in VIDEO_EXTS for u in urls):
                event.acceptProposedAction()
                return
        event.ignore()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        valid = [
            u.toLocalFile() for u in urls
            if os.path.splitext(u.toLocalFile())[1].lower() in VIDEO_EXTS
        ]
        if valid:
            self.load_video(valid[0])

    def closeEvent(self, event):
        self._stop_play()
        if self._play_cap:
            self._play_cap.release()
            self._play_cap = None
        if self._export_worker and self._export_worker.isRunning():
            self._export_worker.cancel()
            self._export_worker.wait(1500)
        event.accept()
