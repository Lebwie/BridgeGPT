@echo off
title Switch to Account 2
cd /d "%~dp0"
echo ===================================================
echo   ⚡ Switching Dual-AI to Account 2...
echo ===================================================
python account_manager.py --switch 2
echo.
echo 🟢 Account 2 is now active!
echo All /gpt and /gptdeep queries will use Account 2.
echo.
echo If you haven't logged in to Account 2 yet, run login_account_2.bat
echo ===================================================
pause
