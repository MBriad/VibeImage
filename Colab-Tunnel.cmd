@echo off
setlocal
REM Official Google Colab SSH port-forward tunnel via WSL (no ngrok / cloudflared)
REM Usage:
REM   Colab-Tunnel.cmd --check
REM   Colab-Tunnel.cmd -s my-session --gpu L4
wsl.exe -e bash /mnt/d/Users/MBri/Documents/Learn/04-illustration-and-animation/AniLab/colab_ssh_tunnel.sh %*
endlocal
