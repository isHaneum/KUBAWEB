@echo off
setlocal
set "APP_DIR=%~dp0server_manager"
if exist "%~dp0outputs\KUBA_Server_Manager.exe" (
  start "KUBA Server Manager" "%~dp0outputs\KUBA_Server_Manager.exe"
  exit /b 0
)
where pythonw.exe >nul 2>nul
if errorlevel 1 (
  echo Python is required to run KUBA Server Manager.
  pause
  exit /b 1
)
start "KUBA Server Manager" pythonw.exe "%APP_DIR%\kuba_server_manager.py"
endlocal
