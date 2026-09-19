@echo off
title Log In - Account 2
cd /d "%~dp0"
echo ========================================================
echo   🔐 Opening browser for Account 2 Login...
echo ========================================================
echo.
python account_manager.py --login 2
echo.
pause
