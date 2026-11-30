@echo off
rem DubForge launcher - runs dubforge.py with Dub Together's bundled Python.
rem Drag a video onto this file for the full automatic run, or call it with
rem the same arguments as dubforge.py (prep / build / auto ...).
setlocal
set "HERE=%~dp0"
set "PY="
if defined DUBTOGETHER_DIR if exist "%DUBTOGETHER_DIR%\bin\python\python.exe" set "PY=%DUBTOGETHER_DIR%\bin\python\python.exe"
if not defined PY if exist "%HERE%..\bin\python\python.exe" set "PY=%HERE%..\bin\python\python.exe"
if not defined PY if exist "C:\Program Files (x86)\Steam\steamapps\common\Dub Together\bin\python\python.exe" set "PY=C:\Program Files (x86)\Steam\steamapps\common\Dub Together\bin\python\python.exe"
if not defined PY (
  echo Dub Together not found. Set DUBTOGETHER_DIR to the game folder, e.g.
  echo   set DUBTOGETHER_DIR=D:\SteamLibrary\steamapps\common\Dub Together
  pause
  exit /b 1
)
if "%~1"=="" (
  "%PY%" -X utf8 "%HERE%dubforge.py" --help
  pause
  exit /b 0
)
set "FIRST=%~1"
if "%FIRST:~0,1%"=="-" goto pass
if exist "%~1\" goto pass
if /i "%~1"=="prep" goto pass
if /i "%~1"=="build" goto pass
if /i "%~1"=="auto" goto pass
rem A video was dropped: transcribe, guess 4 speakers, stop for review.
"%PY%" -X utf8 "%HERE%dubforge.py" prep "%~1" --speakers 4
echo.
echo Next: open the script.tsv in the .dubforge folder next to your video,
echo rename S1..S4 to the real characters, delete lines you don't want,
echo then drag the .dubforge folder onto DubForge.bat to build the pack.
pause
exit /b
:pass
if exist "%~1\" (
  "%PY%" -X utf8 "%HERE%dubforge.py" build "%~1" --split-minutes 12
  pause
  exit /b
)
"%PY%" -X utf8 "%HERE%dubforge.py" %*
