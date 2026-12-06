@echo off
cd /d "%~dp0"
python -m pip install -q -r requirements.txt
echo.
echo   Abra en el navegador: http://localhost:5000
echo   En otros equipos de la misma red use la IP de esta PC, ej: http://192.168.1.10:5000
echo.
python run.py
pause
