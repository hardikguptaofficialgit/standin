@echo off
title StandIn API
cd /d C:\Users\hardi\standin\api
.venv\Scripts\python -m uvicorn app.main:app --port 8100
pause
