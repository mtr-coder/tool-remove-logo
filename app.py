"""mtr-remove-logo-video - Ứng dụng Web Streamlit xóa logo / watermark video.
Giao diện được thiết kế chuẩn xác theo phong cách Đen - Vàng tối giản hiện đại của ứng dụng Desktop.
Sẵn sàng deploy 1-click lên Streamlit Cloud.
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
import streamlit as st

from core.ffmpeg_utils import find_ffmpeg, creation_flags
from core.probe import probe_video, VideoInfo
from core.processor import build_multi_delogo_cmd, rotate_frame, read_frame_at


# ==============================================================================
# CẤU HÌNH TRANG & GIAO DIỆN STREAMLIT
# ==============================================================================
st.set_page_config(
    page_title="mtr-remove-logo-video",
    page_icon="🎬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS phong cách Đen - Vàng (Yellow-Black Modern Design) chuẩn xác
st.markdown(
    """
    <style>
    /* Nền toàn trang */
    .stApp {
        background-color: #0f0f12;
        color: #e6e6e6;
        font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, "Roboto", sans-serif;
    }

    /* Ẩn bớt các thanh header/footer mặc định của Streamlit */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background-color: #16161a;
        border-right: 1px solid #23232a;
        min-width: 320px;
        max-width: 360px;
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
        margin-bottom: 1rem;
    }
    .instruction-card p {
        color: #b0b0b8;
        font-size: 13px;
        line-height: 1.4;
        margin-top: 10px;
        margin-bottom: 0px;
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

    /* Tên video trên Top bar */
    .video-title-bar {
        font-size: 14px;
        color: #888899;
        font-weight: 500;
        padding-top: 6px;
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
    </style>
    """,
    unsafe_allow_html=True,
)


# ==============================================================================
# HÀM THUẬT TOÁN XÓA LOGO NỘI SUY VIỀN (BILINEAR BORDER INTERPOLATION)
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


def draw_preview_boxes(frame: np.ndarray, regions: List[Tuple[int, int, int, int]]) -> np.ndarray:
    """Vẽ viền vàng nét đứt + 4 góc neo + lớp phủ trong suốt mô phỏng canvas desktop."""
    img = frame.copy()
    h, w = img.shape[:2]
    yellow_bgr = (53, 213, 252)  # #fcd535 trong OpenCV BGR

    for i, (rx, ry, rw, rh) in enumerate(regions):
        x1 = max(0, int(rx))
        y1 = max(0, int(ry))
        x2 = min(w, int(rx + rw))
        y2 = min(h, int(ry + rh))

        # Phủ vàng mờ trong suốt
        overlay = img.copy()
        cv2.rectangle(overlay, (x1, y1), (x2, y2), yellow_bgr, -1)
        cv2.addWeighted(overlay, 0.18, img, 0.82, 0, img)

        # Viền vàng nét liền
        cv2.rectangle(img, (x1, y1), (x2, y2), yellow_bgr, 2)

        # 4 điểm neo góc
        corners = [(x1, y1), (x2, y1), (x1, y2), (x2, y2)]
        for c in corners:
            cv2.circle(img, c, 4, yellow_bgr, -1)
            cv2.circle(img, c, 5, (0, 0, 0), 1)

        # Nhãn vùng
        label = f"Vung {i + 1}"
        cv2.putText(img, label, (x1 + 4, max(y1 - 6, 16)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
        cv2.putText(img, label, (x1 + 4, max(y1 - 6, 16)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, yellow_bgr, 1)

    return img


# ==============================================================================
# KHỞI TẠO SESSION STATE
# ==============================================================================
if "regions" not in st.session_state:
    st.session_state.regions = []  # Danh sách [ [x, y, w, h], ... ]
if "applied" not in st.session_state:
    st.session_state.applied = False
if "temp_video_path" not in st.session_state:
    st.session_state.temp_video_path = None
if "video_info" not in st.session_state:
    st.session_state.video_info = None
if "output_video_path" not in st.session_state:
    st.session_state.output_video_path = None


# ==============================================================================
# TÌM KIẾM FFMPEG
# ==============================================================================
ffmpeg_path, ffprobe_path = find_ffmpeg()
if not ffmpeg_path:
    # Thử tìm trực tiếp trong PATH hệ thống (đặc biệt trên Streamlit Cloud Linux)
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")


# ==============================================================================
# KHU VỰC CHÍNH (MAIN AREA - BÊN PHẢI)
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

# Xử lý khi có video tải lên
if uploaded_file is not None:
    current_name = getattr(uploaded_file, "name", "uploaded_video.mp4")
    if (st.session_state.temp_video_path is None or
            os.path.basename(st.session_state.temp_video_path) != current_name):
        # Lưu ra thư mục tạm
        tfile = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(current_name)[1])
        tfile.write(uploaded_file.read())
        tfile.flush()
        tfile.close()

        st.session_state.temp_video_path = tfile.name
        st.session_state.applied = False
        st.session_state.output_video_path = None

        # Đọc thông tin video
        if ffprobe_path:
            try:
                st.session_state.video_info = probe_video(ffprobe_path, tfile.name)
            except Exception:
                st.session_state.video_info = None

        if not st.session_state.video_info:
            # Fallback qua OpenCV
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

        # Mặc định thêm 1 vùng chọn ở góc trên bên phải nếu chưa có
        if not st.session_state.regions:
            vw = st.session_state.video_info.display_width
            vh = st.session_state.video_info.display_height
            def_w = max(80, int(vw * 0.16))
            def_h = max(35, int(vh * 0.08))
            def_x = max(10, vw - def_w - 20)
            def_y = 20
            st.session_state.regions = [[def_x, def_y, def_w, def_h]]


# ==============================================================================
# SIDEBAR BÊN TRÁI (GIỐNG HỆT GIAO DIỆN APP)
# ==============================================================================
with st.sidebar:
    # 1. Tiêu đề
    st.markdown('<div class="title-label">Xóa logo</div>', unsafe_allow_html=True)

    # 2. Card hướng dẫn trực quan (SVG mô phỏng IconCardWidget)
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

    # 4. Quản lý danh sách vùng chọn
    if st.session_state.video_info:
        vw = st.session_state.video_info.display_width
        vh = st.session_state.video_info.display_height

        col_add, col_clear = st.columns(2)
        with col_add:
            if st.button("+ Thêm vùng", type="secondary", use_container_width=True, disabled=st.session_state.applied):
                new_w = max(60, int(vw * 0.15))
                new_h = max(30, int(vh * 0.08))
                st.session_state.regions.append([int(vw * 0.1), int(vh * 0.1), new_w, new_h])
                st.rerun()

        with col_clear:
            if st.button("Xóa hết vùng", type="secondary", use_container_width=True, disabled=st.session_state.applied):
                st.session_state.regions = []
                st.rerun()

        # Danh sách chi tiết các vùng (Slider điều chỉnh tọa độ trực quan)
        if not st.session_state.applied and len(st.session_state.regions) > 0:
            with st.expander("Chỉnh tọa độ vùng chọn", expanded=True):
                for idx, r in enumerate(st.session_state.regions):
                    st.markdown(f"**Vùng {idx + 1}**")
                    c_x, c_y = st.columns(2)
                    with c_x:
                        r[0] = st.slider(f"X (trái) #{idx+1}", 0, max(1, vw - 10), int(r[0]), step=2, key=f"rx_{idx}")
                    with c_y:
                        r[1] = st.slider(f"Y (trên) #{idx+1}", 0, max(1, vh - 10), int(r[1]), step=2, key=f"ry_{idx}")

                    c_w, c_h = st.columns(2)
                    with c_w:
                        r[2] = st.slider(f"Rộng #{idx+1}", 10, max(10, vw - r[0]), int(r[2]), step=2, key=f"rw_{idx}")
                    with c_h:
                        r[3] = st.slider(f"Cao #{idx+1}", 10, max(10, vh - r[1]), int(r[3]), step=2, key=f"rh_{idx}")

                    if st.button(f"Xóa Vùng {idx + 1}", key=f"del_{idx}"):
                        st.session_state.regions.pop(idx)
                        st.rerun()
                    st.divider()

    st.markdown("<br>", unsafe_allow_html=True)

    # 5. Hai nút bấm dưới cùng: [ Hủy bỏ ] và [ Áp dụng ] / [ Xuất video ]
    col_btn_cancel, col_btn_apply = st.columns(2)

    with col_btn_cancel:
        btn_cancel_text = "Chỉnh sửa lại" if st.session_state.applied else "Hủy bỏ"
        if st.button(btn_cancel_text, type="secondary", use_container_width=True):
            if st.session_state.applied:
                st.session_state.applied = False
            else:
                st.session_state.regions = []
            st.rerun()

    with col_btn_apply:
        btn_apply_text = "Xuất video" if st.session_state.applied else "Áp dụng"
        if st.button(btn_apply_text, type="primary", use_container_width=True):
            if not st.session_state.temp_video_path or not st.session_state.video_info:
                st.toast("Vui lòng tải video lên trước!", icon="⚠️")
            elif not st.session_state.regions:
                st.toast("Vui lòng chọn ít nhất 1 vùng logo!", icon="⚠️")
            elif not st.session_state.applied:
                # Bước 1: Áp dụng xem trước
                st.session_state.applied = True
                st.rerun()
            else:
                # Bước 2: Xuất video hoàn chỉnh
                st.session_state.trigger_export = True


# ==============================================================================
# KHUNG HIỂN THỊ VIDEO & CANVAS XEM TRƯỚC
# ==============================================================================
if not st.session_state.temp_video_path or not st.session_state.video_info:
    # Chưa tải video -> Hiển thị khung rỗng phong cách tối giản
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

    # Thanh trượt dòng thời gian Timeline
    current_sec = st.slider(
        "Dòng thời gian (giây)",
        min_value=0.0,
        max_value=max(0.1, float(round(info.duration, 1))),
        value=0.0,
        step=0.1,
        format="%.1fs",
        label_visibility="collapsed",
    )

    # Đọc khung hình tại giây đã chọn
    try:
        frame_bgr = read_frame_at(video_path, current_sec, info.rotation)
    except Exception:
        # Fallback đọc bằng OpenCV thông thường
        cap = cv2.VideoCapture(video_path)
        cap.set(cv2.CAP_PROP_POS_MSEC, current_sec * 1000.0)
        ok, frame_bgr = cap.read()
        cap.release()
        if not ok or frame_bgr is None:
            frame_bgr = np.zeros((info.display_height, info.display_width, 3), dtype=np.uint8)

    # Xử lý hiển thị khung hình xem trước
    regions_tuples = [(int(r[0]), int(r[1]), int(r[2]), int(r[3])) for r in st.session_state.regions]

    if st.session_state.applied:
        # Đã áp dụng -> Hiển thị kết quả sau khi xóa logo bằng Bilinear Border Interpolation
        processed_frame = apply_border_interpolation(frame_bgr, regions_tuples)
        # Vẽ viền nét mờ định vị
        for rx, ry, rw, rh in regions_tuples:
            cv2.rectangle(processed_frame, (rx, ry), (rx + rw, ry + rh), (53, 213, 252), 1)
        rgb_preview = cv2.cvtColor(processed_frame, cv2.COLOR_BGR2RGB)
    else:
        # Chưa áp dụng -> Hiển thị khung viền vàng đang chọn
        preview_frame = draw_preview_boxes(frame_bgr, regions_tuples)
        rgb_preview = cv2.cvtColor(preview_frame, cv2.COLOR_BGR2RGB)

    # Hiển thị ảnh xem trước
    st.image(rgb_preview, use_column_width=True)

    # Video Player gốc bên dưới để người dùng có thể phát xem lại
    with st.expander("Xem phát video gốc", expanded=False):
        st.video(video_path)


# ==============================================================================
# TIẾN TRÌNH XUẤT VIDEO (KHI BẤM NÚT XUẤT VIDEO)
# ==============================================================================
if getattr(st.session_state, "trigger_export", False):
    st.session_state.trigger_export = False

    if not ffmpeg_path:
        st.error("Không tìm thấy công cụ FFmpeg trên hệ thống! Vui lòng kiểm tra lại packages.txt.")
    else:
        regions_tuples = [(int(r[0]), int(r[1]), int(r[2]), int(r[3])) for r in st.session_state.regions]

        # Đường dẫn file xuất tạm
        out_temp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
        out_temp.close()
        out_path = out_temp.name

        # Tạo lệnh FFmpeg delogo đa vùng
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
# HIỂN THỊ KẾT QUẢ VÀ NÚT TẢI VỀ KHI ĐÃ XUẤT XONG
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
