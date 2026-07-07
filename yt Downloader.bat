@echo off
setlocal

REM Use the venv pythonw interpreter to launch the GUI without a console window.
set PYTHONW_EXE=%~dp0\.venv\Scripts\pythonw.exe
if exist "%PYTHONW_EXE%" (
    start "" /B "%PYTHONW_EXE%" "%~dp0\youtube_downloader.py"
) else (
    start "" /B pythonw "%~dp0\youtube_downloader.py"
)

endlocal
