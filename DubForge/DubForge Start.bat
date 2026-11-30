@echo off
rem Double-click to start DubForge (guided: pick video, answer a few questions, build).
powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -File "%~dp0DubForge.ps1" %*
