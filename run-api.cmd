@echo off
title Saya API
cd /d C:\Users\hardi\saya\api
.venv\Scripts\python -m uvicorn app.main:app --port 8100
pause
