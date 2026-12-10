@echo off
rem Desinstala Agroservicio Ruta Verde: doble clic. Pregunta si se conservan o se borran los datos.
setlocal
title Desinstalar Agroservicio Ruta Verde
cd /d "%~dp0"
set "RAIZ=%~dp0"
set "RAIZ=%RAIZ:~0,-1%"
if not exist "instalador\desinstalar.ps1" (
    echo No se encuentra instalador\desinstalar.ps1.
    pause
    exit /b 1
)
if exist "%RAIZ%\.git" (
    echo Esta carpeta es el codigo fuente del sistema ^(tiene .git^), no una instalacion.
    echo No se cambio nada.
    pause
    exit /b 1
)
set "AVISO=la regla del Firewall no se podra quitar."
net session >nul 2>&1
if errorlevel 1 if not "%~1"=="/elevado" (
    echo Solicitando permiso de administrador...
    powershell -NoProfile -Command "try { Start-Process -FilePath '%~f0' -ArgumentList '/elevado' -Verb RunAs -ErrorAction Stop } catch { exit 1 }"
    if not errorlevel 1 exit /b 0
    echo.
    echo No se concedio el permiso de administrador. Se continua sin el: %AVISO%
    echo.
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalador\desinstalar.ps1" -Preguntar
set "CODIGO=%errorlevel%"
if "%CODIGO%"=="10" goto borrar_carpeta
echo.
pause
exit /b %CODIGO%

:borrar_carpeta
rem Solo se borra si la carpeta es realmente una instalacion del sistema.
if exist "%RAIZ%\.git" exit /b 1
if not exist "%RAIZ%\.instalacion" exit /b 1
if not exist "%RAIZ%\run.py" exit /b 1
if not exist "%RAIZ%\instalador\comun.ps1" exit /b 1
cd /d "%TEMP%"
(goto) 2>nul & rmdir /s /q "%RAIZ%"
