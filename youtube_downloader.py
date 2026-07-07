import os
import sys
import threading
import time
import tkinter as tk
from dataclasses import dataclass
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from ffmpeg_helper import ensure_ffmpeg

from yt_dlp import DownloadError, YoutubeDL


_STREAM_CACHE: dict[str, tuple[float, dict, list]] = {}
_STREAM_CACHE_TTL_SECONDS = 600
_STREAM_CACHE_LOCK = threading.Lock()


@dataclass
class StreamFormat:
    format_id: str
    ext: str
    resolution: str
    fps: int | None
    abr: str | None
    filesize: int | None
    note: str
    is_audio: bool

    def label(self) -> str:
        size_mb = (self.filesize or 0) // (1024 * 1024)
        size_text = f"{size_mb} MB" if size_mb > 0 else "Size unknown"

        if self.is_audio:
            quality = "High Quality"
            if self.abr:
                abr_value = int(str(self.abr).replace("kbps", "")) if str(self.abr).endswith("kbps") else None
                if abr_value is not None:
                    if abr_value >= 256:
                        quality = "High Quality"
                    elif abr_value >= 128:
                        quality = "Medium Quality"
                    else:
                        quality = "Low Quality"
            return f"🎵 Audio Only • {quality} • {size_text}"

        resolution_text = self.resolution or "Unknown quality"
        fps_text = f" ({self.fps} fps)" if self.fps else ""
        ext_text = (self.ext or "mp4").upper()
        return f"🎥 {resolution_text}{fps_text} • {ext_text} • {size_text}"


def ydl_opts(quiet: bool = True) -> dict:
    opts = {
        "quiet": quiet,
        "no_warnings": True,
        "noprogress": True,
        "merge_output_format": "mp4",
    }
    if not quiet:
        opts["logger"] = None
    return opts


def fetch_streams(url: str, use_cache: bool = True):
    if use_cache:
        with _STREAM_CACHE_LOCK:
            cached_entry = _STREAM_CACHE.get(url)
            if cached_entry:
                cached_time, cached_info, cached_streams = cached_entry
                if time.monotonic() - cached_time < _STREAM_CACHE_TTL_SECONDS:
                    return cached_info, cached_streams, True

    with YoutubeDL(ydl_opts()) as ydl:
        info = ydl.extract_info(url, download=False)

    formats = info.get("formats", [])
    stream_list = []

    for fmt in formats:
        if fmt.get("format_id") is None:
            continue

        is_audio = fmt.get("vcodec") == "none"
        resolution = fmt.get("resolution") or (f"{fmt.get('height')}p" if fmt.get("height") else "")
        abr = f"{int(fmt.get('abr'))}kbps" if fmt.get("abr") else None
        filesize = fmt.get("filesize") or fmt.get("filesize_approx")
        note = fmt.get("format_note") or fmt.get("format") or ""
        ext = fmt.get("ext") or ""

        stream = StreamFormat(
            format_id=str(fmt["format_id"]),
            ext=ext,
            resolution=resolution,
            fps=fmt.get("fps"),
            abr=abr,
            filesize=filesize,
            note=note,
            is_audio=is_audio,
        )
        stream_list.append(stream)

    stream_list.sort(
        key=lambda item: (
            item.is_audio,
            int(item.resolution.replace("p", "")) if item.resolution.endswith("p") else 0,
            item.fps or 0,
            int(item.abr.replace("kbps", "")) if item.abr and item.abr.endswith("kbps") else 0,
        ),
        reverse=True,
    )

    with _STREAM_CACHE_LOCK:
        _STREAM_CACHE[url] = (time.monotonic(), info, stream_list)

    return info, stream_list, False


def list_streams(info, streams):
    print(f"\nTitle: {info.get('title', 'N/A')}")
    print(f"Uploader: {info.get('uploader', 'N/A')}")
    print(f"Duration: {info.get('duration', 'N/A')} seconds")
    print("\nAvailable formats:")
    print("format_id  type       quality      size")

    for stream in streams:
        type_name = "AUDIO" if stream.is_audio else "VIDEO"
        size_mb = (stream.filesize or 0) // (1024 * 1024)
        print(f"{stream.format_id:10}  {type_name:8}  {stream.resolution:10}  {size_mb:4}MB  {stream.note}")


