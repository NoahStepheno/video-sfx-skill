@echo off
setlocal
set "app=%~dp0..\..\..\..\dist\VideoSFX-Windows-x64\VideoSFX-CLI.exe"
if exist "%app%" (
    "%app%" %*
    exit /b
)
if defined VIDEO_SFX_BIN set "PATH=%VIDEO_SFX_BIN%;%PATH%"
where ffmpeg >nul 2>nul || goto media
where ffprobe >nul 2>nul || goto media
py -3 -c "import sys;sys.exit(sys.version_info<(3,9))" 2>nul && goto py
python -c "import sys;sys.exit(sys.version_info<(3,9))" 2>nul && goto python
echo Use VideoSFX.exe or install Python 3.9+ from https://www.python.org/downloads/
exit /b 1
:media
echo Use VideoSFX.exe or install FFmpeg and FFprobe from https://ffmpeg.org/download.html
exit /b 1
:py
py -3 "%~dp0sfx.py" %*
exit /b
:python
python "%~dp0sfx.py" %*
exit /b
