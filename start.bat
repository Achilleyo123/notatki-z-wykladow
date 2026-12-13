@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  py -3 -m venv .venv
  if errorlevel 1 (echo Nie udalo sie utworzyc srodowiska Python. & pause & exit /b 1)
)
".venv\Scripts\python.exe" -c "import fastapi, uvicorn, websockets, multipart, keyring, anthropic, openai" >nul 2>&1
if errorlevel 1 (
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (echo Instalacja zaleznosci nie powiodla sie. & pause & exit /b 1)
)
".venv\Scripts\python.exe" -m lecture_app.launch_helper check
set "LECTURE_SERVER_STATUS=%ERRORLEVEL%"
if "%LECTURE_SERVER_STATUS%"=="2" (
  echo Nadal dziala poprzednia wersja serwera. Po zakonczeniu transkrypcji zamknij jego okno konsoli i uruchom aplikacje ponownie.
  pause
  exit /b 2
)
if "%LECTURE_SERVER_STATUS%"=="0" (
  if /I not "%~1"=="--no-browser" start "" ".venv\Scripts\pythonw.exe" -m lecture_app.launch_helper open
  exit /b 0
)
if /I not "%~1"=="--no-browser" start "" ".venv\Scripts\pythonw.exe" -m lecture_app.launch_helper open
".venv\Scripts\python.exe" -m uvicorn lecture_app.main:app --host 127.0.0.1 --port 8765
pause
