@echo off
setlocal
cd /d "%~dp0"
set "NODE_PATH="
set "NODE_OPTIONS="
"runtime\bin\node.exe" setup\config.mjs
set "result=%ERRORLEVEL%"
if /i not "%~1"=="--quiet" pause
exit /b %result%