def download_stream(
    url: str,
    format_id: str,
    output_path: str = ".",
    is_audio: bool = False,
    progress_hook=None,
) -> str:
    outtmpl = os.path.join(output_path, f"%(title)s [%(id)s] [{format_id}].%(ext)s")
    requested_format = format_id if is_audio else f"{format_id}+bestaudio/best"

    opts = ydl_opts()
    opts.update({
        "format": requested_format,
        "outtmpl": outtmpl,
    })
    if progress_hook is not None:
        opts["progress_hooks"] = [progress_hook]

    with YoutubeDL(opts) as ydl:
        ydl.download([url])

    return output_path


def prompt_choice() -> str:
    return input("Enter format_id to download: ").strip()


def cli_main():
    print("YouTube Downloader")
    print("Paste a YouTube URL and choose a quality from the list.")
    url = input("YouTube URL: ").strip()

    if not url:
        print("No URL provided. Exiting.")
        sys.exit(1)

    try:
        info, streams, _ = fetch_streams(url)
    except DownloadError as err:
        print(f"Failed to load video: {err}")
        sys.exit(1)
    except Exception as err:
        print(f"Error loading video: {err}")
        sys.exit(1)

    list_streams(info, streams)

    format_id = prompt_choice()
    selected = next((stream for stream in streams if stream.format_id == format_id), None)
    if selected is None:
        print(f"No format found with id {format_id}.")
        sys.exit(1)

    download_stream(url, format_id, is_audio=selected.is_audio)
    print(f"Downloaded to folder: {os.path.abspath('.')}")


class YouTubeDownloaderGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("YouTube Downloader")
        self.root.geometry("700x780")
        self.root.minsize(700, 760)
        self.root.resizable(True, True)

        self.video_info = None
        self.video_url = None
        self.streams = []
        self.is_downloading = False
        self.selected_stream_index = None
        self._progress_indeterminate_started = False
        self._last_progress_update_at = 0.0
        self._last_progress_value = 0.0

        self._build_ui()

    def _build_ui(self):
        ensure_ffmpeg()
        self.root.configure(background="#000000")
        self.root.title("YouTube Downloader // RETRO CRT")

        self._font_normal = tkfont.Font(family="Courier New", size=10)
        self._font_bold = tkfont.Font(family="Courier New", size=12, weight="bold")
        self.root.option_add("*Font", self._font_normal)
        self.root.option_add("*Background", "#000000")
        self.root.option_add("*Foreground", "#00FF41")
        self.root.option_add("*HighlightBackground", "#000000")
        self.root.option_add("*HighlightColor", "#00FF41")
        self.root.option_add("*selectBackground", "#00FF41")
        self.root.option_add("*selectForeground", "#000000")

        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure("Retro.TFrame", background="#000000")
        style.configure("Retro.TLabel", background="#000000", foreground="#00FF41", font=self._font_normal)
        style.configure("Retro.TLabelframe", background="#000000", foreground="#00FF41")
        style.configure("Retro.TLabelframe.Label", background="#000000", foreground="#00FF41", font=self._font_normal)
        style.configure("Retro.TButton", background="#000000", foreground="#00FF41", bordercolor="#00FF41", lightcolor="#000000", darkcolor="#000000", padding=6, relief="flat")
        style.map("Retro.TButton", background=[("active", "#001100"), ("pressed", "#002200")], foreground=[("active", "#00FF41")])
        style.configure("Retro.TEntry", fieldbackground="#000000", foreground="#00FF41", bordercolor="#00FF41", insertcolor="#00FF41", relief="flat")
        style.map("Retro.TEntry", fieldbackground=[("focus", "#001100")], foreground=[("focus", "#00FF41")])
        style.configure("Retro.Horizontal.TProgressbar", troughcolor="#000000", background="#00FF41", bordercolor="#00FF41")
        style.configure("Retro.Vertical.TScrollbar", background="#00FF41", troughcolor="#000000", bordercolor="#00FF41")
        style.configure("Retro.TScrollbar", background="#00FF41", troughcolor="#000000", bordercolor="#00FF41")

        main_frame = ttk.Frame(self.root, padding=12, style="Retro.TFrame")
        main_frame.pack(fill=tk.BOTH, expand=True)

        header_frame = ttk.Frame(main_frame, style="Retro.TFrame")
        header_frame.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(header_frame, text="C:\\> YOUTUBE DOWNLOADER", style="Retro.TLabel").pack(anchor=tk.W)
        ttk.Label(header_frame, text="[ RETRO CRT TERMINAL / HACKER MODE ]", style="Retro.TLabel").pack(anchor=tk.W)

        url_label = ttk.Label(main_frame, text="YouTube URL:", style="Retro.TLabel")
        url_label.pack(anchor=tk.W)

        self.url_entry = ttk.Entry(main_frame, width=88, style="Retro.TEntry")
        self.url_entry.pack(fill=tk.X, pady=6)

        load_frame = ttk.Frame(main_frame, style="Retro.TFrame")
        load_frame.pack(fill=tk.X, pady=(0, 10))

        self.load_button = ttk.Button(load_frame, text="Load streams", command=self.on_load_streams, style="Retro.TButton")
        self.load_button.pack(side=tk.LEFT)

        output_label = ttk.Label(load_frame, text="Save folder:", style="Retro.TLabel")
        output_label.pack(side=tk.LEFT, padx=(18, 4))

        self.output_entry = ttk.Entry(load_frame, width=44, style="Retro.TEntry")
        self.output_entry.insert(0, os.getcwd())
        self.output_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)

        browse_button = ttk.Button(load_frame, text="Browse", command=self.on_browse_folder, style="Retro.TButton")
        browse_button.pack(side=tk.LEFT, padx=(4, 0))

        self.download_button = ttk.Button(load_frame, text="Download", command=self.on_download_stream, state=tk.DISABLED, style="Retro.TButton")
        self.download_button.pack(side=tk.LEFT, padx=(8, 0))

        info_frame = ttk.LabelFrame(main_frame, text="Video info", padding=10, style="Retro.TLabelframe")
        info_frame.pack(fill=tk.X, pady=(0, 10))

        self.title_var = tk.StringVar(value="Title: n/a")
        self.uploader_var = tk.StringVar(value="Uploader: n/a")
        self.length_var = tk.StringVar(value="Length: n/a")

        ttk.Label(info_frame, textvariable=self.title_var, style="Retro.TLabel").pack(anchor=tk.W)
        ttk.Label(info_frame, textvariable=self.uploader_var, style="Retro.TLabel").pack(anchor=tk.W, pady=2)
        ttk.Label(info_frame, textvariable=self.length_var, style="Retro.TLabel").pack(anchor=tk.W)

        streams_frame = ttk.LabelFrame(main_frame, text="Available streams", padding=10, style="Retro.TLabelframe")
        streams_frame.pack(fill=tk.BOTH, expand=True)

        self.streams_listbox = tk.Listbox(
            streams_frame,
            height=16,
            exportselection=False,
            bg="#000000",
            fg="#00FF41",
            selectbackground="#00FF41",
            selectforeground="#000000",
            highlightthickness=1,
            highlightbackground="#00FF41",
            highlightcolor="#00FF41",
            relief="flat",
            bd=0,
            font=self._font_normal,
        )
        self.streams_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.streams_listbox.bind("<<ListboxSelect>>", self.on_stream_selected)

        scrollbar = ttk.Scrollbar(streams_frame, orient=tk.VERTICAL, command=self.streams_listbox.yview, style="Retro.Vertical.TScrollbar")
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.streams_listbox.config(yscrollcommand=scrollbar.set)

        self.selected_stream_var = tk.StringVar(value="Selected stream: none")
        selected_label = ttk.Label(main_frame, textvariable=self.selected_stream_var, style="Retro.TLabel")
        selected_label.pack(anchor=tk.W, pady=(6, 8))

        self.status_var = tk.StringVar(value="Ready")
        self._status_message = "Ready"
        self._status_cursor_visible = True
        self._status_blinking = False
        self._is_loading = False
        self._spinner_frames = ["|", "/", "-", "\\"]
        self._spinner_index = 0
        self._spinner_running = False
        status_label = ttk.Label(main_frame, textvariable=self.status_var, style="Retro.TLabel")
        status_label.pack(anchor=tk.W, pady=(10, 0))

        progress_container = ttk.LabelFrame(main_frame, text="Download progress", padding=12, style="Retro.TLabelframe")
        progress_container.pack(fill=tk.X, pady=(10, 10))

        self.progress_var = tk.DoubleVar(value=0.0)
        self.progress_text_var = tk.StringVar(value="0%")
        self.spinner_text_var = tk.StringVar(value="")

        progress_host = tk.Frame(progress_container, bg="#000000", height=40, relief=tk.FLAT, bd=1)
        progress_host.pack(fill=tk.X, pady=(0, 6))
        progress_host.pack_propagate(False)

        self.progress_bar = ttk.Progressbar(
            progress_host,
            variable=self.progress_var,
            maximum=100.0,
            mode="determinate",
            length=660,
            style="Retro.Horizontal.TProgressbar",
        )
        self.progress_bar.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        self.progress_text = ttk.Label(progress_container, textvariable=self.progress_text_var, anchor=tk.E, style="Retro.TLabel")
        self.progress_text.pack(fill=tk.X)
        self.spinner_label = ttk.Label(progress_container, textvariable=self.spinner_text_var, anchor=tk.W, style="Retro.TLabel")
        self.spinner_label.pack(fill=tk.X, pady=(2, 0))

        help_label = ttk.Label(main_frame, text="First load streams, then select one from the list and click Download.", style="Retro.TLabel")
        help_label.pack(anchor=tk.W, pady=(0, 4))

        self._start_blinking_status()

    def _apply_retro_theme(self):
        return None

    def _start_blinking_status(self):
        if self._status_blinking:
            return
        self._status_blinking = True
        self._blink_status()

    def _blink_status(self):
        if not self._status_blinking:
            return
        if not self.is_downloading and not self._is_loading:
            self._status_cursor_visible = not self._status_cursor_visible
            self._refresh_status_text()
        self.root.after(500, self._blink_status)

    def _refresh_status_text(self):
        if self._status_blinking and not self.is_downloading and not self._is_loading:
            cursor = " _" if self._status_cursor_visible else " "
            self.status_var.set(f"{self._status_message}{cursor}")
        else:
            self.status_var.set(self._status_message)

    def _animate_text_var(self, variable: tk.StringVar, full_text: str):
        current = ""

        def step():
            nonlocal current
            if len(current) < len(full_text):
                current = full_text[: len(current) + 1]
                variable.set(current)
                self.root.after(18, step)
            else:
                variable.set(full_text)

        self.root.after(18, step)

    def _start_spinner(self):
        if self._spinner_running:
            return
        self._spinner_running = True
        self._animate_spinner()

    def _animate_spinner(self):
        if not self._spinner_running:
            return
        frame = self._spinner_frames[self._spinner_index % len(self._spinner_frames)]
        self._spinner_index += 1
        self.spinner_text_var.set(f"{frame} Working...")
        self.root.after(120, self._animate_spinner)

    def _stop_spinner(self):
        self._spinner_running = False
        self.spinner_text_var.set("")

    def set_status(self, message: str):
        self._status_message = message
        self._refresh_status_text()

    def _download_complete(self):
        self.is_downloading = False
        self._stop_spinner()
        self.download_button.config(state=tk.NORMAL if self.selected_stream_index is not None else tk.DISABLED)
        self._refresh_status_text()

    def _on_load_complete(self):
        if hasattr(self, "_load_timeout_id") and self._load_timeout_id:
            self.root.after_cancel(self._load_timeout_id)
            self._load_timeout_id = None

        self._is_loading = False
        self.load_button.config(state=tk.NORMAL)
        if not self.streams:
            self.download_button.config(state=tk.DISABLED)
        self._refresh_status_text()

    def _loading_timeout(self):
        self._load_timeout_id = None
        self.load_button.config(state=tk.NORMAL)
        self.download_button.config(state=tk.DISABLED)
        self.set_status("Load timed out")
        messagebox.showerror("Timeout", "Stream loading is taking too long. Check your URL and internet connection.")

    def on_browse_folder(self):
        selected = filedialog.askdirectory(initialdir=self.output_entry.get())
        if selected:
            self.output_entry.delete(0, tk.END)
            self.output_entry.insert(0, selected)

    def on_load_streams(self):
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showwarning("Missing URL", "Please enter a YouTube URL first.")
            return

        self._is_loading = True
        self.set_status("Loading streams...")
        self.load_button.config(state=tk.DISABLED)
        self.download_button.config(state=tk.DISABLED)
        self.streams_listbox.delete(0, tk.END)
        self._progress_indeterminate_started = False
        self._last_progress_update_at = 0.0
        self._last_progress_value = 0.0
        self.title_var.set("Title: loading...")
        self.uploader_var.set("Uploader: loading...")
        self.length_var.set("Length: loading...")

        if hasattr(self, "_load_timeout_id") and self._load_timeout_id:
            self.root.after_cancel(self._load_timeout_id)
        self._load_timeout_id = self.root.after(20000, self._loading_timeout)

        thread = threading.Thread(target=self._load_streams_thread, args=(url,), daemon=True)
        thread.start()

    def _load_streams_thread(self, url: str):
        try:
            info, streams, cached = fetch_streams(url)
        except DownloadError as err:
            self.root.after(0, lambda: messagebox.showerror("Failed to load video", f"{err}"))
            self.root.after(0, lambda: self.set_status("Load failed"))
            self.root.after(0, self._on_load_complete)
            return
        except Exception as err:
            self.root.after(0, lambda: messagebox.showerror("Error", f"Failed to load video: {err}"))
            self.root.after(0, lambda: self.set_status("Load failed"))
            self.root.after(0, self._on_load_complete)
            return

        self.video_info = info
        self.video_url = url
        self.streams = streams
        self.root.after(0, lambda: self._populate_streams(cached=cached))

    def _populate_streams(self, cached: bool = False):
        self._is_loading = False
        self._stop_spinner()
        title = f"Title: {self.video_info.get('title', 'N/A')}"
        uploader = f"Uploader: {self.video_info.get('uploader', 'N/A')}"
        duration = self.video_info.get("duration")
        length = f"Length: {duration} seconds" if duration else "Length: N/A"

        self.title_var.set("")
        self.uploader_var.set("")
        self.length_var.set("")
        self._animate_text_var(self.title_var, title)
        self.root.after(120, lambda: self._animate_text_var(self.uploader_var, uploader))
        self.root.after(240, lambda: self._animate_text_var(self.length_var, length))

        self.streams_listbox.delete(0, tk.END)
        for stream in self.streams:
            self.streams_listbox.insert(tk.END, stream.label())

        self.set_status("Streams loaded from cache" if cached else "Streams loaded")
        self.selected_stream_var.set("Selected stream: none")
        self.selected_stream_index = None
        self.download_button["state"] = tk.DISABLED
        self._on_load_complete()

    def on_download_stream(self):
        selection = self.streams_listbox.curselection()
        if not selection:
            messagebox.showwarning("No selection", "Please choose a stream from the list.")
            return

        if self.video_info is None:
            messagebox.showwarning("No video", "Load video streams first.")
            return

        output_path = self.output_entry.get().strip() or os.getcwd()
        if not os.path.isdir(output_path):
            messagebox.showerror("Invalid folder", "The selected download folder does not exist.")
            return

        stream = self.streams[selection[0]]
        self.download_button.config(state=tk.DISABLED)
        self.is_downloading = True
        self._is_loading = False
        self.progress_var.set(0.0)
        self.progress_text_var.set("0%")
        self._last_progress_update_at = 0.0
        self._last_progress_value = 0.0
        self._progress_indeterminate_started = False
        self.progress_bar.stop()
        self.progress_bar.config(mode="determinate", value=0)
        self.set_status("Downloading...")

        thread = threading.Thread(target=self._download_thread, args=(stream, output_path), daemon=True)
        thread.start()

    def on_stream_selected(self, event):
        selection = self.streams_listbox.curselection()
        if not selection:
            self.selected_stream_var.set("Selected stream: none")
            self.selected_stream_index = None
            self.download_button.config(state=tk.DISABLED)
            return

        self.selected_stream_index = selection[0]
        stream = self.streams[self.selected_stream_index]
        self.selected_stream_var.set(f"Selected stream: {stream.format_id} ({stream.resolution or stream.abr})")
        if not self.is_downloading:
            self.download_button.config(state=tk.NORMAL)

    def _download_thread(self, stream: StreamFormat, output_path: str):
        def progress_hook(d):
            status = d.get("status")
            if status == "downloading":
                downloaded = d.get("downloaded_bytes") or 0
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                if total and total > 0:
                    percent = (downloaded / total) * 100
                    safe_percent = min(percent, 100.0)
                    now = time.monotonic()
                    if safe_percent - self._last_progress_value >= 1.0 or now - self._last_progress_update_at >= 0.2:
                        self._last_progress_value = safe_percent
                        self._last_progress_update_at = now
                        self.root.after(0, lambda p=safe_percent: self.progress_var.set(p))
                        self.root.after(0, lambda p=safe_percent: self.progress_text_var.set(f"{int(p)}%"))
                        self.root.after(0, lambda p=safe_percent: self.set_status(f"Downloading... {int(p)}%"))
                else:
                    if not self._progress_indeterminate_started:
                        self._progress_indeterminate_started = True
                        self.root.after(0, self._start_spinner)
                        self.root.after(0, lambda: self.progress_bar.config(mode="indeterminate"))
                        self.root.after(0, lambda: self.progress_bar.start(10))
                        self.root.after(0, lambda: self.set_status("Downloading..."))
            elif status == "finished":
                self.root.after(0, lambda: self.progress_bar.stop())
                self.root.after(0, lambda: self.progress_var.set(100.0))
                self.root.after(0, lambda: self.progress_text_var.set("100%"))
                self.root.after(0, lambda: self.progress_bar.config(mode="determinate", value=100.0))
                self.root.after(0, lambda: self.set_status("Download finished"))

        try:
            download_stream(
                self.video_url,
                stream.format_id,
                output_path=output_path,
                is_audio=stream.is_audio,
                progress_hook=progress_hook,
            )
        except DownloadError as err:
            err_text = str(err).lower()
            if "ffmpeg" in err_text or "ffprobe" in err_text or "merge" in err_text:
                self.root.after(
                    0,
                    lambda: messagebox.showwarning(
                        "FFmpeg required",
                        "Video/audio merging failed. Install ffmpeg and add it to your PATH.",
                    ),
                )
            self.root.after(0, lambda: messagebox.showerror("Download error", f"Failed to download: {err}"))
            self.root.after(0, lambda: self.set_status("Download failed"))
        except Exception as err:
            err_text = str(err).lower()
            if "ffmpeg" in err_text or "ffprobe" in err_text or "merge" in err_text:
                self.root.after(
                    0,
                    lambda: messagebox.showwarning(
                        "FFmpeg required",
                        "Video/audio merging failed. Install ffmpeg and add it to your PATH.",
                    ),
                )
            self.root.after(0, lambda: messagebox.showerror("Download error", f"Failed to download: {err}"))
            self.root.after(0, lambda: self.set_status("Download failed"))
        else:
            self.root.after(0, self._stop_spinner)
            self.root.after(0, lambda: self.progress_bar.stop())
            self.root.after(0, lambda: self.progress_var.set(100.0))
            self.root.after(0, lambda: self.progress_bar.config(value=100.0, mode="determinate"))
            self.root.after(0, lambda: self.progress_text_var.set("100%"))
            self.root.after(0, lambda: self.set_status(f"Downloaded to {output_path}"))
        finally:
            self.root.after(0, self._download_complete)


def gui_main():
    root = tk.Tk()
    app = YouTubeDownloaderGUI(root)
    root.mainloop()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        cli_main()
    else:
        gui_main()
