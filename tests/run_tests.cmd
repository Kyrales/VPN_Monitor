@echo off
setlocal
set "PYTHONPATH=%~dp0..\src"
pytest
