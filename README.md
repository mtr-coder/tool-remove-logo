# mtr-remove-logo-video

Ứng dụng hỗ trợ loại bỏ logo, watermark và phụ đề khỏi video, chạy hoàn toàn cục bộ trên máy tính cá nhân bằng FFmpeg và OpenCV. Dự án cung cấp cả giao diện Desktop (PySide6) và giao diện Web (Streamlit).

## Tính năng chính

- **Xử lý đa vùng**: Khoanh chọn đồng thời nhiều vị trí logo trên cùng một khung hình.
- **Nội suy viền (Delogo / Blur)**: Bù đắp dữ liệu pixel từ các cạnh xung quanh vào vùng chọn, hạn chế lộ viền và giữ tự nhiên chuyển động nền.
- **Xem trước trực tiếp**: Phát thử video ngay trên giao diện sau khi áp dụng để kiểm tra kết quả trước khi xuất file.
- **Hai chế độ giao diện**:
  - **Desktop (`main.py`)**: Giao diện PySide6 hỗ trợ kéo thả video, chạy ổn định với file dung lượng lớn.
  - **Web (`app.py`)**: Giao diện Streamlit chạy trên trình duyệt, phù hợp dùng cục bộ hoặc triển khai lên Streamlit Cloud.
- **Bảo toàn âm thanh**: Xuất video qua `libx264` và sao chép nguyên luồng âm thanh gốc khi tương thích.

## Yêu cầu hệ thống

- **Hệ điều hành**: Windows 10/11, macOS hoặc Linux.
- **Python**: 3.10 trở lên.
- **FFmpeg**: Cần có `ffmpeg` và `ffprobe`.

## Cài đặt và khởi chạy nhanh (Windows)

Cách đơn giản nhất là chạy trực tiếp file batch đi kèm:

- **Chạy bản Desktop**:
  Nhấp đúp vào `run.bat` hoặc chạy trong terminal:
  ```bat
  run.bat
  ```
  Script sẽ tự động tạo môi trường ảo `venv`, cài đặt các thư viện trong `requirements.txt`, tự động tải `ffmpeg.exe` và `ffprobe.exe` vào thư mục `ffmpeg/` (nếu máy chưa có) và mở ứng dụng.

- **Chạy bản Web (Streamlit)**:
  ```bat
  run_web.bat
  ```

## Cài đặt thủ công (Windows / macOS / Linux)

### 1. Cài đặt FFmpeg

- **Windows**:
  - Chạy `python download_ffmpeg.py` để tự động tải `ffmpeg.exe` và `ffprobe.exe` vào thư mục `ffmpeg/`.
  - Hoặc tải thủ công bản build tại [gyan.dev/ffmpeg/builds](https://www.gyan.dev/ffmpeg/builds/) (`ffmpeg-release-essentials.zip`), giải nén và copy `ffmpeg.exe`, `ffprobe.exe` vào thư mục `ffmpeg/` ở gốc dự án.
- **macOS**:
  ```bash
  brew install ffmpeg
  ```
- **Linux (Ubuntu/Debian)**:
  ```bash
  sudo apt update && sudo apt install -y ffmpeg libgl1
  ```

### 2. Cài đặt thư viện Python

```bash
python -m venv venv

# Kích hoạt môi trường ảo (Windows)
.\venv\Scripts\activate
# Hoặc trên macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
```

### 3. Khởi chạy

```bash
# Chế độ Desktop (PySide6)
python main.py

# Chế độ Web (Streamlit)
streamlit run app.py
```

## Hướng dẫn sử dụng

1. **Nạp video**: Bấm **Tải video lên** hoặc kéo thả tệp video (`.mp4`, `.mov`, `.mkv`, `.avi`, `.webm`...) vào khung hiển thị.
2. **Chọn vùng logo**:
   - Kéo chuột để vẽ khung chữ nhật bao quanh logo cần xóa.
   - Kéo 4 góc để thay đổi kích thước hoặc giữ bên trong khung để di chuyển vị trí.
   - Bấm nút đóng ở góc khung nếu muốn xóa vùng chọn.
3. **Xem trước**: Bấm **Áp dụng** và nhấn **Play** (hoặc phím `Space`) để kiểm tra khung hình/video sau khi xử lý. Nếu cần sửa lại vị trí, bấm **Chỉnh sửa lại**.
4. **Xuất video**: Bấm **Xuất video**, chọn nơi lưu và chờ quá trình kết xuất hoàn tất.

## Đóng gói thành file thực thi (.exe) trên Windows

Để tạo bản chạy độc lập không cần cài Python:

```bat
build_exe.bat
```

Kết quả đóng gói sẽ nằm tại `dist\mtr-remove-logo-video\`. Bạn có thể copy toàn bộ thư mục này (kèm thư mục `ffmpeg/` nếu cần) sang máy Windows khác để chạy `mtr-remove-logo-video.exe`.

## Triển khai lên Streamlit Cloud

1. Đẩy mã nguồn lên GitHub.
2. Tạo ứng dụng mới trên [Streamlit Community Cloud](https://share.streamlit.io/).
3. Chọn nhánh `main` và đặt tệp khởi chạy là `app.py`.
4. Hệ thống sẽ tự động dùng `packages.txt` (`ffmpeg`, `libgl1`) và `requirements.txt` để dựng môi trường.

## Cấu trúc dự án

```text
tool-remove-logo/
├── core/
│   ├── ffmpeg_utils.py   # Tìm kiếm FFmpeg/ffprobe và kiểm tra NVENC
│   ├── keyframes.py      # Quản lý keyframe theo thời gian
│   ├── probe.py          # Đọc metadata và thông số video
│   └── processor.py      # Xử lý khung hình và dựng lệnh FFmpeg
├── ui/
│   ├── main_window.py    # Cửa sổ chính ứng dụng Desktop
│   ├── styles.py         # Giao diện tối giản cho PySide6
│   ├── video_canvas.py   # Khung hiển thị video và vẽ vùng chọn
│   └── widgets.py        # Các widget phụ trợ và hộp thoại cấu hình FFmpeg
├── web_cropper/
│   └── index.html        # Component kéo thả vùng chọn cho bản Web
├── app.py                # Ứng dụng Web (Streamlit)
├── main.py               # Điểm khởi chạy ứng dụng Desktop (PySide6)
├── workers.py            # Luồng nền xử lý đọc metadata, preview và xuất video
├── download_ffmpeg.py    # Script tự động tải FFmpeg trên Windows
├── run.bat               # Khởi chạy nhanh bản Desktop trên Windows
├── run_web.bat           # Khởi chạy nhanh bản Web trên Windows
├── build_exe.bat         # Đóng gói ứng dụng thành .exe bằng PyInstaller
├── packages.txt          # Gói hệ thống cho Streamlit Cloud
└── requirements.txt      # Danh sách thư viện Python
```
