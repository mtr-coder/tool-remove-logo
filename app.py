"""mtr-remove-logo-video - Ứng dụng Web Streamlit xóa logo / watermark video.
Thiết kế tối giản một màn hình duy nhất: Xem trực quan trên video, làm mờ tức thì, phát video đã xóa logo sau khi áp dụng.
"""

import os
import sys
import shutil
import base64
import tempfile
import subprocess
from typing import List, Tuple

import cv2
import numpy as np
import streamlit as st
import streamlit.components.v1 as components

from core.ffmpeg_utils import find_ffmpeg, creation_flags
from core.probe import probe_video, VideoInfo
from core.processor import build_multi_delogo_cmd, build_multi_blur_cmd, read_frame_at

# Đăng ký custom component cho phép kéo thả ô trực tiếp trên màn hình video
_COMPONENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_cropper")
_video_cropper = components.declare_component("video_cropper", path=_COMPONENT_DIR)



# ==============================================================================
# 1. CẤU HÌNH TRANG & GIAO DIỆN STREAMLIT
# ==============================================================================
_LOGO_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")

def get_logo_base64() -> str:
    if os.path.isfile(_LOGO_PATH):
        try:
            img = cv2.imread(_LOGO_PATH, cv2.IMREAD_UNCHANGED)
            if img is not None:
                # Nếu ảnh có kênh Alpha (trong suốt)
                if len(img.shape) == 3 and img.shape[2] == 4:
                    alpha = img[:, :, 3]
                    coords = cv2.findNonZero(alpha)
                    if coords is not None:
                        x, y, w, h = cv2.boundingRect(coords)
                        pad = 0
                        x0 = max(0, x - pad)
                        y0 = max(0, y - pad)
                        x1 = min(img.shape[1], x + w + pad)
                        y1 = min(img.shape[0], y + h + pad)
                        cropped = img[y0:y1, x0:x1]
                        _, buf = cv2.imencode(".png", cropped)
                        return base64.b64encode(buf).decode("utf-8")
                elif len(img.shape) == 3 and img.shape[2] == 3:
                    # Nếu ảnh RGB, xác định màu nền từ góc
                    bg_color = img[0, 0].astype(np.int16)
                    diff = np.abs(img.astype(np.int16) - bg_color)
                    mask = (np.sum(diff, axis=2) > 25).astype(np.uint8) * 255
                    coords = cv2.findNonZero(mask)
                    if coords is not None:
                        x, y, w, h = cv2.boundingRect(coords)
                        pad = 0
                        x0 = max(0, x - pad)
                        y0 = max(0, y - pad)
                        x1 = min(img.shape[1], x + w + pad)
                        y1 = min(img.shape[0], y + h + pad)
                        cropped = img[y0:y1, x0:x1]
                        _, buf = cv2.imencode(".png", cropped)
                        return base64.b64encode(buf).decode("utf-8")
            with open(_LOGO_PATH, "rb") as f:
                return base64.b64encode(f.read()).decode("utf-8")
        except Exception:
            try:
                with open(_LOGO_PATH, "rb") as f:
                    return base64.b64encode(f.read()).decode("utf-8")
            except Exception:
                return ""
    return ""

_LOGO_B64 = get_logo_base64()
_LOGO_HTML = f'<img src="data:image/png;base64,{_LOGO_B64}" class="brand-logo" alt="Logo">' if _LOGO_B64 else ""

