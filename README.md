# YouTube Downloader GUI

A polished, retro-styled desktop app for downloading YouTube videos and audio with a simple point-and-click interface.

![Screenshot placeholder](docs/screenshot.png)

## Features

- Clean, retro terminal-style GUI
- Load available YouTube streams quickly
- Select video or audio formats from an easy-to-read list
- Download video + audio together for video selections
- Reuse the same quality selection multiple times
- Basic caching for faster repeated stream lookups
- Progress updates and status feedback during downloads

## How to Run (For Regular Users)

1. Go to the Releases tab on GitHub.
2. Download the latest Windows executable file, such as `YouTubeDownloader.exe`.
3. Double-click the file to run it.
4. If you want to download merged video+audio, make sure `ffmpeg.exe` and `ffprobe.exe` are installed and available on your system PATH.

> If you do not have FFmpeg installed, video+audio merging may fail. A portable FFmpeg build can be placed in the same folder as the executable or added to your PATH.

## How to Build (For Developers)

```bash
git clone <your-repo-url>
cd Harward_program
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python youtube_downloader.py
```

To build a standalone executable:

```bash
python build.py
```

The executable will be written to `dist/YouTubeDownloader.exe`.

## FFmpeg Note

`yt-dlp` needs FFmpeg for merging video and audio streams. On Windows, the easiest setup is:

- Download a portable FFmpeg build
- Extract it
- Add the `bin` folder containing `ffmpeg.exe` and `ffprobe.exe` to your PATH

## Requirements

- Python 3.10+
- `yt-dlp`
- `pyinstaller` (for building the executable)
