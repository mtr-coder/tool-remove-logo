import os
import sys
import shutil
import zipfile
import urllib.request
from pathlib import Path

FFMPEG_URLS = [
    "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
    "https://github.com/GyanD/codexffmpeg/releases/download/7.1/ffmpeg-7.1-essentials_build.zip"
]

def format_size(bytes_num):
    for unit in ['B', 'KB', 'MB', 'GB']:
        if bytes_num < 1024.0:
            return f"{bytes_num:.1f} {unit}"
        bytes_num /= 1024.0
    return f"{bytes_num:.1f} TB"

def download_with_progress(url, dest_path):
    print(f"[*] Dang tai FFmpeg tu:\n    {url}")
    
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    )
    
    with urllib.request.urlopen(req, timeout=60) as response, open(dest_path, 'wb') as out_file:
        total_size = int(response.info().get('Content-Length', 0))
        downloaded = 0
        chunk_size = 1024 * 512  # 512 KB
        
        while True:
            chunk = response.read(chunk_size)
            if not chunk:
                break
            out_file.write(chunk)
            downloaded += len(chunk)
            
            if total_size > 0:
                percent = downloaded * 100 / total_size
                bar = ('=' * int(percent // 4)).ljust(25)
                print(f"\r[{bar}] {percent:5.1f}% ({format_size(downloaded)} / {format_size(total_size)})", end='', flush=True)
            else:
                print(f"\r[*] Da tai: {format_size(downloaded)}", end='', flush=True)
        print("\n[*] Tai file hoan tat!")

def setup_ffmpeg():
    root_dir = Path(__file__).resolve().parent
    ffmpeg_dir = root_dir / "ffmpeg"
    ffmpeg_exe = ffmpeg_dir / "ffmpeg.exe"
    ffprobe_exe = ffmpeg_dir / "ffprobe.exe"

    if ffmpeg_exe.is_file() and ffprobe_exe.is_file():
        print("[✓] FFmpeg va FFprobe da co san trong thu muc 'ffmpeg'.")
        return True

    # Kiem tra trong PATH
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        print("[✓] Da tim thay FFmpeg va FFprobe trong PATH he thong.")
        return True

    print("======================================================")
    print("   TU DONG CAI DAT FFMPEG CHO VIDEO LOGO REMOVER      ")
    print("======================================================")
    print("Chung toi se tai va giai nen ffmpeg.exe va ffprobe.exe")
    print("vao thu muc 'ffmpeg' canh app.\n")

    ffmpeg_dir.mkdir(parents=True, exist_ok=True)
    zip_path = root_dir / "ffmpeg_temp.zip"

    downloaded = False
    for url in FFMPEG_URLS:
        try:
            download_with_progress(url, zip_path)
            downloaded = True
            break
        except Exception as e:
            print(f"\n[!] Khong the tai tu {url}: {e}")
            if zip_path.exists():
                zip_path.unlink()

    if not downloaded:
        print("\n[LOI] Khong the tai FFmpeg tu tat ca cac nguon.")
        print("Vui long tai thu cong tai: https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip")
        print("Sau do copy ffmpeg.exe va ffprobe.exe vao thu muc 'ffmpeg'.")
        return False

    print("[*] Dang giai nen ffmpeg.exe va ffprobe.exe...")
    try:
        found_ffmpeg = False
        found_ffprobe = False
        with zipfile.ZipFile(zip_path, 'r') as z:
            for member in z.namelist():
                filename = os.path.basename(member).lower()
                if filename == "ffmpeg.exe":
                    with z.open(member) as src, open(ffmpeg_exe, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    found_ffmpeg = True
                elif filename == "ffprobe.exe":
                    with z.open(member) as src, open(ffprobe_exe, "wb") as dst:
                        shutil.copyfileobj(src, dst)
                    found_ffprobe = True

        if found_ffmpeg and found_ffprobe:
            print("[✓] Cai dat FFmpeg thanh cong vao thu muc 'ffmpeg'!")
            return True
        else:
            print("[LOI] Khong tim thay ffmpeg.exe hoac ffprobe.exe trong file zip.")
            return False
    except Exception as e:
        print(f"[LOI] Gap loi khi giai nen: {e}")
        return False
    finally:
        if zip_path.exists():
            try:
                zip_path.unlink()
            except OSError:
                pass

if __name__ == "__main__":
    success = setup_ffmpeg()
    sys.exit(0 if success else 1)

