from pathlib import Path
import os
import shutil
import subprocess
import sys

APP_NAME = "YouTubeDownloader"
SCRIPT = "youtube_downloader.py"
ROOT = Path(__file__).resolve().parent
DIST_DIR = ROOT / "dist"
BUILD_DIR = ROOT / "build"


def build():
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--name",
        APP_NAME,
        "--onefile",
        "--windowed",
        "--noconsole",
        "--clean",
        "--distpath",
        str(DIST_DIR),
        "--workpath",
        str(BUILD_DIR),
        str(ROOT / SCRIPT),
    ]

    print("Running PyInstaller with command:")
    print(" ".join(cmd))
    subprocess.check_call(cmd)

    exe_path = DIST_DIR / f"{APP_NAME}.exe"
    if exe_path.exists():
        print(f"Built executable: {exe_path}")
    else:
        print("Build completed, but the executable was not found in dist/.")


if __name__ == "__main__":
    build()
