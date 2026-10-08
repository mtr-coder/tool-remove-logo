"""Đọc thông tin video bằng ffprobe (JSON)."""

import json
import subprocess
from dataclasses import dataclass
from core.ffmpeg_utils import creation_flags


@dataclass
class VideoInfo:
    """Mọi thông tin cần thiết về video đầu vào."""
    path: str
    width: int          # kích thước gốc (trước xoay)
    height: int
    fps: float
    duration: float     # giây
    total_frames: int
    video_codec: str
    has_audio: bool
    audio_codec: str
    rotation: int       # 0 / 90 / 180 / 270
    display_width: int  # kích thước sau xoay (cái người dùng thấy)
    display_height: int


def probe_video(ffprobe_path: str, video_path: str) -> VideoInfo:
    """Gọi ``ffprobe`` và phân tích JSON.  Ném ``RuntimeError`` nếu thất bại."""

    cmd = [
        ffprobe_path, "-v", "quiet",
        "-print_format", "json",
        "-show_format", "-show_streams",
        video_path,
    ]
    result = subprocess.run(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30,
        creationflags=creation_flags(),
    )
    if result.returncode != 0:
        err_msg = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(
            f"ffprobe thất bại (mã {result.returncode}):\n{err_msg}"
        )

    stdout_str = result.stdout.decode("utf-8", errors="replace")
    if not stdout_str.strip():
        raise RuntimeError("ffprobe không trả về dữ liệu metadata.")

    data = json.loads(stdout_str)

    # --- Tìm luồng video / audio đầu tiên ---
    vstream = None
    astream = None
    for s in data.get("streams", []):
        if s.get("codec_type") == "video" and vstream is None:
            vstream = s
        elif s.get("codec_type") == "audio" and astream is None:
            astream = s

    if vstream is None:
        raise RuntimeError("Không tìm thấy luồng video trong file.")

    width = int(vstream["width"])
    height = int(vstream["height"])
    codec = vstream.get("codec_name", "?")

    # FPS
    fps_str = vstream.get("r_frame_rate", "30/1")
    if "/" in fps_str:
        num, den = fps_str.split("/")
        fps = float(num) / max(float(den), 1)
    else:
        fps = float(fps_str) if fps_str else 30.0
    fps = max(fps, 1.0)

    # Thời lượng
    duration = 0.0
    for key in ("duration",):
        v = vstream.get(key)
        if v:
            try:
                duration = float(v)
            except ValueError:
                pass
    if duration <= 0:
        v = data.get("format", {}).get("duration")
        if v:
            try:
                duration = float(v)
            except ValueError:
                pass

    # Tổng khung hình
    total_frames = 0
    nf = vstream.get("nb_frames")
    if nf:
        try:
            total_frames = int(nf)
        except ValueError:
            pass
    if total_frames <= 0 and duration > 0:
        total_frames = int(round(fps * duration))

    # --- Rotation (metadata từ điện thoại) ---
    rotation = 0
    # Cách 1: tag "rotate"
    tags = vstream.get("tags", {})
    rot_str = tags.get("rotate", "0")
    try:
        rotation = int(rot_str) % 360
    except ValueError:
        pass
    # Cách 2: side_data_list (FFmpeg ≥ 5)
    for sd in vstream.get("side_data_list", []):
        if "rotation" in sd:
            try:
                rotation = (-int(sd["rotation"])) % 360
            except (ValueError, TypeError):
                pass

    # Kích thước hiển thị (sau xoay)
    if rotation in (90, 270):
        dw, dh = height, width
    else:
        dw, dh = width, height

    return VideoInfo(
        path=video_path,
        width=width, height=height,
        fps=round(fps, 3),
        duration=round(duration, 3),
        total_frames=total_frames,
        video_codec=codec,
        has_audio=astream is not None,
        audio_codec=astream.get("codec_name", "") if astream else "",
        rotation=rotation,
        display_width=dw, display_height=dh,
    )
