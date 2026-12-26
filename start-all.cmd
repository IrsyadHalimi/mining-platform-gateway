@echo off
cd /d "%~dp0"
.\gateway\.venv\Scripts\python.exe platform_ctl.py start %*
