<#
.SYNOPSIS
  Actualiza una instalación existente con esta versión, sin perder datos.

.DESCRIPTION
  Se ejecuta desde la carpeta de la VERSIÓN NUEVA (descomprimida aparte) indicando la instalación:
    1. Detiene el servidor y crea un respaldo completo con la versión instalada.
    2. Reemplaza el código (app, migraciones, instalador). Nunca toca instance\ (datos), .env ni .venv.
    3. Instala las dependencias nuevas y aplica las migraciones.
    4. Vuelve a iniciar el servidor.
  Si algo falla después del respaldo, el respaldo queda en instance\backups para restaurarlo.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File instalador\actualizar.ps1 -Instalacion C:\RutaVerde
#>
param([Parameter(Mandatory = $true)] [string] $Instalacion)
$ErrorActionPreference = 'Stop'
$Nueva = Split-Path -Parent $PSScriptRoot
$Instalacion = (Resolve-Path $Instalacion).Path
if ($Nueva -eq $Instalacion) { throw 'Ejecuta este script desde la carpeta de la versión nueva, no desde la instalación.' }
if (-not (Test-Path (Join-Path $Instalacion 'instance'))) { throw "$Instalacion no parece una instalación (falta instance\)." }

. (Join-Path $Instalacion 'instalador\comun.ps1')      # funciones apuntando a la instalación existente
Write-Host "Actualizando $Instalacion con la versión de $Nueva" -ForegroundColor Cyan

Escribir-Paso 'Deteniendo el servidor'
Detener-Servidor | Out-Null

Escribir-Paso 'Respaldo previo (versión instalada)'
Ejecutar-Flask @('rv', 'respaldo')

Escribir-Paso 'Copiando el código nuevo'
foreach ($carpeta in @('app', 'migrations', 'instalador', 'docs')) {
    $origen = Join-Path $Nueva $carpeta
    if (Test-Path $origen) {
        robocopy $origen (Join-Path $Instalacion $carpeta) /MIR /XD __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
        if ($LASTEXITCODE -ge 8) { throw "Falló la copia de $carpeta" }
    }
}
foreach ($archivo in @('run.py', 'requirements.txt', 'README.md', 'CHANGELOG.md', 'INSTALAR.bat', 'DESINSTALAR.bat')) {
    $origen = Join-Path $Nueva $archivo
    if (Test-Path $origen) { Copy-Item $origen (Join-Path $Instalacion $archivo) -Force }
}
$paquetes = Join-Path $Nueva 'paquetes'

Escribir-Paso 'Dependencias y base de datos'
$requisitos = Join-Path $Instalacion 'requirements.txt'
if (Test-Path $paquetes) { & $PythonVenv -m pip install --no-index --find-links $paquetes -r $requisitos --disable-pip-version-check }
else { & $PythonVenv -m pip install -r $requisitos --disable-pip-version-check }
if ($LASTEXITCODE -ne 0) { throw 'No se pudieron instalar las dependencias.' }
Ejecutar-Flask @('rv', 'inicializar')

Escribir-Paso 'Iniciando el servidor'
Iniciar-Servidor
$puerto = (Leer-Env)['RUTAVERDE_PORT']; if (-not $puerto) { $puerto = 5000 }
if (Esperar-Servidor ([int]$puerto)) { Write-Host "Actualización terminada: http://localhost:$puerto" -ForegroundColor Cyan }
else { Escribir-Aviso "El servidor no respondió. Revisa $Instalacion\instance\logs\servidor.log" }
