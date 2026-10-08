"""Quản lý keyframe cho logo di chuyển – nội suy tuyến tính vị trí/kích thước."""

from dataclasses import dataclass
from typing import List, Optional, Tuple


@dataclass
class Keyframe:
    """Một keyframe: thời điểm (giây) + vùng chọn (pixel video gốc)."""
    timestamp: float
    x: int
    y: int
    w: int
    h: int

    def as_tuple(self) -> Tuple[int, int, int, int]:
        return (self.x, self.y, self.w, self.h)


class KeyframeManager:
    """Danh sách keyframe có sắp xếp + nội suy tuyến tính."""

    def __init__(self):
        self.keyframes: List[Keyframe] = []

    # ---- CRUD ----
    def add(self, timestamp: float, x: int, y: int, w: int, h: int):
        """Thêm hoặc cập nhật keyframe (trùng ±0.01 s thì cập nhật)."""
        for kf in self.keyframes:
            if abs(kf.timestamp - timestamp) < 0.01:
                kf.x, kf.y, kf.w, kf.h = x, y, w, h
                return
        self.keyframes.append(Keyframe(timestamp, x, y, w, h))
        self.keyframes.sort(key=lambda k: k.timestamp)

    def remove(self, index: int):
        if 0 <= index < len(self.keyframes):
            self.keyframes.pop(index)

    def update(self, index: int, x: int, y: int, w: int, h: int):
        if 0 <= index < len(self.keyframes):
            kf = self.keyframes[index]
            kf.x, kf.y, kf.w, kf.h = x, y, w, h

    def clear(self):
        self.keyframes.clear()

    def count(self) -> int:
        return len(self.keyframes)

    # ---- Nội suy ----
    def get_region_at(self, timestamp: float) -> Optional[Tuple[int, int, int, int]]:
        """Nội suy tuyến tính vùng chọn tại *timestamp* (giây).

        - Trước keyframe đầu → dùng keyframe đầu.
        - Sau keyframe cuối  → dùng keyframe cuối.
        - Ở giữa             → lerp giữa hai keyframe liền kề.
        Trả về ``(x, y, w, h)`` hoặc ``None`` nếu chưa có keyframe.
        """
        n = len(self.keyframes)
        if n == 0:
            return None
        if n == 1:
            return self.keyframes[0].as_tuple()

        if timestamp <= self.keyframes[0].timestamp:
            return self.keyframes[0].as_tuple()
        if timestamp >= self.keyframes[-1].timestamp:
            return self.keyframes[-1].as_tuple()

        for i in range(n - 1):
            kf1 = self.keyframes[i]
            kf2 = self.keyframes[i + 1]
            if kf1.timestamp <= timestamp <= kf2.timestamp:
                dt = kf2.timestamp - kf1.timestamp
                if dt < 1e-6:
                    return kf1.as_tuple()
                t = (timestamp - kf1.timestamp) / dt          # 0 → 1
                x = round(kf1.x + (kf2.x - kf1.x) * t)
                y = round(kf1.y + (kf2.y - kf1.y) * t)
                w = round(kf1.w + (kf2.w - kf1.w) * t)
                h = round(kf1.h + (kf2.h - kf1.h) * t)
                return (x, y, w, h)

        return self.keyframes[-1].as_tuple()
