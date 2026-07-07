import tkinter as tk
from youtube_downloader import YouTubeDownloaderGUI
root = tk.Tk()
root.withdraw()
app = YouTubeDownloaderGUI(root)
print('widget', app.progress_bar)
print('mapped', app.progress_bar.winfo_ismapped())
print('pack', app.progress_bar.pack_info())
print('master', type(app.progress_bar.master), app.progress_bar.master.winfo_class())
print('master pack', app.progress_bar.master.pack_info())
print('root children', [type(child).__name__ + ':' + child.winfo_class() for child in app.root.winfo_children()])
root.destroy()
