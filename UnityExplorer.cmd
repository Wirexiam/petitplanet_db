@echo off
setlocal DisableDelayedExpansion
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" goto setup
if "%~1"=="" goto project
".venv\Scripts\python.exe" -X utf8 -m ppdb.explorer --input "%~f1"
if errorlevel 1 goto failed
set "page=generated\custom\index.html"
goto show

:project
if not exist "generated\explorer\catalog.js" (
    ".venv\Scripts\python.exe" -X utf8 -m ppdb.explorer
    if errorlevel 1 goto failed
)
set "page=explorer.html"

:show
if not defined PPDB_NO_OPEN start "" "%page%"
popd
exit /b 0

:setup
echo Создайте окружение по README.txt.
:failed
echo Сборка не завершена. Проверьте путь и формат открытых данных.
if not defined PPDB_NO_OPEN pause
popd
exit /b 1
