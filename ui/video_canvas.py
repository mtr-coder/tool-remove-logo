"""Canvas hiển thị video, hỗ trợ vẽ nhiều vùng chọn logo (viền vàng, nút x xóa nhanh, làm mờ xem trước)."""

from __future__ import annotations

import math
from typing import List, Optional, Tuple

import cv2
import numpy as np
from PySide6.QtCore import Qt, Signal, QRectF, QPointF
from PySide6.QtGui import (
    QImage, QPixmap, QPainter, QPen, QColor, QBrush, QCursor, QFont,
)
from PySide6.QtWidgets import QWidget


HANDLE_SIZE = 7          # Bán kính điểm neo
BTN_DEL_RADIUS = 10      # Bán kính nút (X)
MIN_BOX_PX = 8           # Kích thước tối thiểu vùng chọn (video px)

COLOR_YELLOW = QColor("#fcd535")
COLOR_YELLOW_BG = QColor(252, 213, 53, 30)
COLOR_TEXT_BG = QColor(0, 0, 0, 160)


class VideoCanvas(QWidget):
    """Widget hiển thị video và quản lý nhiều vùng chọn logo viền vàng."""

    regions_changed = Signal(int)   # Phát ra số lượng vùng hiện có

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 300)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._frame_bgr: Optional[np.ndarray] = None
        self._pixmap: Optional[QPixmap] = None
        self._video_w = 0
        self._video_h = 0

        # Danh sách vùng chọn (tọa độ pixel video, QRectF)
        self._regions: List[QRectF] = []
        self._active_idx: int = -1

        # Trạng thái chuột & chế độ Áp dụng
        self._applied = False
        self._mode: str = "idle"       # "idle", "drawing", "moving", "resizing"
        self._active_handle: str = ""   # "tl", "tr", "bl", "br"
        self._drag_start_pos = QPointF()
        self._drag_orig_box = QRectF()

    # ==================================================================
    # Public API
    # ==================================================================
    def set_applied(self, applied: bool):
        """Khóa hoặc mở khóa trạng thái đã áp dụng xóa logo."""
        self._applied = applied
        self._active_idx = -1
        self.update()
    def set_frame(self, frame: np.ndarray):
        """Cập nhật khung hình BGR hiển thị."""
        self._frame_bgr = frame.copy()
        h, w = frame.shape[:2]
        self._video_w = w
        self._video_h = h
        self._update_pixmap_with_blur()

    def set_video_size(self, w: int, h: int):
        self._video_w = w
        self._video_h = h

    def get_regions(self) -> List[Tuple[int, int, int, int]]:
        """Trả về danh sách các vùng (x, y, w, h) tọa độ video pixel."""
        res = []
        for r in self._regions:
            x = max(0, round(r.x()))
            y = max(0, round(r.y()))
            w = max(MIN_BOX_PX, round(r.width()))
            h = max(MIN_BOX_PX, round(r.height()))
            if self._video_w > 0:
                x = min(x, self._video_w - 2)
                w = min(w, self._video_w - x)
            if self._video_h > 0:
                y = min(y, self._video_h - 2)
                h = min(h, self._video_h - y)
            res.append((x, y, max(2, w), max(2, h)))
        return res

    def clear_all_regions(self):
        """Xóa toàn bộ các vùng chọn."""
        self._regions.clear()
        self._active_idx = -1
        self._update_pixmap_with_blur()
        self.regions_changed.emit(0)

    # ==================================================================
    # Tính toán kích thước & Tọa độ
    # ==================================================================
    def _frame_rect_on_widget(self) -> QRectF:
        """Tính toán hình chữ nhật hiển thị video vừa vặn trong widget (Fit mode)."""
        if self._video_w <= 0 or self._video_h <= 0:
            return QRectF()
        ww, wh = self.width(), self.height()
        scale = min(ww / self._video_w, wh / self._video_h)
        dw = self._video_w * scale
        dh = self._video_h * scale
        dx = (ww - dw) / 2.0
        dy = (wh - dh) / 2.0
        return QRectF(dx, dy, dw, dh)

    def _video_to_widget_rect(self, vr: QRectF, fr: QRectF) -> QRectF:
        scale = fr.width() / self._video_w
        return QRectF(
            fr.left() + vr.x() * scale,
            fr.top() + vr.y() * scale,
            vr.width() * scale,
            vr.height() * scale
        )

    def _widget_to_video_point(self, pt: QPointF, fr: QRectF) -> QPointF:
        scale = fr.width() / self._video_w
        return QPointF(
            (pt.x() - fr.left()) / scale,
            (pt.y() - fr.top()) / scale
        )

    def _get_del_btn_center(self, wr: QRectF) -> QPointF:
        """Tâm của nút (X) tròn ở góc trên bên trái vùng chọn."""
        return QPointF(wr.left(), wr.top())

    # ==================================================================
    # Hiệu ứng làm mờ xem trước (Blur preview)
    # ==================================================================
    def _update_pixmap_with_blur(self):
        """Tạo ảnh pixmap với các vùng chọn đã được làm mờ xem trước."""
        if self._frame_bgr is None:
            self._pixmap = None
            self.update()
            return

        display_frame = self._frame_bgr.copy()
        fh, fw = display_frame.shape[:2]

        # Áp dụng hiệu ứng xóa vào từng vùng chọn
        for r in self._regions:
            x1 = max(0, int(r.x()))
            y1 = max(0, int(r.y()))
            x2 = min(fw, int(r.right()))
            y2 = min(fh, int(r.bottom()))
            rw = x2 - x1
            rh = y2 - y1
            if rw > 2 and rh > 2:
                # Thuật toán chuẩn 123Apps: Bilinear Border Interpolation (Nội suy từ 4 mép viền ngoài)
                # Lấy màu sắc trực tiếp từ các pixel ngay sát mép ngoài của vùng chọn (top, bottom, left, right)
                # - Tại mép viền: Màu sắc trùng khít 100% với pixel bên ngoài -> HOÀN TOÀN KHÔNG THẤY VIỀN!
                # - Ở bên trong: Chữ màu trắng và logo bị loại bỏ 100%, nội suy liền mạch tuyệt đối như Web 123APPS
                y_top = max(0, y1 - 1)
                y_bot = min(fh - 1, y2)
                x_left = max(0, x1 - 1)
                x_right = min(fw - 1, x2)

                top = display_frame[y_top, x1:x2, :].astype(np.float32)       # (rw, 3)
                bottom = display_frame[y_bot, x1:x2, :].astype(np.float32)    # (rw, 3)
                left = display_frame[y1:y2, x_left, :].astype(np.float32)     # (rh, 3)
                right = display_frame[y1:y2, x_right, :].astype(np.float32)   # (rh, 3)

                dy = np.linspace(0.0, 1.0, rh, dtype=np.float32)[:, None, None]  # (rh, 1, 1)
                dx = np.linspace(0.0, 1.0, rw, dtype=np.float32)[None, :, None]  # (1, rw, 1)

                v_interp = (1.0 - dy) * top[None, :, :] + dy * bottom[None, :, :]
                h_interp = (1.0 - dx) * left[:, None, :] + dx * right[:, None, :]

                total = float(rw + rh)
                wy = rw / total
                wx = rh / total

                interp = wy * v_interp + wx * h_interp
                display_frame[y1:y2, x1:x2] = np.clip(interp, 0, 255).astype(np.uint8)

        # Chuyển đổi sang QPixmap
        rgb = cv2.cvtColor(display_frame, cv2.COLOR_BGR2RGB)
        img = QImage(rgb.data, fw, fh, fw * 3, QImage.Format.Format_RGB888).copy()
        self._pixmap = QPixmap.fromImage(img)
        self.update()

    # ==================================================================
    # Vẽ (Paint Event)
    # ==================================================================
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Nền tối
        p.fillRect(self.rect(), QColor("#111115"))

        fr = self._frame_rect_on_widget()
        if not fr.isValid() or self._pixmap is None:
            # Thông báo khi chưa mở video
            p.setPen(QColor("#777"))
            font = QFont()
            font.setPointSize(13)
            p.setFont(font)
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Kéo thả video vào đây hoặc bấm 'Tải video lên'")
            return

        # Vẽ video
        p.drawPixmap(fr.toRect(), self._pixmap)

        # Vẽ từng vùng chọn
        for i, vr in enumerate(self._regions):
            wr = self._video_to_widget_rect(vr, fr)
            is_active = (i == self._active_idx)

            if not self._applied:
                # Viền vàng sang trọng khi đang chọn vùng
                pen = QPen(COLOR_YELLOW, 2 if is_active else 1.5)
                p.setPen(pen)
                p.setBrush(COLOR_YELLOW_BG)
                p.drawRect(wr)

                # Vẽ 4 góc neo
                p.setBrush(COLOR_YELLOW)
                p.setPen(QPen(QColor("#000"), 1))
                corners = [wr.topLeft(), wr.topRight(), wr.bottomLeft(), wr.bottomRight()]
                for c in corners:
                    p.drawEllipse(c, HANDLE_SIZE // 2, HANDLE_SIZE // 2)

                # Vẽ nút (X) tròn ở góc trên bên trái
                btn_c = self._get_del_btn_center(wr)
                p.setBrush(COLOR_YELLOW)
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(btn_c, BTN_DEL_RADIUS, BTN_DEL_RADIUS)

                # Dấu ✕ đen bên trong
                p.setPen(QPen(QColor("#000"), 2))
                d = 4
                p.drawLine(int(btn_c.x() - d), int(btn_c.y() - d), int(btn_c.x() + d), int(btn_c.y() + d))
                p.drawLine(int(btn_c.x() + d), int(btn_c.y() - d), int(btn_c.x() - d), int(btn_c.y() + d))
            else:
                # Khi đã áp dụng: chỉ vẽ viền nét đứt thanh mảnh
                pen = QPen(QColor("#fcd535"), 1, Qt.PenStyle.DashLine)
                p.setPen(pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRect(wr)

    # ==================================================================
    # Xử lý chuột (Mouse Events)
    # ==================================================================
    def mousePressEvent(self, event):
        if self._applied:
            return
        if event.button() != Qt.MouseButton.LeftButton or not self._pixmap:
            return

        pos = event.position()
        fr = self._frame_rect_on_widget()
        if not fr.isValid():
            return

        # 1. Kiểm tra bấm trúng nút (X) của vùng nào không
        for i in reversed(range(len(self._regions))):
            wr = self._video_to_widget_rect(self._regions[i], fr)
            btn_c = self._get_del_btn_center(wr)
            dist = math.hypot(pos.x() - btn_c.x(), pos.y() - btn_c.y())
            if dist <= BTN_DEL_RADIUS + 3:
                self._regions.pop(i)
                self._active_idx = -1
                self._update_pixmap_with_blur()
                self.regions_changed.emit(len(self._regions))
                return

        # 2. Kiểm tra bấm trúng góc neo của vùng đang chọn
        if self._active_idx >= 0 and self._active_idx < len(self._regions):
            wr = self._video_to_widget_rect(self._regions[self._active_idx], fr)
            h = self._hit_handle(pos, wr)
            if h:
                self._mode = "resizing"
                self._active_handle = h
                self._drag_start_pos = pos
                self._drag_orig_box = QRectF(self._regions[self._active_idx])
                return

        # 3. Kiểm tra bấm trúng bên trong một vùng chọn để di chuyển
        for i in reversed(range(len(self._regions))):
            wr = self._video_to_widget_rect(self._regions[i], fr)
            if wr.contains(pos):
                self._active_idx = i
                self._mode = "moving"
                self._drag_start_pos = pos
                self._drag_orig_box = QRectF(self._regions[i])
                self.update()
                return

        # 4. Bấm vào khoảng trống trên video -> Bắt đầu vẽ vùng mới
        if fr.contains(pos):
            vpt = self._widget_to_video_point(pos, fr)
            new_r = QRectF(vpt.x(), vpt.y(), 1, 1)
            self._regions.append(new_r)
            self._active_idx = len(self._regions) - 1
            self._mode = "drawing"
            self._drag_start_pos = pos
            self.update()

    def mouseMoveEvent(self, event):
        if self._applied:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            return
        pos = event.position()
        fr = self._frame_rect_on_widget()
        if not fr.isValid() or self._pixmap is None:
            return

        scale = fr.width() / self._video_w

        if self._mode == "drawing" and self._active_idx >= 0:
            start_vpt = self._widget_to_video_point(self._drag_start_pos, fr)
            cur_vpt = self._widget_to_video_point(pos, fr)
            x1 = min(start_vpt.x(), cur_vpt.x())
            y1 = min(start_vpt.y(), cur_vpt.y())
            x2 = max(start_vpt.x(), cur_vpt.x())
            y2 = max(start_vpt.y(), cur_vpt.y())
            self._regions[self._active_idx] = QRectF(x1, y1, x2 - x1, y2 - y1)
            self.update()

        elif self._mode == "moving" and self._active_idx >= 0:
            dx = (pos.x() - self._drag_start_pos.x()) / scale
            dy = (pos.y() - self._drag_start_pos.y()) / scale
            orig = self._drag_orig_box
            new_x = max(0, min(self._video_w - orig.width(), orig.x() + dx))
            new_y = max(0, min(self._video_h - orig.height(), orig.y() + dy))
            self._regions[self._active_idx] = QRectF(new_x, new_y, orig.width(), orig.height())
            self.update()

        elif self._mode == "resizing" and self._active_idx >= 0:
            dx = (pos.x() - self._drag_start_pos.x()) / scale
            dy = (pos.y() - self._drag_start_pos.y()) / scale
            orig = self._drag_orig_box
            x, y, w, h = orig.x(), orig.y(), orig.width(), orig.height()

            if "l" in self._active_handle:
                x = min(orig.right() - MIN_BOX_PX, orig.x() + dx)
                w = orig.right() - x
            if "r" in self._active_handle:
                w = max(MIN_BOX_PX, orig.width() + dx)
            if "t" in self._active_handle:
                y = min(orig.bottom() - MIN_BOX_PX, orig.y() + dy)
                h = orig.bottom() - y
            if "b" in self._active_handle:
                h = max(MIN_BOX_PX, orig.height() + dy)

            self._regions[self._active_idx] = QRectF(x, y, w, h)
            self.update()

        else:
            # Cập nhật hình dáng con trỏ chuột
            self._update_cursor(pos, fr)

    def mouseReleaseEvent(self, event):
        if self._mode == "drawing":
            # Nếu vùng quá nhỏ thì hủy
            if self._active_idx >= 0:
                r = self._regions[self._active_idx]
                if r.width() < MIN_BOX_PX or r.height() < MIN_BOX_PX:
                    self._regions.pop(self._active_idx)
                    self._active_idx = -1

        self._mode = "idle"
        self._update_pixmap_with_blur()
        self.regions_changed.emit(len(self._regions))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            if 0 <= self._active_idx < len(self._regions):
                self._regions.pop(self._active_idx)
                self._active_idx = -1
                self._update_pixmap_with_blur()
                self.regions_changed.emit(len(self._regions))
        super().keyPressEvent(event)

    # ==================================================================
    # Helpers
    # ==================================================================
    def _hit_handle(self, pt: QPointF, wr: QRectF) -> str:
        corners = {
            "tl": wr.topLeft(), "tr": wr.topRight(),
            "bl": wr.bottomLeft(), "br": wr.bottomRight()
        }
        for hid, cpt in corners.items():
            if math.hypot(pt.x() - cpt.x(), pt.y() - cpt.y()) <= HANDLE_SIZE + 4:
                return hid
        return ""

    def _update_cursor(self, pos: QPointF, fr: QRectF):
        # Nút (X)
        for r in self._regions:
            wr = self._video_to_widget_rect(r, fr)
            btn_c = self._get_del_btn_center(wr)
            if math.hypot(pos.x() - btn_c.x(), pos.y() - btn_c.y()) <= BTN_DEL_RADIUS + 3:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
                return

        # Góc neo
        if 0 <= self._active_idx < len(self._regions):
            wr = self._video_to_widget_rect(self._regions[self._active_idx], fr)
            h = self._hit_handle(pos, wr)
            if h in ("tl", "br"):
                self.setCursor(Qt.CursorShape.SizeFDiagCursor)
                return
            elif h in ("tr", "bl"):
                self.setCursor(Qt.CursorShape.SizeBDiagCursor)
                return

        # Bên trong vùng
        for r in self._regions:
            wr = self._video_to_widget_rect(r, fr)
            if wr.contains(pos):
                self.setCursor(Qt.CursorShape.SizeAllCursor)
                return

        # Khoảng trống trên video
        if fr.contains(pos):
            self.setCursor(Qt.CursorShape.CrossCursor)
            return

        self.setCursor(Qt.CursorShape.ArrowCursor)
