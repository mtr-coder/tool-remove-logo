"""mtr-remove-logo-video - Ứng dụng Web Streamlit xóa logo / watermark video.
Giao diện và thao tác kéo thả chuột chọn vùng trực tiếp trên video y hệt 100% ứng dụng Desktop.
"""

import os
import sys
import shutil
import tempfile
import subprocess
import time
from typing import List, Tuple

import cv2
import numpy as np
from PIL import Image
import streamlit as st

# Thư viện vẽ trực tiếp trên canvas bằng chuột
try:
    from streamlit_drawable_canvas import st_canvas
    CANVAS_AVAILABLE = True
except ImportError:
    CANVAS_AVAILABLE = False

from core.ffmpeg_utils import find_ffmpeg, creation_flags
from core.probe import probe_video, VideoInfo
from core.processor import build_multi_delogo_cmd, read_frame_at


# ==============================================================================
# 1. CẤU HÌNH TRANG & GIAO DIỆN STREAMLIT
# ==============================================================================
st.set_page_config(
    page_title="mtr-remove-logo-video",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS phong cách Đen - Vàng (Yellow-Black Modern Design) chuẩn xác như app desktop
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
        min-width: 300px;
        max-width: 340px;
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

    /* Đổi màu thanh trượt Slider sang màu Vàng #fcd535 */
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

    /* Khung canvas căn giữa */
    div[data-testid="stCanvas"] {
        margin: 0 auto;
        display: flex;
        justify-content: center;
        border: 1px solid #23232a;
        border-radius: 4px;
        background-color: #0b0b0e;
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
if "regions" not in st.session_state:
    st.session_state.regions = []  # Danh sách [(x, y, w, h), ...]
if "applied" not in st.session_state:
    st.session_state.applied = False
if "temp_video_path" not in st.session_state:
    st.session_state.temp_video_path = None
if "video_info" not in st.session_state:
    st.session_state.video_info = None
if "output_video_path" not in st.session_state:
    st.session_state.output_video_path = None
if "canvas_key_id" not in st.session_state:
    st.session_state.canvas_key_id = 0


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
    if st.session_state.video_info and st.session_state.temp_video_path:
        fname = os.path.basename(st.session_state.temp_video_path)
        st.markdown(f'<div class="video-title-bar">Tệp đang mở: <b>{fname}</b></div>', unsafe_allow_html=True)
    else:
        st.markdown('<div class="video-title-bar">Chưa chọn tệp video nào</div>', unsafe_allow_html=True)

with col_upload:
    uploaded_file = st.file_uploader(
        "Tải video lên",
        type=["mp4", "mov", "mkv", "avi", "webm", "m4v"],
        label_visibility="collapsed",
    )

# Khi người dùng chọn video mới
if uploaded_file is not None:
    current_name = getattr(uploaded_file, "name", "uploaded_video.mp4")
    if (st.session_state.temp_video_path is None or
            os.path.basename(st.session_state.temp_video_path) != current_name):
        tfile = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(current_name)[1])
        tfile.write(uploaded_file.read())
        tfile.flush()
        tfile.close()

        st.session_state.temp_video_path = tfile.name
        st.session_state.applied = False
        st.session_state.output_video_path = None
        st.session_state.regions = []
        st.session_state.canvas_key_id += 1

        # Đọc thông số video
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


# ==============================================================================
# 6. SIDEBAR BÊN TRÁI (TỐI GIẢN Y HỆT APP DESKTOP - KHÔNG CÓ SLIDER TỌA ĐỘ)
# ==============================================================================
with st.sidebar:
    # 1. Tiêu đề
    st.markdown('<div class="title-label">Xóa logo</div>', unsafe_allow_html=True)

    # 2. Card hướng dẫn trực quan
    svg_icon = '<svg width="60" height="44" viewBox="0 0 60 44" fill="none" xmlns="http://www.w3.org/2000/svg" style="display:inline-block; margin-top:4px;"><rect x="3" y="3" width="54" height="38" rx="2" stroke="#fcd535" stroke-width="1.8" stroke-dasharray="4 3" fill="rgba(252, 213, 53, 0.08)"/><line x1="30" y1="17" x2="30" y2="27" stroke="#fcd535" stroke-width="2" stroke-linecap="round"/><line x1="25" y1="22" x2="35" y2="22" stroke="#fcd535" stroke-width="2" stroke-linecap="round"/><polygon points="50,34 58,40 54,41 57,46 55,47 52,42 49,44" fill="#fcd535" stroke="#1c1c22" stroke-width="0.8"/></svg>'
    card_html = f'<div class="instruction-card">{svg_icon}<p>Chọn một hoặc nhiều vùng bạn muốn<br>loại bỏ khỏi video của mình</p></div>'
    st.markdown(card_html, unsafe_allow_html=True)

    # 3. Nhãn trạng thái số vùng
    num_regions = len(st.session_state.regions)
    if st.session_state.applied:
        st.markdown(f'<div class="count-label-applied">Đã áp dụng xóa {num_regions} vùng logo</div>', unsafe_allow_html=True)
    elif num_regions == 0:
        st.markdown('<div class="count-label-none">Chưa chọn vùng nào</div>', unsafe_allow_html=True)
    elif num_regions == 1:
        st.markdown('<div class="count-label-active">Đã chọn: 1 vùng logo</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="count-label-active">Đã chọn: {num_regions} vùng logo</div>', unsafe_allow_html=True)

    # Khoảng trống đẩy 2 nút xuống dưới đáy giống app desktop
    st.markdown("<div style='height: 140px;'></div>", unsafe_allow_html=True)

    # 4. Hai nút bấm dưới cùng: [ Hủy bỏ ] và [ Áp dụng ] / [ Xuất video ]
    col_btn_cancel, col_btn_apply = st.columns(2)

    with col_btn_cancel:
        btn_cancel_text = "Chỉnh sửa lại" if st.session_state.applied else "Hủy bỏ"
        if st.button(btn_cancel_text, type="secondary", use_container_width=True):
            if st.session_state.applied:
                st.session_state.applied = False
            else:
                st.session_state.regions = []
                st.session_state.canvas_key_id += 1
            st.rerun()

    with col_btn_apply:
        btn_apply_text = "Xuất video" if st.session_state.applied else "Áp dụng"
        if st.button(btn_apply_text, type="primary", use_container_width=True):
            if not st.session_state.temp_video_path or not st.session_state.video_info:
                st.toast("Vui lòng tải video lên trước!", icon="⚠️")
            elif not st.session_state.regions:
                st.toast("Vui lòng dùng chuột kéo chọn ít nhất 1 vùng logo trên video!", icon="⚠️")
            elif not st.session_state.applied:
                # Bước 1: Áp dụng xóa logo xem trước
                st.session_state.applied = True
                st.rerun()
            else:
                # Bước 2: Bắt đầu xuất video
                st.session_state.trigger_export = True


# ==============================================================================
# 7. KHUNG VIDEO & CANVAS KÉO THẢ CHUỘT TRỰC TIẾP TRÊN KHUNG HÌNH
# ==============================================================================
if not st.session_state.temp_video_path or not st.session_state.video_info:
    # Chưa tải video -> Hiển thị khung rỗng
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

    # Đọc khung hình tại thời điểm đang chọn
    current_sec = st.session_state.get("current_slider_sec", 0.0)

    try:
        frame_bgr = read_frame_at(video_path, current_sec, info.rotation)
    except Exception:
        cap = cv2.VideoCapture(video_path)
        cap.set(cv2.CAP_PROP_POS_MSEC, current_sec * 1000.0)
        ok, frame_bgr = cap.read()
        cap.release()
        if not ok or frame_bgr is None:
            frame_bgr = np.zeros((info.display_height, info.display_width, 3), dtype=np.uint8)

    # Chuyển BGR sang RGB cho PIL
    frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(frame_rgb)
    orig_w, orig_h = pil_img.size

    # Tính toán kích thước hiển thị vừa vặn khung hình (tối đa 900px chiều ngang)
    max_w = 900
    scale = min(1.0, max_w / orig_w)
    disp_w = int(orig_w * scale)
    disp_h = int(orig_h * scale)
    pil_resized = pil_img.resize((disp_w, disp_h), Image.Resampling.LANCZOS)

    # CHẾ ĐỘ 1: KÉO CHUỘT VẼ TRỰC TIẾP TRÊN KHUNG HÌNH (KHI CHƯA ÁP DỤNG)
    if not st.session_state.applied:
        if CANVAS_AVAILABLE:
            canvas_result = st_canvas(
                fill_color="rgba(252, 213, 53, 0.22)",  # Phủ vàng mờ
                stroke_width=2,
                stroke_color="#fcd535",                 # Viền vàng sang trọng
                background_image=pil_resized,
                update_streamlit=True,
                height=disp_h,
                width=disp_w,
                drawing_mode="rect",                    # Chế độ kéo chuột vẽ hình chữ nhật
                display_toolbar=False,                  # Ẩn thanh công cụ phụ, giữ giao diện sạch sẽ
                key=f"canvas_draw_{st.session_state.canvas_key_id}",
            )

            # Cập nhật danh sách vùng chọn từ các hình chữ nhật người dùng vẽ
            if canvas_result.json_data is not None:
                objects = canvas_result.json_data.get("objects", [])
                extracted = []
                for obj in objects:
                    if obj.get("type") == "rect":
                        ox = int(obj["left"] / scale)
                        oy = int(obj["top"] / scale)
                        ow = int((obj["width"] * obj.get("scaleX", 1.0)) / scale)
                        oh = int((obj["height"] * obj.get("scaleY", 1.0)) / scale)
                        if ow > 4 and oh > 4:
                            extracted.append((ox, oy, ow, oh))

                if extracted != st.session_state.regions:
                    st.session_state.regions = extracted
                    st.rerun()
        else:
            # Fallback nếu thiếu thư viện canvas
            st.image(pil_resized, use_column_width=True)
            st.info("💡 Bạn có thể kéo thả chuột chọn vùng khi đã cài `streamlit-drawable-canvas`.")

    # CHẾ ĐỘ 2: ĐÃ ÁP DỤNG -> HIỂN THỊ KẾT QUẢ ĐÃ XÓA LOGO BẰNG BILINEAR BORDER INTERPOLATION
    else:
        processed_bgr = apply_border_interpolation(frame_bgr, st.session_state.regions)
        # Vẽ viền nét mảnh màu vàng để định vị các vùng đã xóa
        for (rx, ry, rw, rh) in st.session_state.regions:
            cv2.rectangle(processed_bgr, (rx, ry), (rx + rw, ry + rh), (53, 213, 252), 1)

        processed_rgb = cv2.cvtColor(processed_bgr, cv2.COLOR_BGR2RGB)
        st.image(processed_rgb, use_column_width=True)

    # --------------------------------------------------------------------------
    # THANH PLAYER DƯỚI CÙNG VIDEO (Y HỆT APP DESKTOP: PLAY | TIMELINE | TIME)
    # --------------------------------------------------------------------------
    col_play, col_time_slider, col_time_txt = st.columns([1, 8, 2])

    with col_play:
        show_video = st.toggle("▶ Phát", value=False, help="Bật / Tắt phát video gốc")

    with col_time_slider:
        new_sec = st.slider(
            "Timeline",
            min_value=0.0,
            max_value=max(0.1, float(round(info.duration, 1))),
            value=float(current_sec),
            step=0.1,
            label_visibility="collapsed",
            key="slider_timeline",
        )
        if abs(new_sec - current_sec) > 0.05:
            st.session_state.current_slider_sec = new_sec
            st.session_state.canvas_key_id += 1
            st.rerun()

    with col_time_txt:
        cur_m, cur_s = divmod(int(current_sec), 60)
        tot_m, tot_s = divmod(int(info.duration), 60)
        st.markdown(
            f"<div style='color:#aaaaaa; font-family:monospace; font-size:13px; font-weight:500; padding-top:6px;'>"
            f"{cur_m:02d}:{cur_s:02d} / {tot_m:02d}:{tot_s:02d}</div>",
            unsafe_allow_html=True,
        )

    # Hiển thị video player khi người dùng bật nút Phát
    if show_video:
        st.video(video_path)


# ==============================================================================
# 8. TIẾN TRÌNH XUẤT VIDEO
# ==============================================================================
if getattr(st.session_state, "trigger_export", False):
    st.session_state.trigger_export = False

    if not ffmpeg_path:
        st.error("Không tìm thấy công cụ FFmpeg trên hệ thống! Vui lòng kiểm tra lại packages.txt.")
    else:
        regions_tuples = [(int(r[0]), int(r[1]), int(r[2]), int(r[3])) for r in st.session_state.regions]

        out_temp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
        out_temp.close()
        out_path = out_temp.name

        cmd = build_multi_delogo_cmd(
            ffmpeg_path=ffmpeg_path,
            info=st.session_state.video_info,
            input_path=st.session_state.temp_video_path,
            output_path=out_path,
            regions=regions_tuples,
            encoder="libx264",
            crf=17,
            use_nvenc=False,
        )

        progress_bar = st.progress(0)
        status_text = st.empty()
        status_text.text("Đang bắt đầu xuất video...")

        try:
            p = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                universal_newlines=True,
                creationflags=creation_flags(),
            )

            total_dur = max(1.0, st.session_state.video_info.duration)
            for line in p.stdout:
                line = line.strip()
                if line.startswith("out_time_us="):
                    try:
                        us = int(line.split("=")[1])
                        current_t = us / 1_000_000.0
                        pct = int(min(99, max(0, (current_t / total_dur) * 100)))
                        progress_bar.progress(pct)
                        status_text.text(f"Đang xuất video: {pct}%")
                    except Exception:
                        pass

            p.wait()

            if p.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 0:
                progress_bar.progress(100)
                status_text.text("Xuất video thành công!")
                st.session_state.output_video_path = out_path
                st.toast("Xuất video thành công!", icon="🎉")
            else:
                status_text.text("Xuất video thất bại!")
                st.error("Quá trình kết xuất gặp lỗi từ FFmpeg.")
        except Exception as e:
            status_text.text("Lỗi hệ thống!")
            st.error(f"Chi tiết lỗi: {e}")


# ==============================================================================
# 9. HIỂN THỊ KẾT QUẢ KHI XUẤT XONG
# ==============================================================================
if st.session_state.output_video_path and os.path.isfile(st.session_state.output_video_path):
    st.markdown("---")
    st.markdown("### Kết quả video đã xóa logo:")
    st.video(st.session_state.output_video_path)

    base_orig = os.path.splitext(os.path.basename(st.session_state.temp_video_path or "video"))[0]
    out_filename = f"{base_orig}_no_logo.mp4"

    with open(st.session_state.output_video_path, "rb") as f:
        video_bytes = f.read()

    st.download_button(
        label="Tải video đã xóa logo về máy",
        data=video_bytes,
        file_name=out_filename,
        mime="video/mp4",
        type="primary",
        use_container_width=True,
    )
