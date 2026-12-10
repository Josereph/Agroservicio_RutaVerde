<#
.SYNOPSIS
  Desinstala el sistema de esta PC. Por defecto CONSERVA los datos.

.DESCRIPTION
  Siempre: detiene el servidor y quita el arranque automático, los accesos del escritorio, la regla del
  Firewall y el entorno de Python (.venv). La carpeta instance\ (base de datos, respaldos y documentos)
  queda intacta: para volver a usar el sistema basta con INSTALAR.bat.

  -BorrarDatos: además borra instance\ y .env, después de guardar un respaldo final en el escritorio.
  -Preguntar:   modo de DESINSTALAR.bat; pregunta qué hacer y, si se eligió borrar todo, termina con
                código 10 para que DESINSTALAR.bat elimine la carpeta completa.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File instalador\desinstalar.ps1
#>
param([switch] $Preguntar, [switch] $BorrarDatos)
. "$PSScriptRoot\comun.ps1"
$Instance = Join-Path $Raiz 'instance'
$Marca = Join-Path $Raiz '.instalacion'
# «Borrar todo» (método kamikaze: borra datos y carpeta) está DESACTIVADO durante las pruebas técnicas.
# Para producción: cambiar a $true (solo un administrador del equipo puede ejecutar DESINSTALAR.bat).
$PermitirBorrarTodo = $false

# Protección: la carpeta del código fuente (con .git) nunca se desinstala ni se borra.
if (Test-Path (Join-Path $Raiz '.git')) {
    Write-Host "$Raiz es la carpeta del código fuente (tiene .git), no una instalación." -ForegroundColor Red
    Write-Host 'No se cambió nada. DESINSTALAR solo funciona en carpetas instaladas con INSTALAR.bat.'
    exit 1
}

if ($BorrarDatos -and -not $PermitirBorrarTodo) {
    Write-Host 'Borrar todo está desactivado durante las pruebas técnicas: no se cambió nada.' -ForegroundColor Yellow
    exit 1
}

if ($Preguntar -and -not $PermitirBorrarTodo) {
    Write-Host "Desinstalar $Nombre de $Raiz" -ForegroundColor Cyan
    Write-Host ''
    Write-Host '  Se quitan el arranque automático, los accesos, la regla del Firewall y el entorno de Python.'
    Write-Host '  Los datos y los archivos del sistema se CONSERVAN: para volver a usarlo basta con INSTALAR.bat.'
    Write-Host '  (La opción de borrar todo está desactivada durante las pruebas técnicas.)'
    Write-Host ''
    if ((Read-Host 'Escribe S para desinstalar, cualquier otra tecla cancela') -notin @('S', 's')) {
        Write-Host 'Cancelado: no se cambió nada.'
        exit 0
    }
} elseif ($Preguntar) {
    Write-Host "Desinstalar $Nombre de $Raiz" -ForegroundColor Cyan
    Write-Host ''
    Write-Host '  1. Desinstalar y CONSERVAR los datos (recomendado).'
    Write-Host '     Para volver a usarlo basta con INSTALAR.bat: todo sigue como estaba.'
    Write-Host '  2. Desinstalar y BORRAR TODO: base de datos, respaldos, documentos y esta carpeta.'
    Write-Host '     Antes se guarda un respaldo final en el escritorio.'
    Write-Host '  3. Cancelar'
    Write-Host ''
    switch (Read-Host 'Elige 1, 2 o 3') {
        '1' { }
        '2' { $BorrarDatos = $true }
        default { Write-Host 'Cancelado: no se cambió nada.'; exit 0 }
    }
}

if ($BorrarDatos) {
    if (-not ((Test-Path $Marca) -and (Test-Path (Join-Path $Raiz 'run.py')) -and (Test-Path (Join-Path $Raiz 'app')))) {
        throw "$Raiz no fue instalada con INSTALAR.bat (falta .instalacion): no se borra nada."
    }
    Write-Host ''
    Write-Host 'ATENCIÓN: se borrarán TODOS los datos del sistema (ventas, inventario, clientes, respaldos).' -ForegroundColor Red
    if ((Read-Host 'Para confirmar escribe BORRAR (en mayúsculas)') -cne 'BORRAR') {
        Write-Host 'Cancelado: no se cambió nada.'
        exit 0
    }
}

Escribir-Paso 'Deteniendo el servidor'
Detener-Servidor | Out-Null

if ($BorrarDatos -and (Test-Path $Instance)) {
    Escribir-Paso 'Respaldo final en el escritorio'
    if (-not (Test-Path $PythonVenv)) {
        throw "No se puede crear el respaldo final (falta .venv). No se borró nada: copia $Instance a un lugar seguro y borra la carpeta a mano."
    }
    Ejecutar-Flask @('rv', 'respaldo')
    $ultimo = Get-ChildItem (Join-Path $Instance 'backups') -Filter '*.zip' | Sort-Object LastWriteTime -Descending |
        Select-Object -First 1
    if (-not $ultimo) { throw 'No se encontró el respaldo final: no se borró nada.' }
    # Mismo nombre: copiado a instance\backups de una instalación nueva, se restaura desde Administración → Respaldos.
    $destino = Join-Path $Escritorio $ultimo.Name
    Copy-Item $ultimo.FullName $destino
    if ((Get-Item $destino).Length -ne $ultimo.Length) { throw 'La copia del respaldo final no coincide: no se borró nada.' }
    Write-Host "    Guardado: $destino"
}

Escribir-Paso 'Quitando el arranque automático y los accesos'
foreach ($ruta in @($AccesoInicio, (Join-Path $Escritorio "$Nombre.lnk"), (Join-Path $Escritorio "$Nombre - Punto de venta.lnk"))) {
    if (Test-Path $ruta) { Remove-Item $ruta; Write-Host "    Eliminado: $ruta" }
}
$regla = Get-NetFirewallRule -DisplayName $ReglaFirewall -ErrorAction SilentlyContinue
if ($regla -and (Es-Administrador)) {
    $regla | Remove-NetFirewallRule
    Write-Host '    Regla del Firewall eliminada.'
} elseif ($regla) {
    Escribir-Aviso 'Sin permisos de administrador: la regla del Firewall queda (vuelve a ejecutar como administrador).'
}

Escribir-Paso 'Quitando el entorno de Python (.venv)'
$venv = Join-Path $Raiz '.venv'
if (Test-Path $venv) { Remove-Item $venv -Recurse -Force }

if (-not $BorrarDatos) {
    Write-Host "`nSistema desinstalado. Los datos se conservan en $Instance" -ForegroundColor Cyan
    Write-Host 'Para volver a usarlo: INSTALAR.bat'
    exit 0
}
if ($Preguntar) {
    Write-Host "`nAl pulsar Enter se borrará la carpeta $Raiz y se cerrará esta ventana." -ForegroundColor Yellow
    Write-Host "El respaldo final quedó en el escritorio."
    Read-Host 'Pulsa Enter para terminar' | Out-Null
    exit 10
}
foreach ($ruta in @($Instance, (Join-Path $Raiz '.env'))) { if (Test-Path $ruta) { Remove-Item $ruta -Recurse -Force } }
Write-Host "`nDatos borrados. Puedes eliminar la carpeta $Raiz." -ForegroundColor Cyan
