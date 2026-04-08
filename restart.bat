@echo off
chcp 65001 >nul
title Neural AI Bot - Auto Restart
color 0A
cls

echo.
echo ╔══════════════════════════════════════════════════════════╗
echo ║         🤖 Neural AI Discord Bot                         ║
echo ║         Auto-Restart Mode                                ║
echo ╚══════════════════════════════════════════════════════════╝
echo.
echo 💡 Tips:
echo    - Bot akan auto-restart kalau crash atau ditutup
echo    - Tekan CTRL+C untuk hentikan, tunggu 3 saat untuk restart
echo    - Tutup window ini untuk keluar sepenuhnya
echo.
pause
echo.

:restart_loop
cls
echo [%date% %time%] 🚀 Starting bot...
python main.py

set exit_code=%errorlevel%
if %exit_code% neq 0 (
    echo.
    echo ⚠️  Bot crashed dengan error code %exit_code%
) else (
    echo.
    echo ✅ Bot dihentikan
)

echo.
echo 🔄 Restarting dalam 3 saat... (Tekan CTRL+C untuk batalkan)
timeout /t 3 /nobreak >nul
goto restart_loop
