@echo off
setlocal
if "%~1"=="" (
  set "TARGET=%~dp0..\works\jlu-bachelor-thesis.typ"
) else (
  set "TARGET=%~1"
)
python "%~dp0CalculateChineseCharacters.py" "%TARGET%"
exit /b %ERRORLEVEL%
