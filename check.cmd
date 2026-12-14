@echo off
setlocal
cd /d "%~dp0"
set "NODE_PATH="
set "NODE_OPTIONS="
set "PYTHONHOME="
set "PYTHONPATH="
"runtime\bin\node.exe" --test --test-concurrency=3 "tests/*.test.mjs"
set "result=%ERRORLEVEL%"
if not "%result%"=="0" (echo Check failed. Keep your current MCP settings.) else (echo All checks passed.)
if /i not "%~1"=="--quiet" pause
exit /b %result%
