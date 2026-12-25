@echo off
title Sarki Atolyesi
cd /d "%~dp0"
tasklist /fi "imagename eq ollama.exe" | find /i "ollama.exe" >nul || start "" "%LOCALAPPDATA%\Programs\Ollama\ollama app.exe"
"ACE-Step-1.5\.venv\Scripts\python.exe" -m streamlit run app.py
pause