st.set_page_config(
    page_title="mtr-remove-logo-video",
    page_icon=_LOGO_PATH if os.path.isfile(_LOGO_PATH) else None,
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Be+Vietnam+Pro:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700&display=swap');

    :root {
        --bg-base: #08090d;
        --bg-surface: #0e1017;
        --bg-card: #141720;
        --bg-elevated: #1a1e2a;
        --border-subtle: rgba(255, 255, 255, 0.08);
        --border-hover: rgba(255, 255, 255, 0.16);
        --accent: #f59e0b;
        --accent-hover: #fbbf24;
        --accent-glow: rgba(245, 158, 11, 0.25);
        --text-main: #f3f4f6;
        --text-secondary: #9ca3af;
        --text-muted: #6b7280;
        --color-danger: #ef4444;
        --color-success: #10b981;
    }

    /* Toàn trang */
    .stApp {
        background-color: var(--bg-base);
        color: var(--text-main);
        font-family: 'Plus Jakarta Sans', 'Be Vietnam Pro', -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        -webkit-font-smoothing: antialiased;
    }

    #MainMenu { visibility: hidden; }
    footer { visibility: hidden; }
    header[data-testid="stHeader"] {
        background: transparent !important;
        height: 0 !important;
    }

    /* Đảm bảo nút mở lại sidebar luôn hiển thị rõ ràng, chuyên nghiệp */
    [data-testid="stSidebarCollapsedControl"] {
        display: flex !important;
        visibility: visible !important;
        align-items: center;
        justify-content: center;
        color: var(--accent) !important;
        background-color: var(--bg-surface) !important;
        border: 1px solid var(--border-subtle) !important;
        border-radius: 6px !important;
        box-shadow: 0 4px 16px rgba(0, 0, 0, 0.5) !important;
        z-index: 99999 !important;
        transition: all 0.15s ease;
    }
    [data-testid="stSidebarCollapsedControl"]:hover {
        background-color: var(--bg-elevated) !important;
        border-color: var(--accent) !important;
    }

    /* Ẩn nút mũi tên thu nhỏ để không bị người dùng bấm nhầm */
    button[data-testid="stSidebarCollapseButton"] {
        display: none !important;
    }

    /* Sidebar thiết kế chuẩn Studio Workstation */
    section[data-testid="stSidebar"] {
        background-color: var(--bg-surface) !important;
        border-right: 1px solid var(--border-subtle) !important;
        min-width: 320px;
        max-width: 360px;
    }
    section[data-testid="stSidebar"] .block-container {
        padding-top: 1.4rem;
        padding-left: 1.1rem;
        padding-right: 1.1rem;
    }

    /* Header thanh trên */
    .studio-top-bar {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 0 0 14px 0;
        margin-bottom: 6px;
        border-bottom: 1px solid var(--border-subtle);
    }
    .brand-group {
        display: flex;
        align-items: center;
        gap: 6px;
    }
    .brand-logo {
        height: 42px;
        width: auto;
        max-width: 50px;
        object-fit: contain;
        flex-shrink: 0;
        display: block;
    }
    .brand-badge {
        background: rgba(245, 158, 11, 0.12);
        color: var(--accent);
        font-family: 'JetBrains Mono', monospace;
        font-size: 11px;
        font-weight: 600;
        padding: 2px 7px;
        border-radius: 4px;
        border: 1px solid rgba(245, 158, 11, 0.25);
        letter-spacing: 0.5px;
    }
    .brand-title {
        font-size: 27px;
        font-weight: 800;
        color: #ffffff;
        letter-spacing: -0.4px;
        line-height: 1.15;
    }

    /* File metadata strip */
    .file-meta-strip {
        display: flex;
        align-items: center;
        gap: 8px;
        flex-wrap: wrap;
        padding-top: 2px;
    }
    .meta-chip {
        background: var(--bg-card);
        border: 1px solid var(--border-subtle);
        border-radius: 4px;
        padding: 3px 8px;
        font-size: 11.5px;
        color: var(--text-secondary);
        display: inline-flex;
        align-items: center;
        gap: 5px;
    }
    .meta-chip.highlight {
        color: var(--text-main);
        font-weight: 500;
        border-color: rgba(255, 255, 255, 0.12);
    }
    .meta-chip .val-mono {
        font-family: 'JetBrains Mono', monospace;
        color: #e5e7eb;
    }

    /* Sidebar Section Header */
    .sb-header {
        display: flex;
        align-items: center;
        gap: 8px;
        font-size: 12px;
        font-weight: 700;
        letter-spacing: 0.8px;
        text-transform: uppercase;
        color: var(--text-secondary);
        margin-bottom: 12px;
        padding-bottom: 6px;
        border-bottom: 1px solid var(--border-subtle);
    }
    .sb-header svg {
        stroke: var(--accent);
    }


    /* Hộp thông báo trạng thái số vùng */
    .status-pill {
        padding: 8px 12px;
        border-radius: 6px;
        font-size: 12px;
        font-weight: 500;
        text-align: center;
        margin-bottom: 12px;
        display: flex;
        align-items: center;
        justify-content: center;
        gap: 8px;
    }
    .status-pill.empty {
        background: var(--bg-card);
        border: 1px solid var(--border-subtle);
        color: var(--text-muted);
    }
    .status-pill.active {
        background: rgba(245, 158, 11, 0.08);
        border: 1px solid rgba(245, 158, 11, 0.25);
        color: var(--accent);
    }
    .status-pill.applied {
        background: rgba(16, 185, 129, 0.08);
        border: 1px solid rgba(16, 185, 129, 0.25);
        color: var(--color-success);
    }

    /* Thẻ hiển thị từng vùng chọn trong danh sách */
    .box-item-card {
        background: var(--bg-card);
        border: 1px solid var(--border-subtle);
        border-radius: 6px;
        padding: 7px 10px;
        margin-bottom: 6px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        transition: border-color 0.15s ease;
    }
    .box-item-card:hover {
        border-color: var(--border-hover);
    }
    .box-item-left {
        display: flex;
        align-items: center;
        gap: 8px;
    }
    .box-item-id {
        color: var(--accent);
        font-weight: 600;
        font-size: 12px;
    }
    .box-item-dim {
        color: #9ca3af;
        font-family: 'JetBrains Mono', monospace;
        font-size: 11.5px;
    }

    /* Nút bấm chuẩn Studio (Bo tròn 6px, không bóng bẩy quá đà) */
    div.stButton > button,
    div.stDownloadButton > button {
        border-radius: 6px !important;
        font-family: inherit !important;
        font-weight: 600 !important;
        font-size: 13px !important;
        padding: 0.55rem 1rem !important;
        transition: all 0.15s ease !important;
        letter-spacing: 0.2px !important;
    }
    div.stButton > button[kind="primary"],
    div.stButton > button[data-testid="baseButton-primary"],
    div.stDownloadButton > button[kind="primary"],
    div.stDownloadButton > button[data-testid="baseButton-primary"] {
        background-color: var(--accent) !important;
        color: #08090d !important;
        border: none !important;
        box-shadow: 0 2px 10px var(--accent-glow) !important;
    }
    div.stButton > button[kind="primary"]:hover,
    div.stButton > button[data-testid="baseButton-primary"]:hover,
    div.stDownloadButton > button[kind="primary"]:hover,
    div.stDownloadButton > button[data-testid="baseButton-primary"]:hover {
        background-color: var(--accent-hover) !important;
        transform: translateY(-1px);
        box-shadow: 0 4px 16px var(--accent-glow) !important;
    }
    div.stButton > button[kind="secondary"],
    div.stButton > button[data-testid="baseButton-secondary"],
    div.stDownloadButton > button[kind="secondary"],
    div.stDownloadButton > button[data-testid="baseButton-secondary"] {
        background-color: var(--bg-card) !important;
        color: #d1d5db !important;
        border: 1px solid var(--border-subtle) !important;
    }
    div.stButton > button[kind="secondary"]:hover,
    div.stButton > button[data-testid="baseButton-secondary"]:hover,
    div.stDownloadButton > button[kind="secondary"]:hover,
    div.stDownloadButton > button[data-testid="baseButton-secondary"]:hover {
        background-color: var(--bg-elevated) !important;
        color: #ffffff !important;
        border-color: var(--border-hover) !important;
    }
    /* Nút bấm khi disabled (giữ nguyên màu xám khi rê chuột hover, không đổi màu, không transform) */
    div.stButton > button:disabled,
    div.stButton > button[disabled],
    div.stButton > button:disabled:hover,
    div.stButton > button[disabled]:hover,
    div.stButton > button[kind="primary"]:disabled,
    div.stButton > button[kind="primary"][disabled],
    div.stButton > button[kind="primary"]:disabled:hover,
    div.stButton > button[kind="primary"][disabled]:hover,
    div.stButton > button[data-testid="baseButton-primary"]:disabled,
    div.stButton > button[data-testid="baseButton-primary"][disabled],
    div.stButton > button[data-testid="baseButton-primary"]:disabled:hover,
    div.stButton > button[data-testid="baseButton-primary"][disabled]:hover,
    div.stDownloadButton > button:disabled,
    div.stDownloadButton > button[disabled],
    div.stDownloadButton > button:disabled:hover,
    div.stDownloadButton > button[disabled]:hover {
        background-color: #141720 !important;
        color: #6b7280 !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        cursor: not-allowed !important;
        box-shadow: none !important;
        transform: none !important;
        opacity: 0.65 !important;
    }

    /* Không làm mờ hay giật giao diện khi cập nhật widget ngầm */
    div[data-stale="true"],
    .stElement--stale {
        opacity: 1 !important;
        transition: none !important;
    }

    /* Khung rỗng khi chưa có video */
    .empty-canvas {
        background-color: var(--bg-surface);
        border: 1px dashed rgba(255, 255, 255, 0.12);
        border-radius: 8px;
        min-height: 460px;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        gap: 12px;
        color: var(--text-secondary);
        padding: 40px 20px;
        text-align: center;
    }
    .empty-canvas svg {
        stroke: var(--text-muted);
        margin-bottom: 4px;
    }
    .empty-canvas .empty-title {
        font-size: 15px;
        font-weight: 600;
        color: var(--text-main);
    }
    .empty-canvas .empty-hint {
        font-size: 12.5px;
        color: var(--text-muted);
        max-width: 360px;
        line-height: 1.5;
    }

    /* Đẩy toàn bộ cột upload sang sát mép phải */
    [data-testid="column"]:has([data-testid="stFileUploader"]) {
        display: flex !important;
        justify-content: flex-end !important;
        align-items: center !important;
    }
    [data-testid="column"]:has([data-testid="stFileUploader"]) > div {
        width: 100% !important;
        display: flex !important;
        justify-content: flex-end !important;
    }
    [data-testid="stFileUploader"] {
        background: transparent !important;
        margin-bottom: 0px !important;
        display: flex !important;
        justify-content: flex-end !important;
        align-items: center !important;
        width: 100% !important;
    }
    [data-testid="stFileUploader"] > section,
    [data-testid="stFileUploaderDropzone"] {
        display: flex !important;
        flex-direction: row !important;
        justify-content: flex-end !important;
        align-items: center !important;
        gap: 16px !important;
        width: auto !important;
        margin-left: auto !important;
        border: none !important;
        outline: none !important;
        background: transparent !important;
        box-shadow: none !important;
        padding: 0 !important;
        min-height: auto !important;
    }
    [data-testid="stFileUploader"] section:hover,
    [data-testid="stFileUploader"] section:focus,
    [data-testid="stFileUploader"] section:active,
    [data-testid="stFileUploaderDropzone"]:hover,
    [data-testid="stFileUploaderDropzone"]:focus,
    [data-testid="stFileUploaderDropzone"]:active {
        border: none !important;
        outline: none !important;
        background: transparent !important;
        box-shadow: none !important;
    }

    /* Dòng 200MB per file... đứng trước (order: 1) */
    [data-testid="stFileUploaderDropzoneInstructions"],
    [data-testid="stFileUploaderDropzone"] > div:last-child {
        order: 1 !important;
        display: flex !important;
        align-items: center !important;
        font-size: 12.5px !important;
        color: var(--text-muted) !important;
        white-space: nowrap !important;
        margin: 0 !important;
        padding: 0 !important;
    }
    [data-testid="stFileUploaderDropzoneInstructions"] span:first-child:not(:only-child) {
        display: none !important;
    }
    [data-testid="stFileUploaderDropzoneInstructions"] small,
    [data-testid="stFileUploaderDropzone"] small {
        font-size: 12px !important;
        color: var(--text-muted) !important;
    }

    /* Nút Upload đứng sau (order: 2, nằm sát mép phải ngoài cùng) */
    [data-testid="stFileUploaderDropzone"] > div:first-child {
        order: 2 !important;
        display: flex !important;
        align-items: center !important;
        margin: 0 !important;
    }
    [data-testid="stFileUploader"] button {
        order: 2 !important;
        border-radius: 6px !important;
        margin: 0 !important;
    }

    /* Timeline Scrubber Slider */
    div[data-baseweb="slider"] {
        margin-top: 2px;
    }
    div[data-baseweb="slider"] div[role="slider"] {
        background-color: var(--accent) !important;
        border: 2px solid #08090d !important;
        width: 14px !important;
        height: 14px !important;
        box-shadow: 0 1px 4px rgba(0, 0, 0, 0.6) !important;
    }
    div[data-baseweb="slider"] div[data-testid="stSliderTickBar"] {
        background: var(--bg-elevated) !important;
    }
    div[data-baseweb="slider"] div:nth-child(1) div:nth-child(1) {
        background: var(--accent) !important;
    }

    /* Khung nhãn thời gian timeline */
    .timecode-chip {
        background: var(--bg-card);
        border: 1px solid var(--border-subtle);
        border-radius: 4px;
        padding: 5px 10px;
        font-family: 'JetBrains Mono', monospace;
        font-size: 12.5px;
        font-weight: 500;
        color: #e5e7eb;
        text-align: center;
        letter-spacing: 0.3px;
        white-space: nowrap;
        margin-top: 2px;
    }

    /* Video player */
    video {
        border-radius: 6px;
        border: 1px solid var(--border-subtle);
        box-shadow: 0 8px 30px rgba(0, 0, 0, 0.5);
    }

    /* Thông báo thành công */
    .success-card {
        background: rgba(16, 185, 129, 0.08);
        border: 1px solid rgba(16, 185, 129, 0.25);
        border-radius: 6px;
        padding: 10px 14px;
        display: flex;
        align-items: center;
        gap: 10px;
        margin-bottom: 12px;
        font-size: 13px;
        color: #10b981;
        font-weight: 500;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ==============================================================================
# 2. THUẬT TOÁN XÓA LOGO NỘI SUY VIỀN (BILINEAR BORDER INTERPOLATION)
# ==============================================================================
def apply_border_interpolation(frame: np.ndarray, regions: List[Tuple[int, int, int, int]]) -> np.ndarray:
    """Thuật toán chuẩn 123Apps: Bilinear Border Interpolation.
    Lấy màu từ 4 mép viền ngoài hòa trộn vào trung tâm, hoàn toàn không lộ viền.
    """
    display_frame = frame.copy()
    fh, fw = display_frame.shape[:2]

    for (rx, ry, rw, rh) in regions:
        x1 = max(0, int(rx))
        y1 = max(0, int(ry))
        x2 = min(fw, int(rx + rw))
        y2 = min(fh, int(ry + rh))
        w = x2 - x1
        h = y2 - y1

        if w > 2 and h > 2:
            y_top = max(0, y1 - 1)
            y_bot = min(fh - 1, y2)
            x_left = max(0, x1 - 1)
            x_right = min(fw - 1, x2)

            top = display_frame[y_top, x1:x2, :].astype(np.float32)
            bottom = display_frame[y_bot, x1:x2, :].astype(np.float32)
            left = display_frame[y1:y2, x_left, :].astype(np.float32)
            right = display_frame[y1:y2, x_right, :].astype(np.float32)

            dy = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
            dx = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :, None]

            v_interp = (1.0 - dy) * top[None, :, :] + dy * bottom[None, :, :]
            h_interp = (1.0 - dx) * left[:, None, :] + dx * right[:, None, :]

            total = float(w + h)
            wy = w / total
            wx = h / total

            interp = wy * v_interp + wx * h_interp
            display_frame[y1:y2, x1:x2] = np.clip(interp, 0, 255).astype(np.uint8)

    return display_frame


# ==============================================================================
# 3. TIỆN ÍCH DỌN DẸP TIẾN TRÌNH & SESSION STATE
# ==============================================================================
def kill_active_ffmpeg():
    """Dừng triệt để tiến trình FFmpeg đang chạy nền trên Windows/hệ thống."""
    proc = st.session_state.get("ffmpeg_proc")
    if proc:
        try:
            proc.terminate()
            proc.kill()
        except Exception:
            pass
        try:
            if hasattr(proc, "pid") and proc.pid:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creation_flags() if callable(creation_flags) else 0,
                )
        except Exception:
            pass
        st.session_state.ffmpeg_proc = None

