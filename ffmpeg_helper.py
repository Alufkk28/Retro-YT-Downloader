import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path


def ensure_ffmpeg():
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return True

    print("FFmpeg not found. Downloading a portable build...")
    temp_dir = Path(tempfile.gettempdir()) / "yt_downloader_ffmpeg"
    temp_dir.mkdir(exist_ok=True)

    archive_path = temp_dir / "ffmpeg.zip"
    ffmpeg_dir = temp_dir / "ffmpeg"
    ffmpeg_dir.mkdir(exist_ok=True)

    url = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
    try:
        urllib.request.urlretrieve(url, archive_path)
    except Exception as exc:
        print(f"Failed to download FFmpeg: {exc}")
        return False

    try:
        import zipfile
        with zipfile.ZipFile(archive_path, "r") as archive:
            archive.extractall(ffmpeg_dir)
    except Exception as exc:
        print(f"Failed to extract FFmpeg: {exc}")
        return False

    bin_dir = None
    for path in ffmpeg_dir.rglob("ffmpeg.exe"):
        bin_dir = path.parent
        break

    if bin_dir is None:
        print("FFmpeg binary was not found after extraction.")
        return False

    os.environ["PATH"] = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"
    return True


if __name__ == "__main__":
    ensure_ffmpeg()
