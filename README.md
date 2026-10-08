# mtr-remove-logo-video

Ứng dụng desktop hỗ trợ loại bỏ logo, hình mờ (watermark) và phụ đề khỏi video. Chương trình chạy hoàn toàn ngoại tuyến (offline) trên máy tính cá nhân, xử lý trực tiếp bằng FFmpeg và OpenCV mà không cần tải dữ liệu lên máy chủ bên thứ ba.

---

## Tính năng chính

- **Xử lý đa vùng**: Cho phép chọn đồng thời nhiều vị trí logo khác nhau trong cùng một khung hình.
- **Nội suy viền tự nhiên**: Sử dụng thuật toán hòa trộn biên (Border Interpolation), tự động bù đắp dữ liệu pixel từ các cạnh xung quanh vào trung tâm vùng chọn, hạn chế tối đa hiện tượng lộ viền hoặc sọc mờ.
- **Xem trước tức thì**: Cho phép phát thử video (Playback) với các vùng đã được xử lý trực tiếp trên khung giao diện trước khi quyết định xuất file.
- **Giao diện tập trung**: Thiết kế tinh gọn trên một màn hình duy nhất, hỗ trợ kéo thả tệp tin hoặc mở qua hộp thoại hệ thống.
- **Tối ưu xuất video**: Kết xuất luồng video qua bộ mã hóa `libx264` với tốc độ cao, bảo toàn nguyên vẹn chất lượng âm thanh và cấu trúc tệp gốc.

---

## Yêu cầu môi trường

- **Hệ điều hành**: Windows 10/11, macOS hoặc Linux.
- **Python**: Phiên bản 3.10 trở lên.
- **FFmpeg**: Cần có sẵn công cụ dòng lệnh `ffmpeg` và `ffprobe`.

---

## Hướng dẫn cài đặt

### 1. Chuẩn bị FFmpeg (áp dụng cho Windows)

Nếu hệ thống chưa cài đặt FFmpeg toàn cục:
1. Tải bản nén build sẵn tại [gyan.dev/ffmpeg/builds](https://www.gyan.dev/ffmpeg/builds/) (chọn bản `ffmpeg-release-essentials.zip`).
2. Giải nén, lấy 2 tệp `ffmpeg.exe` và `ffprobe.exe` trong thư mục `bin/`.
3. Tạo thư mục `ffmpeg` ngay tại thư mục gốc của dự án này và dán 2 tệp trên vào đó.

*(Đối với macOS hoặc Linux, bạn có thể cài đặt trực tiếp qua `brew install ffmpeg` hoặc `sudo apt install ffmpeg`)*.

### 2. Cài đặt môi trường Python

Mở cửa sổ dòng lệnh tại thư mục dự án:

```bash
# Tạo môi trường ảo
python -m venv venv

# Kích hoạt môi trường ảo
# Trên Windows:
.\venv\Scripts\activate
# Trên macOS / Linux:
source venv/bin/activate

# Cài đặt các gói phụ thuộc
pip install -r requirements.txt
```

---

## Khởi chạy ứng dụng

### Cách 1: Khởi chạy nhanh (Windows)
Nhấp đúp chuột vào tệp `run.bat`. Script sẽ tự động kiểm tra môi trường ảo, cài đặt thư viện còn thiếu và khởi động ứng dụng.

### Cách 2: Dòng lệnh Desktop (PySide6)
```bash
python main.py
```

### Cách 3: Chạy giao diện Web (Streamlit)
```bash
streamlit run app.py
```

---

## Triển khai lên Streamlit Cloud

Dự án đã được cấu hình sẵn để triển khai trực tiếp lên [Streamlit Community Cloud](https://share.streamlit.io/):
1. Đẩy mã nguồn lên kho lưu trữ GitHub của bạn.
2. Đăng nhập vào Streamlit Cloud và tạo ứng dụng mới (New App).
3. Chọn repo `tool-remove-logo`, nhánh `main`, và đặt file chính là `app.py`.
4. Hệ thống sẽ tự động đọc `packages.txt` để cài đặt `ffmpeg` và `requirements.txt` để cài đặt thư viện cần thiết.

---

## Quy trình sử dụng

1. **Nạp video**: Bấm nút **Tải video lên** ở góc trên bên phải giao diện hoặc kéo thả tệp video (`.mp4`, `.mov`, `.mkv`, `.avi`, `.webm`...) vào khung hiển thị.
2. **Khoanh vùng logo**:
   - Dùng chuột kéo chọn một hoặc nhiều khung chữ nhật bao quanh vị trí logo cần loại bỏ.
   - Kéo các nút neo ở 4 góc để co giãn kích thước.
   - Nhấp giữ bên trong khung để dịch chuyển vị trí.
   - Bấm nút x tròn ở góc trên bên trái khung chọn nếu muốn xóa bỏ vùng đó.
3. **Áp dụng & Kiểm tra**:
   - Bấm nút **Áp dụng** ở thanh công cụ bên trái. Khung hình sẽ lập tức chuyển sang chế độ xem thử đã xóa logo.
   - Bấm nút **Play** (hoặc nhấn phím **Space**) để phát video xem thử chuyển động thực tế.
   - Nếu cần điều chỉnh thêm vùng chọn, bấm **Chỉnh sửa lại**.
4. **Xuất video**:
   - Bấm nút **Xuất video**, chọn đường dẫn và tên tệp lưu trữ.
   - Theo dõi tiến độ kết xuất trên thanh trạng thái. Sau khi hoàn thành, bạn có thể mở tệp video vừa tạo để kiểm tra kết quả.

---

## Đóng gói thành tệp thực thi (.exe)

Nếu muốn chia sẻ ứng dụng cho máy tính khác sử dụng mà không cần cài đặt môi trường Python:

1. Chạy tệp `build_exe.bat`.
2. Ứng dụng sau khi đóng gói sẽ nằm tại thư mục `dist\mtr-remove-logo-video\`.
3. Bạn có thể sao chép toàn bộ thư mục này sang các máy tính Windows khác và chạy trực tiếp tệp `mtr-remove-logo-video.exe`.

---

## Cấu trúc thư mục

```text
tool-remove-logo/
├── core/
│   ├── ffmpeg_utils.py   # Tìm kiếm và cấu hình đường dẫn FFmpeg/ffprobe
│   ├── probe.py          # Trích xuất metadata và thông số video
│   └── processor.py      # Xây dựng lệnh xử lý và giải thuật nội suy
├── ui/
│   ├── main_window.py    # Giao diện chính và luồng xử lý tương tác
│   ├── styles.py         # Định dạng stylesheet tông Đen - Vàng tối giản
│   └── video_canvas.py   # Canvas hiển thị video và quản lý vùng chọn
├── build_exe.bat         # Script đóng gói dự án bằng PyInstaller
├── main.py               # Điểm khởi chạy ứng dụng
├── requirements.txt      # Danh sách thư viện phụ thuộc
└── run.bat               # Script khởi chạy tự động trên Windows
```
