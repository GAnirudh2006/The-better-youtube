@echo off
setlocal
cd /d "%~dp0"
if not exist ".studio\Scripts\python.exe" (
  python -m venv .studio
  if errorlevel 1 goto fail
)
".studio\Scripts\python.exe" -c "import flask,waitress,numpy,tokenizers,onnxruntime,dotenv" 2>nul
if errorlevel 1 (
  ".studio\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto fail
)
echo First launch needs Internet for the model. Open the address printed below when ready.
".studio\Scripts\python.exe" -B app.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Startup failed. Check Python 3.13, Internet access and the port. See README.md.
pause
exit /b 1
