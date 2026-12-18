@echo off
rem Spotify Şarkı Sözleri penceresini konsolsuz başlatır.
rem Gerekli Python paketlerinden biri eksikse önce onları kurar.
cd /d "%~dp0"
python -c "import PySide6, requests, numpy, soundcard, winrt.windows.media.control" >nul 2>&1 || python -m pip install --quiet -r requirements.txt
start "" pythonw "%~dp0sozler.py"
