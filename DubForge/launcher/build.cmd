@echo off
rem Rebuilds DubForge.exe and the icon. Uses the C# compiler that ships with Windows (.NET Framework 4).
setlocal
set "HERE=%~dp0"
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
"%CSC%" /nologo /target:winexe /optimize+ /win32icon:"%HERE%..\ui\icon.ico" /r:System.Windows.Forms.dll /out:"%HERE%..\DubForge.exe" "%HERE%DubForge.cs"
