"""Các QThread worker – mọi tác vụ nặng chạy ở đây, giao tiếp bằng Signal."""

import os
import sys
import time
import subprocess
import threading
import tempfile
import re
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np
from PySide6.QtCore import QThread, Signal, QMutex

from core.ffmpeg_utils import creation_flags, can_copy_audio
from core.probe import probe_video, VideoInfo
from core.processor import (
    read_frame_at, rotate_frame, inpaint_region,
    build_delogo_cmd, build_pipe_encode_cmd,
    ensure_even, pad_frame,
)
from core.keyframes import KeyframeManager


# ======================================================================
# Probe
# ======================================================================
class ProbeWorker(QThread):
    """Đọc thông tin video (ffprobe) ở luồng nền."""
    result_ready = Signal(object)   # VideoInfo
    error_occurred = Signal(str)

    def __init__(self, ffprobe_path: str, video_path: str, parent=None):
        super().__init__(parent)
        self._ffprobe = ffprobe_path
        self._path = video_path

    def run(self):
        try:
            info = probe_video(self._ffprobe, self._path)
            self.result_ready.emit(info)
        except Exception as e:
            self.error_occurred.emit(str(e))


# ======================================================================
# Frame extract
# ======================================================================
class FrameWorker(QThread):
    """Trích xuất một khung hình tại thời điểm cho trước."""
    frame_ready = Signal(object, float)   # ndarray, timestamp
    error_occurred = Signal(str)

    def __init__(self, video_path: str, timestamp: float, rotation: int = 0, parent=None):
        super().__init__(parent)
        self._path = video_path
        self._ts = timestamp
        self._rot = rotation

    def run(self):
        try:
            frame = read_frame_at(self._path, self._ts, self._rot)
            self.frame_ready.emit(frame, self._ts)
        except Exception as e:
            self.error_occurred.emit(str(e))


# ======================================================================
# NVENC check
# ======================================================================
class NvencCheckWorker(QThread):
    """Kiểm tra h264_nvenc có sẵn không."""
    result_ready = Signal(bool)

    def __init__(self, ffmpeg_path: str, parent=None):
        super().__init__(parent)
        self._ff = ffmpeg_path

    def run(self):
        from core.ffmpeg_utils import check_nvenc
        self.result_ready.emit(check_nvenc(self._ff))