if "temp_video_path" not in st.session_state:
    st.session_state.temp_video_path = None
if "video_info" not in st.session_state:
    st.session_state.video_info = None
if "applied" not in st.session_state:
    st.session_state.applied = False
if "is_rendering" not in st.session_state:
    st.session_state.is_rendering = False
if "output_video_path" not in st.session_state:
    st.session_state.output_video_path = None
if "current_sec" not in st.session_state:
    st.session_state.current_sec = 0.0
if "ffmpeg_proc" not in st.session_state:
    st.session_state.ffmpeg_proc = None

# Danh sách các ô xóa logo trên video (ban đầu rỗng [])
if "boxes" not in st.session_state:
    st.session_state.boxes = []

# Đồng bộ danh sách ô từ component khi người dùng thao tác trên video
cropper_val = st.session_state.get("video_cropper_component")
if cropper_val:
    if isinstance(cropper_val, list):
        st.session_state.boxes = cropper_val
    elif isinstance(cropper_val, dict):
        if "boxes" in cropper_val:
            st.session_state.boxes = cropper_val["boxes"]
        if cropper_val.get("trigger_apply") and len(st.session_state.boxes) > 0 and not st.session_state.is_rendering:
            st.session_state.applied = True
            st.session_state.is_rendering = True
            st.session_state.output_video_path = None
            if "video_cropper_component" in st.session_state:
                del st.session_state["video_cropper_component"]





