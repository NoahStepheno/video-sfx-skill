@echo off
setlocal
set "pkg=%~dp0..\dist\VideoSFX-Windows-x64"
set "VIDEO_SFX_BIN=%pkg%\app\bin"
set "VIDEO_SFX_CLI=%pkg%\VideoSFX-CLI.exe"
if not exist "%VIDEO_SFX_CLI%" (
    echo Extract VideoSFX-Windows-x64.zip to dist first.
    exit /b 1
)
set "PATH=%VIDEO_SFX_BIN%;%SystemRoot%\System32;%SystemRoot%"
"%pkg%\runtime\python.exe" -B "%~dp0..\tests\test_sfx.py" -v
exit /b %errorlevel%
