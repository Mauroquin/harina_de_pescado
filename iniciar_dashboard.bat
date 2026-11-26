@echo off
chcp 65001 >nul
title Dashboard - Harina de pescado en el Peru

echo Iniciando el dashboard en WSL (Ubuntu)...
echo.

wsl -d Ubuntu bash -lc "cd ~/proyecto_final && .venv/bin/python -m streamlit run app.py"

if errorlevel 1 (
    echo.
    echo No se pudo iniciar el dashboard.
    echo Revisa que las dependencias esten instaladas en WSL:
    echo     wsl -d Ubuntu bash -lc "cd ~/proyecto_final ^&^& .venv/bin/python -m pip install -r requirements.txt"
    echo.
    pause
)