# ==============================================================================
# 4. TÌM KIẾM FFMPEG
# ==============================================================================
ffmpeg_path, ffprobe_path = find_ffmpeg()
if not ffmpeg_path:
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")


# ==============================================================================
# 5. KHU VỰC CHÍNH: TOP BAR & THÔNG TIN VIDEO
# ==============================================================================
col_title, col_upload = st.columns([1, 1])

with col_title:
    if st.session_state.video_info and st.session_state.get("saved_file_name"):
        fname = st.session_state.saved_file_name
        info = st.session_state.video_info
        dur_m, dur_s = divmod(int(info.duration), 60)
        st.markdown(
            f"""
            <div class="brand-group">
                {_LOGO_HTML}
                <span class="brand-title">mtr-remove-logo</span>
            </div>
            <div class="file-meta-strip" style="margin-top: 6px;">
                <span class="meta-chip highlight">{fname}</span>
                <span class="meta-chip"><span class="val-mono">{info.display_width} × {info.display_height}</span></span>
                <span class="meta-chip"><span class="val-mono">{dur_m:02d}:{dur_s:02d}</span></span>
                <span class="meta-chip"><span class="val-mono">{info.fps:.0f} FPS</span></span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f"""
            <div class="brand-group">
                {_LOGO_HTML}
                <span class="brand-title">mtr-remove-logo</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

with col_upload:
    uploaded_file = st.file_uploader(
        "Tải video lên",
        type=["mp4", "mov", "mkv", "avi", "webm", "m4v"],
        label_visibility="collapsed",
    )

# Nạp video (chỉ 1 lần duy nhất khi file thay đổi)
if uploaded_file is not None:
    current_name = getattr(uploaded_file, "name", "uploaded_video.mp4")
    if st.session_state.get("saved_file_name") != current_name:
        st.session_state.saved_file_name = current_name

        old_temp = st.session_state.get("temp_video_path")
        if old_temp and os.path.isfile(old_temp):
            try:
                os.unlink(old_temp)
            except Exception:
                pass

        tfile = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(current_name)[1])
        tfile.write(uploaded_file.read())
        tfile.flush()
        tfile.close()

        kill_active_ffmpeg()
        st.session_state.temp_video_path = tfile.name
        st.session_state.applied = False
        st.session_state.is_rendering = False
        st.session_state.output_video_path = None
        st.session_state.current_sec = 0.0

        if ffprobe_path:
            try:
                st.session_state.video_info = probe_video(ffprobe_path, tfile.name)
            except Exception:
                st.session_state.video_info = None

        if not st.session_state.video_info:
            cap = cv2.VideoCapture(tfile.name)
            vw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1280
            vh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 720
            fps = float(cap.get(cv2.CAP_PROP_FPS)) or 30.0
            fc = float(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1.0
            dur = fc / fps if fps > 0 else 1.0
            cap.release()
            st.session_state.video_info = VideoInfo(
                path=tfile.name, duration=dur, width=vw, height=vh,
                display_width=vw, display_height=vh, fps=fps,
                rotation=0, codec="h264", has_audio=True
            )

        # Khởi tạo vùng chọn rỗng
        st.session_state.boxes = []
        if "cached_frame_key" in st.session_state:
            del st.session_state["cached_frame_key"]
        if "cached_img_b64" in st.session_state:
            del st.session_state["cached_img_b64"]
        if "video_cropper_component" in st.session_state:
            del st.session_state["video_cropper_component"]




# ==============================================================================
# 6. SIDEBAR BÊN TRÁI: ĐIỀU KHIỂN & CẤU HÌNH XỬ LÝ
# ==============================================================================
with st.sidebar:

    num_boxes = len(st.session_state.boxes)

    st.markdown(
        """
        <div class="sb-header">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <polygon points="12 2 2 7 12 12 22 7 12 2"/>
                <polyline points="2 17 12 22 22 17"/>
                <polyline points="2 12 12 17 22 12"/>
            </svg>
            Danh sách vùng chọn
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.session_state.applied:
        st.markdown(f'<div class="status-pill applied">Đã xử lý xong {num_boxes} vùng logo</div>', unsafe_allow_html=True)
    elif not st.session_state.video_info:
        st.markdown('<div class="status-pill empty">Chưa nạp video</div>', unsafe_allow_html=True)
    elif num_boxes == 0:
        st.markdown('<div class="status-pill empty">Chưa có ô chọn nào trên video</div>', unsafe_allow_html=True)
    else:
        # Hiển thị từng vùng chọn với kích thước và tọa độ
        for idx, b in enumerate(st.session_state.boxes):
            bw = int(b.get("w", 0))
            bh = int(b.get("h", 0))
            bx = int(b.get("x", 0))
            by = int(b.get("y", 0))
            st.markdown(
                f"<div class='box-item-card'>"
                f"<div class='box-item-left'>"
                f"<span class='box-item-id'>#{idx + 1}</span>"
                f"<span class='box-item-dim'>{bw} × {bh} px</span>"
                f"</div>"
                f"<span style='font-size:11px; color:#6b7280; font-family:JetBrains Mono, monospace;'>({bx}, {by})</span>"
                f"</div>",
                unsafe_allow_html=True,
            )

        if not st.session_state.applied:
            st.markdown("<div style='height: 4px;'></div>", unsafe_allow_html=True)
            if st.button("Xóa tất cả các ô", type="secondary", use_container_width=True):
                st.session_state.boxes = []
                if "video_cropper_component" in st.session_state:
                    del st.session_state["video_cropper_component"]
                st.rerun()

    # Cấu hình thuật toán
    st.markdown(
        """
        <div class="sb-header" style="margin-top: 18px;">
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
                <circle cx="12" cy="12" r="3"/>
                <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1 0 2.83 2 2 0 0 1-2.83 0l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-2 2 2 2 0 0 1-2-2v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83 0 2 2 0 0 1 0-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1-2-2 2 2 0 0 1 2-2h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 0-2.83 2 2 0 0 1 2.83 0l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 2-2 2 2 0 0 1 2 2v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 0 2 2 0 0 1 0 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 2 2 2 2 0 0 1-2 2h-.09a1.65 1.65 0 0 0-1.51 1z"/>
            </svg>
            Thuật toán xử lý
        </div>
        """,
        unsafe_allow_html=True,
    )

    algo_choice = st.radio(
        "Phương pháp xóa",
        ["Nội suy viền (Delogo)", "Làm mờ mịn (Soft BoxBlur)"],
        index=0,
        label_visibility="collapsed",
        key="algo_choice_radio",
    )

    st.markdown("<div style='height: 20px;'></div>", unsafe_allow_html=True)

    is_rendering = bool(st.session_state.get("is_rendering", False))
    has_output = bool(st.session_state.applied and not is_rendering and st.session_state.output_video_path and os.path.isfile(st.session_state.output_video_path))
    has_boxes = len(st.session_state.boxes) > 0

    col_btn_1, col_btn_2 = st.columns(2)

    if has_output:
        # TRẠNG THÁI 3: ĐÃ XỬ LÝ XONG -> Hiện nút Tải về & Chỉnh sửa lại
        with col_btn_1:
            if st.button("Chỉnh sửa lại", type="secondary", use_container_width=True, key="btn_action_reedit"):
                st.session_state.applied = False
                st.session_state.is_rendering = False
                st.session_state.output_video_path = None
                st.rerun()

        with col_btn_2:
            base_orig = os.path.splitext(st.session_state.get("saved_file_name", "video"))[0]
            out_name = f"{base_orig}_no_logo.mp4"
            with open(st.session_state.output_video_path, "rb") as f:
                v_data = f.read()
            st.download_button(
                label="Tải video về",
                data=v_data,
                file_name=out_name,
                mime="video/mp4",
                type="primary",
                use_container_width=True,
                key="btn_action_download",
            )
    elif is_rendering:
        # TRẠNG THÁI 2: ĐANG KẾT XUẤT VIDEO -> CHỈ DUY NHẤT 2 NÚT NÀY
        with col_btn_1:
            # Nút Hủy bỏ - DỪNG FFMPEG TỨC THÌ VÀ QUAY VỀ MÀN HÌNH CHỈNH SỬA
            if st.button("Hủy bỏ", type="secondary", use_container_width=True, key="btn_cancel_render"):
                kill_active_ffmpeg()
                st.session_state.is_rendering = False
                st.session_state.applied = False
                st.session_state.output_video_path = None
                if "video_cropper_component" in st.session_state:
                    del st.session_state["video_cropper_component"]
                st.rerun()

        with col_btn_2:
            # Nút Đang xử lý... - Khóa không cho bấm, rê chuột không đổi màu
            st.button("Đang xử lý...", type="primary", use_container_width=True, disabled=True, key="btn_processing_indicator")
    else:
        # TRẠNG THÁI 1: ĐANG CHỌN Ô (CHƯA XỬ LÝ)
        with col_btn_1:
            if st.button("Hủy bỏ", type="secondary", use_container_width=True, key="btn_clear_boxes"):
                if has_boxes:
                    st.session_state.boxes = []
                    if "video_cropper_component" in st.session_state:
                        del st.session_state["video_cropper_component"]
                    st.rerun()

        with col_btn_2:
            if st.button("Áp dụng", type="primary", use_container_width=True, key="btn_start_render"):
                if not st.session_state.temp_video_path or not st.session_state.video_info:
                    st.toast("Vui lòng tải video lên trước!", icon="⚠️")
                elif len(st.session_state.boxes) == 0:
                    st.toast("Vui lòng tạo ít nhất 1 ô chọn logo trên video!", icon="⚠️")
                else:
                    kill_active_ffmpeg()
                    st.session_state.applied = True
                    st.session_state.is_rendering = True
                    st.session_state.output_video_path = None
                    if "video_cropper_component" in st.session_state:
                        del st.session_state["video_cropper_component"]
                    st.rerun()




# ==============================================================================
# 7. KHU VỰC HIỂN THỊ CHÍNH (KHUNG HÌNH VIDEO & BỘ CHỌN VÙNG)
# ==============================================================================
if not st.session_state.temp_video_path or not st.session_state.video_info:
    # Trạng thái rỗng chuyên nghiệp
    st.markdown(
        """
        <div class="empty-canvas">
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                <rect x="2" y="4" width="20" height="16" rx="3"/>
                <path d="m10 9 5 3-5 3V9z"/>
            </svg>
            <div class="empty-title">Chưa có video nào được tải lên</div>
            <div class="empty-hint">Kéo thả tệp video vào khu vực upload</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
else:
    info = st.session_state.video_info
    video_path = st.session_state.temp_video_path

    # Danh sách các vùng logo thực tế cần xóa
    regions = [
        (int(b["x"]), int(b["y"]), int(b["w"]), int(b["h"]))
        for b in st.session_state.boxes
        if b.get("w", 0) > 0 and b.get("h", 0) > 0
    ]

    # --------------------------------------------------------------------------
    # TRƯỜNG HỢP 1: KHI CHƯA ÁP DỤNG -> XEM KHUNG HÌNH TRỰC QUAN & CHỌN NHIỀU VÙNG
    # --------------------------------------------------------------------------
    if not st.session_state.applied:
        # Đọc khung hình tại thời điểm hiện tại (có cache để không đọc lại đĩa khi người dùng kéo ô)
        cur_sec = float(st.session_state.current_sec)
        cache_key = (video_path, cur_sec, info.rotation)
        if st.session_state.get("cached_frame_key") != cache_key or "cached_img_b64" not in st.session_state:
            frame_bgr = None
            try:
                frame_bgr = read_frame_at(video_path, cur_sec, info.rotation)
            except Exception:
                pass

            if frame_bgr is None:
                cap = cv2.VideoCapture(video_path)
                cap.set(cv2.CAP_PROP_POS_MSEC, cur_sec * 1000.0)
                ok, frame_bgr = cap.read()
                cap.release()

            if frame_bgr is None or frame_bgr.size == 0:
                frame_bgr = np.zeros((info.display_height, info.display_width, 3), dtype=np.uint8)

            # Chuyển frame thành base64 JPEG để đưa vào web_cropper component
            ok, buf = cv2.imencode(".jpg", frame_bgr, [cv2.IMWRITE_JPEG_QUALITY, 85])
            if ok:
                img_b64 = "data:image/jpeg;base64," + base64.b64encode(buf).decode("utf-8")
            else:
                img_b64 = ""
            st.session_state.cached_frame_key = cache_key
            st.session_state.cached_img_b64 = img_b64
        else:
            img_b64 = st.session_state.cached_img_b64

        # HIỂN THỊ BỘ CHỌN VÙNG TRÊN VIDEO
        res_cropper = _video_cropper(
            image_data=img_b64,
            boxes=st.session_state.boxes,
            video_width=info.display_width,
            video_height=info.display_height,
            key="video_cropper_component",
        )
        if res_cropper:
            new_list = res_cropper if isinstance(res_cropper, list) else res_cropper.get("boxes")
            if new_list is not None and new_list != st.session_state.boxes:
                st.session_state.boxes = new_list
                if isinstance(res_cropper, dict) and res_cropper.get("trigger_apply"):
                    st.session_state.applied = True
                    st.session_state.is_rendering = True
                    st.session_state.output_video_path = None
                    if "video_cropper_component" in st.session_state:
                        del st.session_state["video_cropper_component"]
                    st.rerun()

        # Thanh timeline scrubber bên dưới video
        col_sl, col_tx = st.columns([8.2, 1.8])
        with col_sl:
            st.session_state.current_sec = st.slider(
                "Dòng thời gian",
                min_value=0.0,
                max_value=max(0.1, float(round(info.duration, 1))),
                value=float(st.session_state.current_sec),
                step=0.1,
                label_visibility="collapsed",
                key="timeline_slider",
            )
        with col_tx:
            m, s = divmod(int(st.session_state.current_sec), 60)
            tm, ts = divmod(int(info.duration), 60)
            st.markdown(
                f"<div class='timecode-chip'>{m:02d}:{s:02d} / {tm:02d}:{ts:02d}</div>",
                unsafe_allow_html=True,
            )

    # --------------------------------------------------------------------------
    # TRƯỜNG HỢP 2: KHI ĐÃ ẤN ÁP DỤNG -> XỬ LÝ & PHÁT VIDEO ĐÃ XÓA LOGO
    # --------------------------------------------------------------------------
    else:
        # Nếu đang trong tiến trình kết xuất video đã xóa logo
        if st.session_state.get("is_rendering", False):
            if not ffmpeg_path:
                st.error("Không tìm thấy FFmpeg trên hệ thống! Vui lòng kiểm tra cài đặt.")
                st.session_state.is_rendering = False
            else:
                out_temp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
                out_temp.close()
                out_path = out_temp.name

                use_blur = (st.session_state.get("algo_choice_radio") == "Làm mờ mịn (Soft BoxBlur)")

                if use_blur:
                    cmd = build_multi_blur_cmd(
                        ffmpeg_path=ffmpeg_path,
                        info=st.session_state.video_info,
                        input_path=st.session_state.temp_video_path,
                        output_path=out_path,
                        regions=regions,
                        encoder="libx264",
                        crf=18,
                        use_nvenc=False,
                    )
                else:
                    cmd = build_multi_delogo_cmd(
                        ffmpeg_path=ffmpeg_path,
                        info=st.session_state.video_info,
                        input_path=st.session_state.temp_video_path,
                        output_path=out_path,
                        regions=regions,
                        encoder="libx264",
                        crf=18,
                        use_nvenc=False,
                    )

                prog = st.progress(0)
                stat = st.empty()
                stat.markdown(
                    "<div style='font-size:13px; color:var(--text-secondary); margin-bottom:8px;'>Đang tiến hành kết xuất video với FFmpeg...</div>",
                    unsafe_allow_html=True
                )

                try:
                    p = subprocess.Popen(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        universal_newlines=True,
                        creationflags=creation_flags(),
                    )
                    st.session_state.ffmpeg_proc = p
                    tot_d = max(1.0, info.duration)
                    for line in p.stdout:
                        if not st.session_state.get("is_rendering", False):
                            break
                        line = line.strip()
                        if line.startswith("out_time_us="):
                            try:
                                us = int(line.split("=")[1])
                                pct = int(min(99, max(0, (us / 1_000_000.0 / tot_d) * 100)))
                                prog.progress(pct)
                                stat.markdown(
                                    f"<div style='font-size:13px; color:var(--text-secondary); margin-bottom:8px;'>Đang tiến hành kết xuất video: <b style='color:var(--accent); font-family:JetBrains Mono, monospace;'>{pct}%</b></div>",
                                    unsafe_allow_html=True
                                )
                            except (ValueError, IndexError, ZeroDivisionError):
                                pass
                    p.wait()

                    if st.session_state.get("is_rendering", False) and p.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 0:
                        prog.progress(100)
                        stat.empty()
                        prog.empty()
                        st.session_state.output_video_path = out_path
                        st.session_state.is_rendering = False
                        st.session_state.ffmpeg_proc = None
                        st.rerun()
                    elif st.session_state.get("is_rendering", False):
                        st.session_state.is_rendering = False
                        st.session_state.ffmpeg_proc = None
                        stat.markdown("<div style='color:#ef4444; font-size:13px;'>Quá trình xử lý thất bại! Vui lòng thử lại.</div>", unsafe_allow_html=True)
                except Exception as e:
                    if type(e).__name__ in ("RerunException", "StopException"):
                        raise e
                    st.session_state.is_rendering = False
                    st.session_state.ffmpeg_proc = None
                    stat.markdown(f"<div style='color:#ef4444; font-size:13px;'>Lỗi: {e}</div>", unsafe_allow_html=True)

        # HIỂN THỊ VIDEO PLAYER ĐÃ XÓA LOGO ĐỂ PHÁT XEM TRỰC TIẾP
        if st.session_state.output_video_path and os.path.isfile(st.session_state.output_video_path):
            # Khung phát video đã xóa logo
            st.video(st.session_state.output_video_path)

            # Nút tải video về máy
            base_orig = os.path.splitext(st.session_state.get("saved_file_name", "video"))[0]
            out_name = f"{base_orig}_no_logo.mp4"

            with open(st.session_state.output_video_path, "rb") as f:
                v_bytes = f.read()

            st.download_button(
                label="Tải video hoàn tất về máy (.mp4)",
                data=v_bytes,
                file_name=out_name,
                mime="video/mp4",
                type="primary",
                use_container_width=True,
            )
