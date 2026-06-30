@echo off
echo Starting Discogs Label Maker...
echo.

REM Check if virtual environment exists
if not exist ".venv" (
    echo Virtual environment not found!
    echo Please run setup.bat first.
    pause
    exit /b 1
)

REM Activate virtual environment and run the app
call .venv\Scripts\activate.bat

echo Checking dependencies...
pip install -q -r requirements.txt

echo.
echo Starting server...
echo The app will be available at: http://localhost:5151
echo.
echo Press Ctrl+C to stop the server.
echo.

start http://localhost:5151

python run.py
