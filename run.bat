@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"

set PYTHON=C:\Users\mpn\AppData\Local\Programs\Python\Python39\python.exe

if not exist "%PYTHON%" (
    echo ERROR: Python not found
    pause
    exit /b
)

echo ===================================
echo   Task2 Extraction Tool
echo ===================================
echo.
echo [1] Mock Mode
echo [2] DeepSeek API
echo [3] View Results
echo.

:ask
set /p choice="Select (1/2/3): "

if "%choice%"=="1" goto mock
if "%choice%"=="2" goto api
if "%choice%"=="3" goto view
echo Invalid choice.
goto ask

:mock
echo Running Mock Mode...
%PYTHON% extract.py --report
echo Done.
pause
exit /b

:api
if not "%DEEPSEEK_API_KEY%"=="" goto api_run
set /p DSKEY="DeepSeek API Key: "
if "!DSKEY!"=="" (
    echo No key entered.
    pause
    exit /b
)
set DEEPSEEK_API_KEY=!DSKEY!

:api_run
echo Calling DeepSeek API...
%PYTHON% extract.py --api --report
echo Done.
pause
exit /b

:view
echo.
%PYTHON% -c "import json; r=json.load(open('extracted_results.json','r',encoding='utf-8')); [print(json.dumps(x,ensure_ascii=False,indent=2)) for x in r[:2]]"
echo.
%PYTHON% -c "import json; r=json.load(open('weekly_report.json','r',encoding='utf-8')); print(json.dumps(r,ensure_ascii=False,indent=2))"
pause
exit /b
