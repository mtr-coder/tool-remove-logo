"""Tiện ích tìm FFmpeg/ffprobe, kiểm tra NVENC, hằng số dùng chung."""

import os
import sys
import shutil
import subprocess
from pathlib import Path
from typing import Optional, Tuple


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _exe(name: str) -> str:
    """Trả về tên file thực thi phù hợp với hệ điều hành."""
    return f"{name}.exe" if sys.platform == "win32" else name


def creation_flags() -> int:
    """``CREATE_NO_WINDOW`` trên Windows, 0 trên OS khác."""
    if sys.platform == "win32":
        return subprocess.CREATE_NO_WINDOW
    return 0


# ---------------------------------------------------------------------------
# Tìm FFmpeg
# ---------------------------------------------------------------------------
def _app_dir() -> Path:
    """Thư mục chứa file chạy (hỗ trợ cả PyInstaller frozen)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(sys.argv[0]).resolve().parent


def find_ffmpeg(custom_dir: Optional[str] = None) -> Tuple[Optional[str], Optional[str]]:
    """Tìm ``ffmpeg`` và ``ffprobe``.

    Thứ tự ưu tiên:
      1. *custom_dir* (đường dẫn người dùng chỉ định)
      2. Thư mục ``ffmpeg/`` cạnh file chạy
      3. ``PATH`` hệ thống

    Returns
    -------
    (ffmpeg_path, ffprobe_path) hoặc (None, None) nếu không thấy.
    """
    candidates: list[Path] = []

    if custom_dir and os.path.isdir(custom_dir):
        candidates.append(Path(custom_dir))

    local = _app_dir() / "ffmpeg"
    if local.is_dir():
        candidates.append(local)

    for d in candidates:
        ff = d / _exe("ffmpeg")
        fp = d / _exe("ffprobe")
        if ff.is_file() and fp.is_file():
            return str(ff), str(fp)

    ff = shutil.which("ffmpeg")
    fp = shutil.which("ffprobe")
    if ff and fp:
        return ff, fp

    return None, None


# ---------------------------------------------------------------------------
# NVENC
# ---------------------------------------------------------------------------
def check_nvenc(ffmpeg_path: str) -> bool:
    """Kiểm tra thực tế GPU NVENC có hoạt động tương thích với driver hiện tại không."""
    try:
        r = subprocess.run(
            [ffmpeg_path, "-f", "lavfi", "-i", "nullsrc=s=64x64:d=0.04",
             "-c:v", "h264_nvenc", "-f", "null", "-"],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=5,
            creationflags=creation_flags(),
        )
        return r.returncode == 0
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Kiểm tra audio copy
# ---------------------------------------------------------------------------
def can_copy_audio(ffmpeg_path: str, input_path: str) -> bool:
    """Thử copy audio stream sang MP4.  Trả về ``False`` nếu codec không tương thích."""
    import tempfile
    tmp = tempfile.mktemp(suffix=".mp4")
    try:
        r = subprocess.run(
            [ffmpeg_path, "-y", "-hide_banner", "-i", input_path,
             "-t", "0.1", "-c:v", "copy", "-c:a", "copy", tmp],
            capture_output=True, timeout=15, creationflags=creation_flags(),
        )
        return r.returncode == 0
    except Exception:
        return False
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
