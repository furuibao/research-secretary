@echo off
rem Finds Python, then starts the app. No argument: open the window.
setlocal
cd /d "%~dp0.."
set "D=%USERPROFILE%\anaconda3\envs\research"
if exist "%D%\python.exe" goto found
set "D=%USERPROFILE%\anaconda3"
if exist "%D%\python.exe" goto found
set "D=%USERPROFILE%\anaconda3"
if exist "%D%\python.exe" goto found
set "D=%USERPROFILE%\miniconda3"
if exist "%D%\python.exe" goto found
where py >nul 2>nul
if errorlevel 1 goto none
if "%~1"=="" (start "" pyw -3 "%~dp0..\server.py") else (py -3 "%~dp0..\server.py" %* & pause)
goto end
:found
if "%~1"=="" (start "" "%D%\pythonw.exe" "%~dp0..\server.py") else ("%D%\python.exe" "%~dp0..\server.py" %* & pause)
goto end
:none
echo Python was not found. Open tools\run.bat with Notepad and set the folder after "D=".
pause
:end