# ======================================================================
# Preview
# ======================================================================
class PreviewWorker(QThread):
    """Tạo đoạn xem thử 3 giây (cả bản gốc và bản đã xử lý)."""
    progress_updated = Signal(int)
    preview_ready = Signal(str, str, float)   # orig_path, proc_path, fps
    error_occurred = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cancelled = False

    def setup(self, *, ffmpeg_path: str, info: VideoInfo,
              mode: str,                        # "delogo" hoặc "inpaint"
              x: int, y: int, w: int, h: int,
              band: int, mask_expand: int, feather: int,
              inpaint_radius: int, algorithm: str,
              encoder: str, crf: int, use_nvenc: bool,
              center_time: float,
              keyframe_mgr: Optional[KeyframeManager] = None,
              temp_dir: str = ""):
        self.c = {
            "ffmpeg": ffmpeg_path, "info": info, "mode": mode,
            "x": x, "y": y, "w": w, "h": h,
            "band": band, "mask_expand": mask_expand,
            "feather": feather, "inpaint_radius": inpaint_radius,
            "algorithm": algorithm, "encoder": encoder,
            "crf": crf, "use_nvenc": use_nvenc,
            "center": center_time, "kf_mgr": keyframe_mgr,
            "temp_dir": temp_dir,
        }
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        c = self.c
        info: VideoInfo = c["info"]
        dur = 3.0
        start = max(0.0, c["center"] - 1.5)
        if start + dur > info.duration:
            start = max(0.0, info.duration - dur)
            dur = info.duration - start

        td = c["temp_dir"] or tempfile.gettempdir()
        orig_out = os.path.join(td, "_preview_orig.mp4")
        proc_out = os.path.join(td, "_preview_proc.mp4")

        try:
            # ---- Trích clip gốc ----
            cmd_orig = [
                c["ffmpeg"], "-y", "-hide_banner",
                "-ss", str(round(start, 3)),
                "-i", info.path,
                "-t", str(round(dur, 3)),
                "-c:v", "libx264", "-crf", "18", "-preset", "ultrafast",
                "-pix_fmt", "yuv420p", "-an", orig_out,
            ]
            subprocess.run(cmd_orig, capture_output=True, timeout=60,
                           creationflags=creation_flags())
            self.progress_updated.emit(10)
            if self._cancelled:
                return

            # ---- Xử lý ----
            if c["mode"] == "delogo":
                cmd_proc = build_delogo_cmd(
                    c["ffmpeg"], info, info.path, proc_out,
                    c["x"], c["y"], c["w"], c["h"],
                    band=c["band"], encoder=c["encoder"],
                    crf=c["crf"], use_nvenc=c["use_nvenc"],
                    start_time=start, duration=dur,
                )
                # Bỏ audio cho preview
                if "-c:a" in cmd_proc:
                    idx = cmd_proc.index("-c:a")
                    cmd_proc[idx:idx+2] = ["-an"]
                subprocess.run(cmd_proc, capture_output=True, timeout=120,
                               creationflags=creation_flags())
            else:
                self._inpaint_preview(start, dur, proc_out)

            self.progress_updated.emit(100)
            if self._cancelled:
                return

            self.preview_ready.emit(orig_out, proc_out, info.fps)

        except Exception as e:
            self.error_occurred.emit(f"Lỗi tạo xem thử: {e}")

    def _inpaint_preview(self, start: float, dur: float, out_path: str):
        c = self.c
        info: VideoInfo = c["info"]

        cap = cv2.VideoCapture(info.path)
        if not cap.isOpened():
            raise RuntimeError("Không mở được video")
        cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000.0)

        tw = ensure_even(info.display_width)
        th = ensure_even(info.display_height)
        total_frames = int(round(dur * info.fps))

        cmd_enc = [
            c["ffmpeg"], "-y", "-hide_banner",
            "-f", "rawvideo", "-pixel_format", "bgr24",
            "-video_size", f"{tw}x{th}",
            "-framerate", str(info.fps),
            "-i", "pipe:0",
            "-c:v", "libx264", "-crf", "18", "-preset", "ultrafast",
            "-pix_fmt", "yuv420p", "-an", out_path,
        ]
        proc = subprocess.Popen(
            cmd_enc, stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=creation_flags(),
        )

        try:
            for i in range(total_frames):
                if self._cancelled:
                    proc.kill()
                    return
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                frame = rotate_frame(frame, info.rotation)

                # Vùng logo (tĩnh hoặc nội suy keyframe)
                ts = start + i / info.fps
                if c["kf_mgr"] and c["kf_mgr"].count() > 0:
                    region = c["kf_mgr"].get_region_at(ts)
                    if region:
                        rx, ry, rw, rh = region
                    else:
                        rx, ry, rw, rh = c["x"], c["y"], c["w"], c["h"]
                else:
                    rx, ry, rw, rh = c["x"], c["y"], c["w"], c["h"]

                frame = inpaint_region(
                    frame, rx, ry, rw, rh,
                    padding=max(10, c["mask_expand"] + 10),
                    mask_expand=c["mask_expand"],
                    feather=c["feather"],
                    inpaint_radius=c["inpaint_radius"],
                    algorithm=c["algorithm"],
                )
                frame = pad_frame(frame, tw, th)
                proc.stdin.write(frame.tobytes())

                pct = 10 + int(80 * (i + 1) / total_frames)
                self.progress_updated.emit(pct)
        finally:
            cap.release()
            try:
                proc.stdin.close()
            except Exception:
                pass
            proc.wait(timeout=30)


