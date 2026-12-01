@echo off
cd /d "%~dp0"
set LMS="%USERPROFILE%\.lmstudio\bin\lms.exe"
rem The DJ's writer: LM Studio's server plus the 4B model. 2048 context is what fits in 4 GB; it unloads 15 min after the last break.
%LMS% server start
%LMS% ps | findstr /c:"qwen3-4b-2507" >nul || %LMS% load qwen/qwen3-4b-2507 -c 2048 --ttl 900 -y
start "" http://127.0.0.1:8080/
"C:\Users\NoahR\Desktop\Brain\.venv\Scripts\python.exe" station.py
pause
