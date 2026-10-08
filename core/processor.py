"""Xử lý xóa logo: chế độ Nhanh (delogo) và Chất lượng cao (inpaint).

Quy ước tọa độ:
    Tất cả (x, y, w, h) trong module này là pixel trên khung hình **đã xoay**
    (display_width × display_height), tức đúng cái người dùng nhìn thấy.
"""

import os
import sys
import subprocess
from typing import List, Optional, Tuple

import cv2
import numpy as np

from core.ffmpeg_utils import creation_flags
from core.probe import VideoInfo


# ======================================================================
# Hàm tiện ích
# ======================================================================

def ensure_even(n: int) -> int:
    """Đảm bảo kích thước chẵn (yêu cầu của yuv420p / libx264)."""
    return n if n % 2 == 0 else n + 1


def rotate_frame(frame: np.ndarray, rotation: int) -> np.ndarray:
    """Xoay khung hình theo metadata *rotation* (0/90/180/270)."""
    if rotation == 90:
        return cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
    if rotation == 180:
        return cv2.rotate(frame, cv2.ROTATE_180)
    if rotation == 270:
        return cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return frame


def read_frame_at(video_path: str, timestamp: float, rotation: int = 0) -> np.ndarray:
    """Đọc **một** khung hình tại *timestamp* (giây).
    Trả về ảnh BGR đã xoay đúng chiều.
    """
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        cap = cv2.VideoCapture(video_path, cv2.CAP_FFMPEG)

    if cap.isOpened():
        cap.set(cv2.CAP_PROP_POS_MSEC, timestamp * 1000.0)
        ok, frame = cap.read()
        cap.release()
        if ok and frame is not None:
            return rotate_frame(frame, rotation)

    # Fallback qua FFmpeg pipe BMP nạp trực tiếp vào RAM
    from core.ffmpeg_utils import find_ffmpeg
    ff, _ = find_ffmpeg()
    if ff:
        cmd = [
            ff, "-y", "-hide_banner", "-ss", str(round(timestamp, 3)),
            "-i", video_path, "-vframes", "1", "-f", "image2", "-vcodec", "bmp", "pipe:1"
        ]
        r = subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=creation_flags(),
        )
        if r.stdout:
            arr = np.frombuffer(r.stdout, np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame is not None:
                return rotate_frame(frame, rotation)

    raise RuntimeError(f"Không thể đọc khung hình tại {timestamp:.2f}s từ video.")


# ======================================================================
# Delogo – chế độ Nhanh
# ======================================================================

def clamp_delogo(x: int, y: int, w: int, h: int,
                 vid_w: int, vid_h: int):
    """Giới hạn vùng delogo cách mép ≥ 1 px (yêu cầu FFmpeg)."""
    x = max(1, min(x, vid_w - 3))
    y = max(1, min(y, vid_h - 3))
    w = max(2, min(w, vid_w - x - 1))
    h = max(2, min(h, vid_h - y - 1))
    return x, y, w, h


def build_multi_blur_cmd(
    ffmpeg_path: str,
    info: VideoInfo,
    input_path: str,
    output_path: str,
    regions: List[Tuple[int, int, int, int]],
    blur_radius: int = 20,
    encoder: str = "libx264",
    crf: int = 17,
    use_nvenc: bool = False,
) -> List[str]:
    """Xóa logo/phụ đề bằng bộ lọc làm mờ mịn màng (BoxBlur Overlay - chuẩn như 123APPS/CapCut).
    Làm tan biến hoàn toàn 100% chữ và chi tiết logo, không bị vệt loang lổ dị dạng như delogo.
    """
    if not regions:
        return [ffmpeg_path, "-y", "-hide_banner", "-i", input_path, "-c", "copy", output_path]

    filter_chains = []
    last_v = "0:v"

    for i, (rx, ry, rw, rh) in enumerate(regions):
        rx = max(0, min(rx, info.display_width - 4))
        ry = max(0, min(ry, info.display_height - 4))
        rw = max(4, min(rw, info.display_width - rx))
        rh = max(4, min(rh, info.display_height - ry))

        # Đảm bảo chẵn
        rw = ensure_even(rw)
        rh = ensure_even(rh)

        base_tag = f"base{i}"
        crop_tag = f"crop{i}"
        blur_tag = f"blur{i}"
        out_tag = f"v{i}"

        filter_chains.append(f"[{last_v}]split=2[{base_tag}][{crop_tag}]")

        # Làm mờ mịn tự nhiên (Soft Blur - chuẩn 123APPS, không bị sọc mã vạch):
        # Thu nhỏ đều 2 chiều để làm mềm nét chữ, rồi phóng to bicubic và gblur mịn màng
        sw = max(8, ensure_even(rw // 5))
        sh = max(4, ensure_even(rh // 5))
        filter_chains.append(
            f"[{crop_tag}]crop={rw}:{rh}:{rx}:{ry},"
            f"scale={sw}:{sh},"
            f"scale={rw}:{rh}:flags=bicubic,"
            f"gblur=sigma=14:steps=2[{blur_tag}]"
        )

        filter_chains.append(f"[{base_tag}][{blur_tag}]overlay={rx}:{ry}[{out_tag}]")

        last_v = out_tag

    filter_complex_str = ";".join(filter_chains)

    cmd: List[str] = [
        ffmpeg_path, "-y", "-hide_banner", "-nostats",
        "-i", input_path,
        "-filter_complex", filter_complex_str,
        "-map", f"[{last_v}]",
    ]

    if info.has_audio:
        cmd += ["-map", "0:a?", "-c:a", "copy"]

    if use_nvenc:
        cmd += ["-c:v", "h264_nvenc", "-cq", str(crf + 2),
                "-preset", "p5", "-pix_fmt", "yuv420p"]
    else:
        cmd += ["-c:v", "libx264", "-crf", str(crf),
                "-preset", "faster", "-pix_fmt", "yuv420p"]

    cmd += ["-movflags", "+faststart", "-progress", "pipe:1", output_path]
    return cmd


def build_multi_delogo_cmd(
    ffmpeg_path: str,
    info: VideoInfo,
    input_path: str,
    output_path: str,
    regions: List[Tuple[int, int, int, int]],
    band: int = 1,
    encoder: str = "libx264",
    crf: int = 17,
    use_nvenc: bool = False,
) -> List[str]:
    """Xây dựng lệnh FFmpeg delogo cho một hoặc nhiều vùng chọn cùng lúc."""
    parts = []
    for (rx, ry, rw, rh) in regions:
        cx, cy, cw, ch = clamp_delogo(rx, ry, rw, rh, info.display_width, info.display_height)
        parts.append(f"delogo=x={cx}:y={cy}:w={cw}:h={ch}")
    
    vf = ",".join(parts) if parts else "null"

    cmd: List[str] = [ffmpeg_path, "-y", "-hide_banner", "-nostats", "-i", input_path]
    if vf != "null":
        cmd += ["-vf", vf]

    if use_nvenc:
        cmd += ["-c:v", "h264_nvenc", "-cq", str(crf + 2),
                "-preset", "p5", "-pix_fmt", "yuv420p"]
    else:
        cmd += ["-c:v", "libx264", "-crf", str(crf),
                "-preset", "faster", "-pix_fmt", "yuv420p"]

    cmd += ["-movflags", "+faststart"]

    if info.has_audio:
        cmd += ["-c:a", "copy"]

    cmd += ["-progress", "pipe:1", output_path]
    return cmd


def build_delogo_cmd(
    ffmpeg_path: str,
    info: VideoInfo,
    input_path: str,
    output_path: str,
    x: int, y: int, w: int, h: int,
    band: int = 1,
    encoder: str = "libx264",
    crf: int = 17,
    use_nvenc: bool = False,
    start_time: Optional[float] = None,
    duration: Optional[float] = None,
) -> List[str]:
    """Xây dựng lệnh FFmpeg cho chế độ delogo đơn."""
    x, y, w, h = clamp_delogo(x, y, w, h, info.display_width, info.display_height)

    cmd: List[str] = [ffmpeg_path, "-y", "-hide_banner", "-nostats"]
    if start_time is not None:
        cmd += ["-ss", str(round(start_time, 3))]
    cmd += ["-i", input_path]
    if duration is not None:
        cmd += ["-t", str(round(duration, 3))]

    vf = f"delogo=x={x}:y={y}:w={w}:h={h}"
    cmd += ["-vf", vf]

    if use_nvenc:
        cmd += ["-c:v", "h264_nvenc", "-cq", str(crf + 2),
                "-preset", "p5", "-pix_fmt", "yuv420p"]
    else:
        cmd += ["-c:v", "libx264", "-crf", str(crf),
                "-preset", "medium", "-pix_fmt", "yuv420p"]

    cmd += ["-movflags", "+faststart"]

    if info.has_audio and start_time is None:
        cmd += ["-c:a", "copy"]
    elif info.has_audio:
        cmd += ["-c:a", "aac", "-b:a", "192k"]

    cmd += ["-progress", "pipe:1", output_path]
    return cmd


# ======================================================================
# Inpaint – chế độ Chất lượng cao
# ======================================================================

def inpaint_region(
    frame: np.ndarray,
    x: int, y: int, w: int, h: int,
    padding: int = 15,
    mask_expand: int = 2,
    feather: int = 5,
    inpaint_radius: int = 5,
    algorithm: str = "telea",
) -> np.ndarray:
    """Xóa logo bằng ``cv2.inpaint`` trên vùng nhỏ, giữ nguyên 100 % phần còn lại.

    Parameters
    ----------
    frame : ảnh BGR gốc (đã xoay).
    x, y, w, h : vùng logo (pixel display).
    padding : lề thêm quanh vùng cắt để inpaint có ngữ cảnh.
    mask_expand : mở rộng mask thêm mỗi chiều (pixel).
    feather : bán kính Gaussian blur để hòa trộn viền.
    inpaint_radius : bán kính inpaint.
    algorithm : ``"telea"`` hoặc ``"ns"`` (Navier-Stokes).
    """
    fh, fw = frame.shape[:2]

    # Vùng cắt (crop) = vùng logo + padding, giới hạn trong khung hình
    cx1 = max(0, x - padding)
    cy1 = max(0, y - padding)
    cx2 = min(fw, x + w + padding)
    cy2 = min(fh, y + h + padding)

    crop = frame[cy1:cy2, cx1:cx2].copy()
    ch, cw = crop.shape[:2]

    # Mask cho vùng logo bên trong crop (có mở rộng)
    mx1 = max(0, (x - mask_expand) - cx1)
    my1 = max(0, (y - mask_expand) - cy1)
    mx2 = min(cw, (x + w + mask_expand) - cx1)
    my2 = min(ch, (y + h + mask_expand) - cy1)

    mask = np.zeros((ch, cw), dtype=np.uint8)
    mask[my1:my2, mx1:mx2] = 255

    # Inpaint
    flag = cv2.INPAINT_TELEA if algorithm == "telea" else cv2.INPAINT_NS
    inpainted = cv2.inpaint(crop, mask, inpaint_radius, flag)

    # Feather – làm mịn viền hòa trộn
    if feather > 0:
        ks = feather * 2 + 1
        alpha = cv2.GaussianBlur(mask.astype(np.float32) / 255.0, (ks, ks), 0)
        alpha = np.clip(alpha, 0.0, 1.0)
        a3 = np.stack([alpha] * 3, axis=-1)
        blended = (inpainted.astype(np.float32) * a3
                   + crop.astype(np.float32) * (1.0 - a3))
        blended = np.clip(blended, 0, 255).astype(np.uint8)
    else:
        blended = np.where(mask[:, :, np.newaxis] > 0, inpainted, crop)

    # Ghép lại vào khung hình
    result = frame.copy()
    result[cy1:cy2, cx1:cx2] = blended
    return result


# ======================================================================
# Lệnh FFmpeg nhận rawvideo qua pipe (chế độ Chất lượng cao)
# ======================================================================

def build_pipe_encode_cmd(
    ffmpeg_path: str,
    width: int, height: int, fps: float,
    input_path: str,
    output_path: str,
    encoder: str = "libx264",
    crf: int = 17,
    use_nvenc: bool = False,
    copy_audio: bool = True,
) -> List[str]:
    """Lệnh FFmpeg nhận rawvideo BGR24 qua ``stdin``, ghép audio từ file gốc."""
    w = ensure_even(width)
    h = ensure_even(height)

    cmd: List[str] = [
        ffmpeg_path, "-y", "-hide_banner",
        # --- nguồn video: raw BGR từ pipe ---
        "-f", "rawvideo",
        "-pixel_format", "bgr24",
        "-video_size", f"{w}x{h}",
        "-framerate", str(fps),
        "-i", "pipe:0",
        # --- nguồn audio: file gốc ---
        "-i", input_path,
        "-map", "0:v:0",
        "-map", "1:a:0?",
    ]

    if use_nvenc:
        cmd += ["-c:v", "h264_nvenc", "-cq", str(crf + 2), "-preset", "p5"]
    else:
        cmd += ["-c:v", "libx264", "-crf", str(crf), "-preset", "medium"]

    cmd += ["-pix_fmt", "yuv420p", "-movflags", "+faststart"]

    if copy_audio:
        cmd += ["-c:a", "copy"]
    else:
        cmd += ["-c:a", "aac", "-b:a", "192k"]

    cmd.append(output_path)
    return cmd


def pad_frame(frame: np.ndarray, target_w: int, target_h: int) -> np.ndarray:
    """Pad khung hình lên kích thước chẵn nếu cần."""
    h, w = frame.shape[:2]
    if w == target_w and h == target_h:
        return frame
    padded = np.zeros((target_h, target_w, 3), dtype=np.uint8)
    padded[:h, :w] = frame
    return padded
