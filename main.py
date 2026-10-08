"""Điểm khởi chạy ứng dụng Video Logo Remover."""

import sys
import os

from PySide6.QtCore import Qt, QCoreApplication
from PySide6.QtWidgets import QApplication

from ui.styles import DARK_STYLE
from ui.main_window import MainWindow


def main():
    # Cấu hình thuộc tính ứng dụng cho QSettings
    QCoreApplication.setOrganizationName("LogoRemoverApp")
    QCoreApplication.setApplicationName("VideoLogoRemover")

    # Cho phép hiển thị sắc nét trên màn hình High-DPI
    app = QApplication(sys.argv)
    app.setStyleSheet(DARK_STYLE)

    window = MainWindow()
    window.show()

    # Nếu người dùng kéo thả video vào file thực thi khi mở hoặc truyền đối số dòng lệnh
    if len(sys.argv) > 1:
        initial_file = sys.argv[1]
        if os.path.isfile(initial_file):
            window.load_video(initial_file)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