# ======================================================================
# Export
# ======================================================================
class ExportWorker(QThread):
    """Xuất video đầy đủ ở luồng nền."""
    progress_updated = Signal(int)   # 0-100
    speed_updated = Signal(float)    # fps xử lý
    eta_updated = Signal(str)        # thời gian còn lại
    export_finished = Signal(str)    # output path
    error_occurred = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cancelled = False
        self._process: Optional[subprocess.Popen] = None
        self._mutex = QMutex()

    def setup(self, *, ffmpeg_path: str, info: VideoInfo,
              mode: str,
              x: int = 0, y: int = 0, w: int = 0, h: int = 0,
              band: int = 1, mask_expand: int = 2, feather: int = 5,
              inpaint_radius: int = 5, algorithm: str = "telea",
              encoder: str = "libx264", crf: int = 17, use_nvenc: bool = False,
              output_path: str = "",
              keyframe_mgr: Optional[KeyframeManager] = None,
              copy_audio: bool = True,
              regions: Optional[list] = None):
        self.c = {
            "ffmpeg": ffmpeg_path, "info": info, "mode": mode,
            "x": x, "y": y, "w": w, "h": h,
            "band": band, "mask_expand": mask_expand,
            "feather": feather, "inpaint_radius": inpaint_radius,
            "algorithm": algorithm, "encoder": encoder,
            "crf": crf, "use_nvenc": use_nvenc,
            "output": output_path, "kf_mgr": keyframe_mgr,
            "copy_audio": copy_audio,
            "regions": regions or ([(x, y, w, h)] if w > 0 and h > 0 else []),
        }
        self._cancelled = False

    def cancel(self):
        """Hủy an toàn – dừng tiến trình FFmpeg, xóa file dở."""
        self._mutex.lock()
        self._cancelled = True
        if self._process:
            try:
                self._process.kill()
            except Exception:
                pass
        self._mutex.unlock()

    def run(self):
        try:
            if self.c["mode"] == "delogo":
                self._run_delogo()
            else:
                self._run_inpaint()
        except Exception as e:
            if not self._cancelled:
                self.error_occurred.emit(f"Lỗi xuất video: {e}")
            self._cleanup_on_cancel()

    def _exec_ffmpeg_command(self, cmd: list, duration: float) -> Tuple[int, str]:
        """Thực thi lệnh FFmpeg với luồng nền đọc stderr liên tục để chống nghẽn ống pipe (deadlock)."""
        self._mutex.lock()
        self._process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=creation_flags(),
        )
        proc = self._process
        self._mutex.unlock()

        stderr_lines = []

        def _drain_stderr():
            try:
                for line in proc.stderr:
                    stderr_lines.append(line.decode("utf-8", errors="replace"))
                    if len(stderr_lines) > 200:
                        stderr_lines.pop(0)
            except Exception:
                pass

        t_err = threading.Thread(target=_drain_stderr, daemon=True)
        t_err.start()

        self._parse_ffmpeg_progress(duration)

        proc.wait()
        t_err.join(timeout=2.0)

        return_code = proc.returncode if proc else 0
        stderr_output = "".join(stderr_lines).strip()

        self._mutex.lock()
        self._process = None
        self._mutex.unlock()

        return return_code, stderr_output

    # ---- Delogo ----
    def _run_delogo(self):
        c = self.c
        info: VideoInfo = c["info"]
        cmd = getattr(self, "_run_delogo_cmd", None)
        if not cmd:
            cmd = build_delogo_cmd(
                c["ffmpeg"], info, info.path, c["output"],
                c["x"], c["y"], c["w"], c["h"],
                band=c["band"], encoder=c["encoder"],
                crf=c["crf"], use_nvenc=c["use_nvenc"],
            )
        # Thay -c:a copy nếu cần
        if not c["copy_audio"] and "-c:a" in cmd:
            idx = cmd.index("-c:a")
            cmd[idx+1] = "aac"
            cmd.insert(idx+2, "-b:a")
            cmd.insert(idx+3, "192k")

        return_code, stderr_output = self._exec_ffmpeg_command(cmd, info.duration)

        if self._cancelled:
            self._cleanup_on_cancel()
            return

        out_file = c["output"]
        if return_code != 0 or not os.path.isfile(out_file) or os.path.getsize(out_file) == 0:
            # Tự động fallback sang libx264 nếu phát hiện lỗi GPU NVENC / Driver
            err_lower = stderr_output.lower()
            if "nvenc" in err_lower or "cuda" in err_lower or "driver" in err_lower:
                fallback_cmd = []
                i = 0
                while i < len(cmd):
                    arg = cmd[i]
                    if arg == "-c:v" and i + 1 < len(cmd):
                        fallback_cmd.extend(["-c:v", "libx264"])
                        i += 2
                    elif arg == "-cq" and i + 1 < len(cmd):
                        fallback_cmd.extend(["-crf", cmd[i+1]])
                        i += 2
                    elif arg == "-preset" and i + 1 < len(cmd) and cmd[i+1].startswith("p"):
                        fallback_cmd.extend(["-preset", "faster"])
                        i += 2
                    else:
                        fallback_cmd.append(arg)
                        i += 1

                return_code, stderr_output = self._exec_ffmpeg_command(fallback_cmd, info.duration)
                if self._cancelled:
                    self._cleanup_on_cancel()
                    return

                if return_code == 0 and os.path.isfile(out_file) and os.path.getsize(out_file) > 0:
                    self.progress_updated.emit(100)
                    self.export_finished.emit(out_file)
                    return

            err_msg = stderr_output if stderr_output else f"FFmpeg trả về mã lỗi {return_code}"
            raise RuntimeError(f"Xuất video thất bại:\n{err_msg}")

        self.progress_updated.emit(100)
        self.export_finished.emit(out_file)

    # ---- Inpaint ----
    def _run_inpaint(self):
        c = self.c
        info: VideoInfo = c["info"]
        tw = ensure_even(info.display_width)
        th = ensure_even(info.display_height)

        cmd_enc = build_pipe_encode_cmd(
            c["ffmpeg"], info.display_width, info.display_height,
            info.fps, info.path, c["output"],
            encoder=c["encoder"], crf=c["crf"],
            use_nvenc=c["use_nvenc"], copy_audio=c["copy_audio"],
        )

        self._mutex.lock()
        self._process = subprocess.Popen(
            cmd_enc, stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            creationflags=creation_flags(),
        )
        self._mutex.unlock()

        cap = cv2.VideoCapture(info.path)
        if not cap.isOpened():
            raise RuntimeError("Không mở được video bằng OpenCV")

        total = info.total_frames if info.total_frames > 0 else int(info.duration * info.fps)
        t_start = time.time()
        frame_idx = 0

        try:
            while True:
                if self._cancelled:
                    break
                ok, frame = cap.read()
                if not ok or frame is None:
                    break

                frame = rotate_frame(frame, info.rotation)

                # Vùng logo / phụ đề (hỗ trợ nhiều vùng cùng lúc)
                active_regions = c.get("regions") or [(c["x"], c["y"], c["w"], c["h"])]
                ts = frame_idx / info.fps
                for (rx, ry, rw, rh) in active_regions:
                    if c["kf_mgr"] and c["kf_mgr"].count() > 0:
                        reg = c["kf_mgr"].get_region_at(ts)
                        if reg:
                            rx, ry, rw, rh = reg

                    frame = inpaint_region(
                        frame, rx, ry, rw, rh,
                        padding=max(10, c["mask_expand"] + 10),
                        mask_expand=c["mask_expand"],
                        feather=c["feather"],
                        inpaint_radius=c["inpaint_radius"],
                        algorithm=c["algorithm"],
                    )
                frame = pad_frame(frame, tw, th)

                try:
                    self._process.stdin.write(frame.tobytes())
                except (BrokenPipeError, OSError):
                    break

                frame_idx += 1
                if total > 0:
                    pct = min(99, int(100 * frame_idx / total))
                    self.progress_updated.emit(pct)

                # Tốc độ & ETA
                elapsed = time.time() - t_start
                if elapsed > 0.5 and frame_idx > 0:
                    fps_proc = frame_idx / elapsed
                    self.speed_updated.emit(round(fps_proc, 1))
                    remaining = (total - frame_idx) / fps_proc if fps_proc > 0 else 0
                    m, s = divmod(int(remaining), 60)
                    h, m = divmod(m, 60)
                    if h > 0:
                        self.eta_updated.emit(f"{h}:{m:02d}:{s:02d}")
                    else:
                        self.eta_updated.emit(f"{m}:{s:02d}")
        finally:
            cap.release()
            try:
                self._process.stdin.close()
            except Exception:
                pass
            self._process.wait(timeout=120)

        self._mutex.lock()
        self._process = None
        self._mutex.unlock()

        if self._cancelled:
            self._cleanup_on_cancel()
            return

        self.progress_updated.emit(100)
        self.export_finished.emit(c["output"])

    # ---- Helpers ----
    def _parse_ffmpeg_progress(self, total_duration: float):
        """Đọc stdout (``-progress pipe:1``) để cập nhật tiến trình."""
        proc = self._process
        if not proc or not proc.stdout:
            proc.wait()
            return

        t_start = time.time()
        current_time = 0.0

        for raw in proc.stdout:
            if self._cancelled:
                break
            line = raw.decode("utf-8", errors="replace").strip()
            if line.startswith("out_time_us="):
                try:
                    us = int(line.split("=")[1])
                    current_time = us / 1_000_000.0
                except (ValueError, IndexError):
                    pass
            elif line.startswith("out_time="):
                # fallback: parse HH:MM:SS.xxx
                ts = line.split("=")[1].strip()
                parts = ts.split(":")
                try:
                    current_time = (float(parts[0]) * 3600
                                    + float(parts[1]) * 60
                                    + float(parts[2]))
                except (ValueError, IndexError):
                    pass

            if total_duration > 0 and current_time > 0:
                pct = min(99, int(100 * current_time / total_duration))
                self.progress_updated.emit(pct)

                elapsed = time.time() - t_start
                if elapsed > 0.5 and current_time > 0:
                    speed = current_time / elapsed
                    self.speed_updated.emit(round(speed, 2))
                    remaining = (total_duration - current_time) / speed if speed > 0 else 0
                    m, s = divmod(int(remaining), 60)
                    self.eta_updated.emit(f"{m}:{s:02d}")

            if line == "progress=end":
                break

        proc.wait(timeout=120)

    def _cleanup_on_cancel(self):
        """Xóa file đầu ra dở dang khi hủy."""
        out = self.c.get("output", "")
        if out and os.path.isfile(out):
            try:
                os.unlink(out)
            except OSError:
                pass
