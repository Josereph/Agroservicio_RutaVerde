@echo off
rem Instala Agroservicio Ruta Verde en esta carpeta: doble clic. Es seguro repetirlo: no borra datos.
setlocal
title Instalar Agroservicio Ruta Verde
cd /d "%~dp0"
if not exist "instalador\instalar.ps1" (
    echo No se encuentra instalador\instalar.ps1: descomprime el paquete completo y vuelve a intentarlo.
    pause
    exit /b 1
)
set "AVISO=las otras computadoras no podran entrar hasta repetir la instalacion como administrador."
net session >nul 2>&1
if errorlevel 1 if not "%~1"=="/elevado" (
    echo Solicitando permiso de administrador...
    powershell -NoProfile -Command "try { Start-Process -FilePath '%~f0' -ArgumentList '/elevado' -Verb RunAs -ErrorAction Stop } catch { exit 1 }"
    if not errorlevel 1 exit /b 0
    echo.
    echo No se concedio el permiso de administrador. Se continua sin el: %AVISO%
    echo.
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0instalador\instalar.ps1"
set "CODIGO=%errorlevel%"
echo.
if not "%CODIGO%"=="0" echo La instalacion NO termino: lee el mensaje de arriba.
pause
exit /b %CODIGO%
