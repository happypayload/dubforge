@echo off
rem Fallback for DubForge.exe: starts the DubForge app with the game's Python.
setlocal
set "HERE=%~dp0"
set "PYW="
if defined DUBTOGETHER_DIR if exist "%DUBTOGETHER_DIR%\bin\python\pythonw.exe" set "PYW=%DUBTOGETHER_DIR%\bin\python\pythonw.exe"
if not defined PYW if exist "C:\Program Files (x86)\Steam\steamapps\common\Dub Together\bin\python\pythonw.exe" set "PYW=C:\Program Files (x86)\Steam\steamapps\common\Dub Together\bin\python\pythonw.exe"
if not defined PYW (
  echo Dub Together not found. Set DUBTOGETHER_DIR to the game folder.
  pause
  exit /b 1
)
start "" "%PYW%" -X utf8 "%HERE%dubforge_app.py"
