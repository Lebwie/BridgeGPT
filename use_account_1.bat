@echo off
title Switch to Account 1
cd /d "%~dp0"
echo ===================================================
echo   ⚡ Switching Dual-AI to Account 1 (Primary)...
echo ===================================================
python account_manager.py --switch 1
echo.
echo 🟢 Account 1 is now active!
echo All /gpt and /gptdeep queries will use Account 1.
echo.
pause
