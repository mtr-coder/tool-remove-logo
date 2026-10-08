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
from core.processor import build_multi_delogo_cmd, read_frame_at

# Đăng ký custom component cho phép kéo thả ô trực tiếp trên màn hình video
_COMPONENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_cropper")
_video_cropper = components.declare_component("video_cropper", path=_COMPONENT_DIR)



# ==============================================================================
# 1. CẤU HÌNH TRANG & GIAO DIỆN STREAMLIT
# ==============================================================================
st.set_page_config(
    page_title="mtr-remove-logo-video",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    /* Nền toàn trang */
    .stApp {
        background-color: #0f0f12;
        color: #e6e6e6;
        font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Roboto", sans-serif;
    }

    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background-color: #16161a;
        border-right: 1px solid #23232a;
        min-width: 310px;
        max-width: 350px;
    }
    section[data-testid="stSidebar"] .block-container {
        padding-top: 1.5rem;
        padding-left: 1.2rem;
        padding-right: 1.2rem;
    }

    /* Tiêu đề bên trái */
    .title-label {
        font-size: 20px;
        font-weight: 700;
        color: #ffffff;
        margin-bottom: 1.2rem;
        letter-spacing: 0.3px;
    }

    /* Card hướng dẫn trực quan */
    .instruction-card {
        background-color: #1c1c22;
        border: 1px solid #2a2a34;
        border-radius: 4px;
        padding: 20px 14px;
        text-align: center;
        margin-bottom: 1.2rem;
    }
    .instruction-card p {
        color: #b0b0b8;
        font-size: 13px;
        line-height: 1.4;
        margin-top: 12px;
        margin-bottom: 0px;
    }

    /* Nhãn trạng thái số vùng */
    .count-label-none {
        color: #888888;
        font-size: 13px;
        text-align: center;
        margin-bottom: 1rem;
    }
    .count-label-active {
        color: #fcd535;
        font-size: 13px;
        font-weight: 600;
        text-align: center;
        margin-bottom: 1rem;
    }
    .count-label-applied {
        color: #4cd964;
        font-size: 13px;
        font-weight: 700;
        text-align: center;
        margin-bottom: 1rem;
    }

    /* Nút bấm chuẩn Flat 3px */
    div.stButton > button,
    div.stDownloadButton > button {
        border-radius: 3px !important;
        font-weight: 600 !important;
        font-size: 13px !important;
        padding: 0.5rem 1rem !important;
        transition: all 0.2s ease;
    }

    /* Nút Primary (Vàng) */
    div.stButton > button[kind="primary"],
    div.stButton > button[data-testid="baseButton-primary"],
    div.stDownloadButton > button[kind="primary"],
    div.stDownloadButton > button[data-testid="baseButton-primary"] {
        background-color: #fcd535 !important;
        color: #111111 !important;
        border: none !important;
    }
    div.stButton > button[kind="primary"]:hover,
    div.stButton > button[data-testid="baseButton-primary"]:hover,
    div.stDownloadButton > button[kind="primary"]:hover,
    div.stDownloadButton > button[data-testid="baseButton-primary"]:hover {
        background-color: #ffe054 !important;
        color: #000000 !important;
    }

    /* Nút Secondary (Đen xám) */
    div.stButton > button[kind="secondary"],
    div.stButton > button[data-testid="baseButton-secondary"],
    div.stDownloadButton > button[kind="secondary"],
    div.stDownloadButton > button[data-testid="baseButton-secondary"] {
        background-color: #24242c !important;
        color: #cccccc !important;
        border: 1px solid #33333d !important;
    }
    div.stButton > button[kind="secondary"]:hover,
    div.stButton > button[data-testid="baseButton-secondary"]:hover,
    div.stDownloadButton > button[kind="secondary"]:hover,
    div.stDownloadButton > button[data-testid="baseButton-secondary"]:hover {
        background-color: #2e2e38 !important;
        color: #ffffff !important;
        border-color: #444452 !important;
    }

    /* Khung rỗng xem trước khi chưa có video */
    .empty-canvas {
        background-color: #111115;
        border: 1px dashed #2a2a34;
        border-radius: 4px;
        height: 480px;
        display: flex;
        align-items: center;
        justify-content: center;
        color: #777788;
        font-size: 15px;
        font-weight: 500;
    }

    /* Top bar */
    .video-title-bar {
        font-size: 14px;
        color: #888899;
        font-weight: 500;
        padding-top: 8px;
    }

    /* Đổi màu slider sang màu Vàng #fcd535 */
    div[data-baseweb="slider"] div[role="slider"] {
        background-color: #fcd535 !important;
        border-color: #fcd535 !important;
    }
    div[data-baseweb="slider"] div[data-testid="stSliderTickBar"] {
        background: #2b2b36 !important;
    }
    div[data-baseweb="slider"] div:nth-child(1) div:nth-child(1) {
        background: #fcd535 !important;
    }

    /* Video player căn giữa đẹp mắt */
    video {
        border-radius: 4px;
        border: 1px solid #23232a;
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
# 3. SESSION STATE
# ==============================================================================
if "temp_video_path" not in st.session_state:
    st.session_state.temp_video_path = None
if "video_info" not in st.session_state:
    st.session_state.video_info = None
if "applied" not in st.session_state:
    st.session_state.applied = False
if "output_video_path" not in st.session_state:
    st.session_state.output_video_path = None
if "current_sec" not in st.session_state:
    st.session_state.current_sec = 0.0

# Tọa độ ô chọn mặc định
if "box_x" not in st.session_state:
    st.session_state.box_x = 30
if "box_y" not in st.session_state:
    st.session_state.box_y = 30
if "box_w" not in st.session_state:
    st.session_state.box_w = 200
if "box_h" not in st.session_state:
    st.session_state.box_h = 70

# Đồng bộ tọa độ nếu người dùng vừa kéo thả chuột trực tiếp trên video
cropper_val = st.session_state.get("video_cropper_box")
if cropper_val and isinstance(cropper_val, dict) and "x" in cropper_val:
    cur_tuple = (int(cropper_val["x"]), int(cropper_val["y"]), int(cropper_val["w"]), int(cropper_val["h"]))
    last_tuple = st.session_state.get("_last_cropper_sync")
    if cur_tuple != last_tuple:
        st.session_state._last_cropper_sync = cur_tuple
        st.session_state.box_x = cur_tuple[0]
        st.session_state.box_y = cur_tuple[1]
        st.session_state.box_w = cur_tuple[2]
        st.session_state.box_h = cur_tuple[3]



# ==============================================================================
# 4. TÌM KIẾM FFMPEG
# ==============================================================================
ffmpeg_path, ffprobe_path = find_ffmpeg()
if not ffmpeg_path:
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")


# ==============================================================================
# 5. KHU VỰC CHÍNH: TOP BAR
# ==============================================================================
col_title, col_upload = st.columns([3, 2])

with col_title:
    if st.session_state.video_info and st.session_state.get("saved_file_name"):
        fname = st.session_state.saved_file_name
        st.markdown(f'<div class="video-title-bar">Tệp đang mở: <b>{fname}</b></div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="video-title-bar">Chưa chọn tệp video nào</div>', unsafe_allow_html=True)

with col_upload:
    uploaded_file = st.file_uploader(
        "Tải video lên",
        type=["mp4", "mov", "mkv", "avi", "webm", "m4v"],
        label_visibility="collapsed",
    )

# Nạp video (chỉ 1 lần duy nhất, không loop)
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

        st.session_state.temp_video_path = tfile.name
        st.session_state.applied = False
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

        # Đặt vị trí mặc định ở góc trên bên trái (khu vực thường có logo như trong video mẫu)
        vw = st.session_state.video_info.display_width
        vh = st.session_state.video_info.display_height
        st.session_state.box_w = max(100, int(vw * 0.22))
        st.session_state.box_h = max(40, int(vh * 0.09))
        st.session_state.box_x = max(20, int(vw * 0.03))
        st.session_state.box_y = max(20, int(vh * 0.04))
        st.session_state._last_cropper_sync = None
        if "video_cropper_box" in st.session_state:
            del st.session_state["video_cropper_box"]



# ==============================================================================
# 6. SIDEBAR BÊN TRÁI: ĐIỀU KHIỂN Ô XÓA LOGO TRỰC QUAN
# ==============================================================================
with st.sidebar:
    st.markdown('<div class="title-label">Xóa logo</div>', unsafe_allow_html=True)

    svg_icon = '<svg width="60" height="44" viewBox="0 0 60 44" fill="none" xmlns="http://www.w3.org/2000/svg" style="display:inline-block; margin-top:4px;"><rect x="3" y="3" width="54" height="38" rx="2" stroke="#fcd535" stroke-width="1.8" stroke-dasharray="4 3" fill="rgba(252, 213, 53, 0.08)"/><line x1="30" y1="17" x2="30" y2="27" stroke="#fcd535" stroke-width="2" stroke-linecap="round"/><line x1="25" y1="22" x2="35" y2="22" stroke="#fcd535" stroke-width="2" stroke-linecap="round"/><polygon points="50,34 58,40 54,41 57,46 55,47 52,42 49,44" fill="#fcd535" stroke="#1c1c22" stroke-width="0.8"/></svg>'
    card_html = f'<div class="instruction-card">{svg_icon}<p>Chọn vị trí và điều chỉnh ô<br>để làm mờ logo trên video</p></div>'
    st.markdown(card_html, unsafe_allow_html=True)

    if st.session_state.applied:
        st.markdown('<div class="count-label-applied">Đã áp dụng xóa logo</div>', unsafe_allow_html=True)
    elif st.session_state.video_info:
        st.markdown('<div class="count-label-active">Đang chọn: 1 ô logo</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="count-label-none">Chưa chọn video nào</div>', unsafe_allow_html=True)

    # Bộ điều chỉnh ô trực quan (khi chưa áp dụng và có video)
    if st.session_state.video_info and not st.session_state.applied:
        vw = st.session_state.video_info.display_width
        vh = st.session_state.video_info.display_height

        st.markdown("<p style='color:#aaaaaa; font-size:12px; margin-bottom:4px; font-weight:600;'>VỊ TRÍ NHANH:</p>", unsafe_allow_html=True)
        cp1, cp2 = st.columns(2)
        with cp1:
            if st.button("↖ Góc trên-trái", type="secondary", use_container_width=True):
                st.session_state.box_x = int(vw * 0.03)
                st.session_state.box_y = int(vh * 0.04)
                st.session_state.box_w = int(vw * 0.25)
                st.session_state.box_h = int(vh * 0.09)
            if st.button("▬ Phụ đề dưới", type="secondary", use_container_width=True):
                st.session_state.box_x = int(vw * 0.15)
                st.session_state.box_y = int(vh * 0.82)
                st.session_state.box_w = int(vw * 0.70)
                st.session_state.box_h = int(vh * 0.12)
        with cp2:
            if st.button("↗ Góc trên-phải", type="secondary", use_container_width=True):
                st.session_state.box_w = int(vw * 0.25)
                st.session_state.box_h = int(vh * 0.09)
                st.session_state.box_x = int(vw * 0.72)
                st.session_state.box_y = int(vh * 0.04)
            if st.button("↘ Góc dưới-phải", type="secondary", use_container_width=True):
                st.session_state.box_w = int(vw * 0.25)
                st.session_state.box_h = int(vh * 0.09)
                st.session_state.box_x = int(vw * 0.72)
                st.session_state.box_y = int(vh * 0.85)

        st.markdown("<p style='color:#aaaaaa; font-size:12px; margin-top:10px; margin-bottom:4px; font-weight:600;'>ĐIỀU CHỈNH Ô TRỰC QUAN:</p>", unsafe_allow_html=True)
        st.session_state.box_x = st.slider("Vị trí: Trái ↔ Phải", 0, max(1, vw - 20), int(st.session_state.box_x), step=2)
        st.session_state.box_y = st.slider("Vị trí: Lên ↕ Xuống", 0, max(1, vh - 20), int(st.session_state.box_y), step=2)
        st.session_state.box_w = st.slider("Kích thước: Chiều rộng", 20, max(20, vw - st.session_state.box_x), int(st.session_state.box_w), step=2)
        st.session_state.box_h = st.slider("Kích thước: Chiều cao", 15, max(15, vh - st.session_state.box_y), int(st.session_state.box_h), step=2)

    st.markdown("<div style='height: 30px;'></div>", unsafe_allow_html=True)

    # 2 Nút bấm dưới đáy Sidebar
    col_btn_cancel, col_btn_apply = st.columns(2)

    with col_btn_cancel:
        btn_cancel_text = "Chỉnh sửa lại" if st.session_state.applied else "Hủy bỏ"
        if st.button(btn_cancel_text, type="secondary", use_container_width=True):
            st.session_state.applied = False
            st.session_state.output_video_path = None

    with col_btn_apply:
        btn_apply_text = "Xuất video" if st.session_state.applied else "Áp dụng"
        if st.button(btn_apply_text, type="primary", use_container_width=True):
            if not st.session_state.temp_video_path or not st.session_state.video_info:
                st.toast("Vui lòng tải video lên trước!", icon="⚠️")
            elif not st.session_state.applied:
                # Bước 1: Áp dụng và tạo video đã xóa logo
                st.session_state.applied = True
                st.session_state.trigger_render = True
            else:
                # Bước 2: Chuẩn bị xuất video
                st.session_state.trigger_export = True


# ==============================================================================
# 7. KHU VỰC HIỂN THỊ CHÍNH (DUY NHẤT 1 KHUNG MÀN HÌNH VIDEO)
# ==============================================================================
if not st.session_state.temp_video_path or not st.session_state.video_info:
    # Khi chưa nạp video
    st.markdown(
        """
        <div class="empty-canvas">
            Kéo thả video vào đây hoặc bấm 'Tải video lên' ở góc phải
        </div>
        """,
        unsafe_allow_html=True,
    )
else:
    info = st.session_state.video_info
    video_path = st.session_state.temp_video_path

    # Tọa độ ô hiện tại
    region = (
        int(st.session_state.box_x),
        int(st.session_state.box_y),
        int(st.session_state.box_w),
        int(st.session_state.box_h),
    )

    # --------------------------------------------------------------------------
    # TRƯỜNG HỢP 1: KHI CHƯA ÁP DỤNG -> XEM KHUNG HÌNH TRỰC QUAN & LÀM MỜ TỨC THÌ
    # --------------------------------------------------------------------------
    if not st.session_state.applied:
        # Đọc khung hình tại giây đã chọn
        cur_sec = float(st.session_state.current_sec)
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

        # Chuyển frame thành base64 JPEG để hiển thị trực quan
        ok, buf = cv2.imencode(".jpg", frame_bgr, [cv2.IMWRITE_JPEG_QUALITY, 85])
        if ok:
            img_b64 = "data:image/jpeg;base64," + base64.b64encode(buf).decode("utf-8")
        else:
            img_b64 = ""

        # HIỂN THỊ TRỰC TIẾP TRÊN VIDEO: CHO PHÉP KÉO THẢ, DI CHUYỂN, RESIZE Ô XÓA LOGO BẰNG CHUỘT
        _video_cropper(
            image_data=img_b64,
            box={
                "x": int(st.session_state.box_x),
                "y": int(st.session_state.box_y),
                "w": int(st.session_state.box_w),
                "h": int(st.session_state.box_h),
            },
            video_width=info.display_width,
            video_height=info.display_height,
            key="video_cropper_box",
        )

        # Thanh timeline trượt chọn giây bên dưới khung hình
        col_sl, col_tx = st.columns([8, 2])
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
                f"<div style='color:#aaaaaa; font-family:monospace; font-size:13px; font-weight:500; padding-top:6px;'>"
                f"{m:02d}:{s:02d} / {tm:02d}:{ts:02d}</div>",
                unsafe_allow_html=True,
            )

    # --------------------------------------------------------------------------
    # TRƯỜNG HỢP 2: KHI ĐÃ ẤN ÁP DỤNG -> PHÁT VIDEO THẬT ĐÃ XÓA LOGO
    # --------------------------------------------------------------------------
    else:
        # Nếu cần render video đã xóa logo
        if getattr(st.session_state, "trigger_render", False) or not st.session_state.output_video_path:
            st.session_state.trigger_render = False

            if not ffmpeg_path:
                st.error("Không tìm thấy FFmpeg trên hệ thống! Vui lòng kiểm tra packages.txt.")
            else:
                out_temp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
                out_temp.close()
                out_path = out_temp.name

                cmd = build_multi_delogo_cmd(
                    ffmpeg_path=ffmpeg_path,
                    info=st.session_state.video_info,
                    input_path=st.session_state.temp_video_path,
                    output_path=out_path,
                    regions=[region],
                    encoder="libx264",
                    crf=18,
                    use_nvenc=False,
                )

                prog = st.progress(0)
                stat = st.empty()
                stat.text("Đang xử lý xóa logo trên toàn bộ video...")

                try:
                    p = subprocess.Popen(
                        cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        universal_newlines=True,
                        creationflags=creation_flags(),
                    )
                    tot_d = max(1.0, info.duration)
                    for line in p.stdout:
                        line = line.strip()
                        if line.startswith("out_time_us="):
                            try:
                                us = int(line.split("=")[1])
                                pct = int(min(99, max(0, (us / 1_000_000.0 / tot_d) * 100)))
                                prog.progress(pct)
                                stat.text(f"Đang xử lý xóa logo: {pct}%")
                            except Exception:
                                pass
                    p.wait()

                    if p.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 0:
                        prog.progress(100)
                        stat.empty()
                        prog.empty()
                        st.session_state.output_video_path = out_path
                    else:
                        stat.text("Xử lý thất bại! Vui lòng thử lại.")
                except Exception as e:
                    stat.text(f"Lỗi: {e}")

        # HIỂN THỊ CHÍNH VIDEO PLAYER ĐÃ XÓA LOGO ĐỂ PHÁT XEM TRỰC TIẾP
        if st.session_state.output_video_path and os.path.isfile(st.session_state.output_video_path):
            st.markdown("<p style='color:#4cd964; font-weight:600; font-size:14px; margin-bottom:8px;'>✓ Video đã xóa logo (Bấm Play bên dưới để phát xem trực tiếp):</p>", unsafe_allow_html=True)
            # Khung phát video thật 100%
            st.video(st.session_state.output_video_path)

            # Nút tải video về máy
            base_orig = os.path.splitext(st.session_state.get("saved_file_name", "video"))[0]
            out_name = f"{base_orig}_no_logo.mp4"

            with open(st.session_state.output_video_path, "rb") as f:
                v_bytes = f.read()

            st.download_button(
                label="Tải video đã xóa logo về máy",
                data=v_bytes,
                file_name=out_name,
                mime="video/mp4",
                type="primary",
                use_container_width=True,
            )
