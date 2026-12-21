@echo off
setlocal
echo AniLab Monitor: http://127.0.0.1:18761/monitor.html
echo ComfyUI + NewBie UI (after starting Colab): http://127.0.0.1:8188/
start "" http://127.0.0.1:18761/monitor.html
python "%~dp0..\src\monitor_server.py" %*
if errorlevel 1 pause
endlocal
