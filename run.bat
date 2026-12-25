@echo off
title Karnameh Digital

echo.
echo  ======================================
echo    Karnameh - Kanameh Digital
echo  ======================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo  [ERROR] Python peyda nashod.
    echo  Download: https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist "venv\" (
    echo  [SETUP] Dar hal sakhte virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo  [ERROR] Sakht virtual environment shekast khord.
        pause
        exit /b 1
    )
    echo  [OK] Virtual environment sakhte shod.
)

call venv\Scripts\activate.bat

echo  [CHECK] Nasbe dependencies...
pip install -r requirements.txt --quiet --disable-pip-version-check
if errorlevel 1 (
    echo  [ERROR] Nasbe dependencies ba moshkel mowajeh shod.
    pause
    exit /b 1
)
echo  [OK] Dependencies amadeh hastand.

echo  [DB] Dar hal ejraye migrate...
python manage.py migrate
if errorlevel 1 (
    echo  [ERROR] migrate ba moshkel mowajeh shod.
    pause
    exit /b 1
)
echo  [OK] Database be-rooz ast.

echo.
echo  ======================================
echo    Server: http://localhost:8000
echo    Ctrl+C = Khamosh kardan server
echo  ======================================
echo.

timeout /t 2 /nobreak >nul
start "" "http://localhost:8000"

python manage.py runserver
