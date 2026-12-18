@echo off
chcp 65001 >nul
python "%~dp0orchestrator\receiver.py"
pause