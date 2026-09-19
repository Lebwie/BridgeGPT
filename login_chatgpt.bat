@echo off
title ChatGPT Bridge - One-Time Login
echo ========================================================
echo   🔐 Opening browser for one-time ChatGPT Login...
echo ========================================================
echo.
python "%~dp0login_chatgpt.py"
echo.
echo Login window closed. If logged in, your session is saved in browser_profile/!
pause
