<#
.SYNOPSIS
  Instala Agroservicio Ruta Verde en esta PC (servidor de la red local).

.DESCRIPTION
  Se ejecuta desde la carpeta donde se descomprimió el paquete; esa carpeta queda como
  instalación (recomendado: C:\RutaVerde). Es seguro repetirlo: no borra datos.

  1. Comprueba Python 3.12 o superior (si falta, lo instala con winget).
  2. Crea el entorno (.venv) e instala las dependencias (sin internet si existe la carpeta «paquetes»).
  3. Crea .env con el puerto y el acceso desde la red.
  4. Prepara la base de datos (migraciones y catálogos).
  5. Abre el puerto en el Firewall de Windows solo para redes privadas (requiere administrador).
  6. Arranque automático del servidor al iniciar sesión y accesos directos en el escritorio.
  7. Inicia el servidor y abre la instalación inicial (empresa y administrador).

  Lo normal es ejecutarlo con doble clic en INSTALAR.bat (pide permiso de administrador).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File instalador\instalar.ps1
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File instalador\instalar.ps1 -Puerto 8080 -SoloEstaPC
#>
param(
    [int] $Puerto = 5000,
    [switch] $SoloEstaPC,          # escucha solo en 127.0.0.1 (sin acceso desde otras PC)
    [switch] $SinArranqueAutomatico,
    [switch] $SinAccesos,
    [switch] $NoIniciar
)
. "$PSScriptRoot\comun.ps1"

Write-Host "Instalación de $Nombre en $Raiz" -ForegroundColor Cyan
# Archivos descargados de internet: Windows los marca y PowerShell podría negarse a cargarlos.
Get-ChildItem $Raiz -Recurse -File -Include *.ps1, *.bat | Unblock-File -ErrorAction SilentlyContinue
if ($Raiz -match '\s') { Escribir-Aviso 'La ruta tiene espacios; funciona, pero se recomienda C:\RutaVerde.' }

# 1. Python ------------------------------------------------------------------
Escribir-Paso 'Comprobando Python'
function Buscar-Python {
    foreach ($candidato in @(@{Exe = 'py'; Args = @('-3')}, @{Exe = 'python'; Args = @()})) {
        if (-not (Get-Command $candidato.Exe -ErrorAction SilentlyContinue)) { continue }
        try {
            $version = & $candidato.Exe @($candidato.Args) -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
            if ($LASTEXITCODE -eq 0 -and [version]$version -ge [version]'3.12') { return $candidato }
        } catch { }
    }
    return $null
}
$python = Buscar-Python
if (-not $python) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Escribir-Aviso 'Python 3.12+ no está instalado: se instalará con winget.'
        winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements
        $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
        $python = Buscar-Python
    }
    if (-not $python) {
        throw 'Instala Python 3.12 o superior desde https://www.python.org (marca «Add python.exe to PATH») y vuelve a ejecutar.'
    }
}
Write-Host "    Python: $(& $python.Exe @($python.Args) --version)"

# 2. Entorno y dependencias ----------------------------------------------------
Escribir-Paso 'Preparando el entorno de Python'
if (-not (Test-Path $PythonVenv)) {
    & $python.Exe @($python.Args) -m venv (Join-Path $Raiz '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'No se pudo crear el entorno .venv' }
}
$paquetes = Join-Path $Raiz 'paquetes'
$requisitos = Join-Path $Raiz 'requirements.txt'
if (Test-Path $paquetes) {
    & $PythonVenv -m pip install --no-index --find-links $paquetes -r $requisitos --disable-pip-version-check
} else {
    & $PythonVenv -m pip install -r $requisitos --disable-pip-version-check
}
if ($LASTEXITCODE -ne 0) { throw 'No se pudieron instalar las dependencias (¿hay internet?).' }

# Marca de instalación: DESINSTALAR.bat solo borra carpetas que la tienen (nunca el código fuente).
if (-not (Test-Path (Join-Path $Raiz '.git'))) {
    "Instalado el $(Get-Date -Format 'yyyy-MM-dd HH:mm') por instalador{B}instalar.ps1" |
        Set-Content -Path (Join-Path $Raiz '.instalacion') -Encoding ASCII
}

# 3. Configuración ------------------------------------------------------------
Escribir-Paso 'Configuración (.env)'
$envRuta = Join-Path $Raiz '.env'
if (Test-Path $envRuta) {
    Write-Host '    .env ya existe: se conserva.'
    $config = Leer-Env
    if ($config['RUTAVERDE_PORT']) { $Puerto = [int]$config['RUTAVERDE_PORT'] }
} else {
    $hostRed = if ($SoloEstaPC) { '127.0.0.1' } else { '0.0.0.0' }
    @("RUTAVERDE_ENV=produccion", "RUTAVERDE_HOST=$hostRed", "RUTAVERDE_PORT=$Puerto") |
        Set-Content -Path $envRuta -Encoding ASCII
    Write-Host "    Puerto $Puerto, acceso desde $(if ($SoloEstaPC) { 'esta PC' } else { 'la red local' })."
}

# 4. Base de datos -------------------------------------------------------------
Escribir-Paso 'Preparando la base de datos'
$servidorPrevio = Detener-Servidor
if ($servidorPrevio) { Write-Host '    Servidor anterior detenido.' }
Ejecutar-Flask @('rv', 'inicializar')

# 5. Firewall ----------------------------------------------------------------------
if (-not $SoloEstaPC) {
    Escribir-Paso 'Firewall de Windows (solo redes privadas)'
    if (Es-Administrador) {
        Get-NetFirewallRule -DisplayName $ReglaFirewall -ErrorAction SilentlyContinue | Remove-NetFirewallRule
        New-NetFirewallRule -DisplayName $ReglaFirewall -Direction Inbound -Protocol TCP -LocalPort $Puerto `
            -Profile Private -Action Allow | Out-Null
        Write-Host "    Puerto $Puerto abierto para la red privada."
    } else {
        Escribir-Aviso 'Sin permisos de administrador: el puerto no se abrió. Para que las otras PC entren,'
        Escribir-Aviso 'vuelve a ejecutar este instalador «como administrador» (no se pierde nada).'
    }
}

# 6. Arranque automático y accesos ---------------------------------------------------
if (-not $SinArranqueAutomatico) {
    Escribir-Paso 'Arranque automático del servidor al iniciar sesión'
    Crear-Acceso $AccesoInicio $PythonwVenv 'run.py'
}
$url = "http://localhost:$Puerto"
if (-not $SinAccesos) {
    Escribir-Paso 'Accesos directos en el escritorio'
    $navegador = Navegador
    if ($navegador) {
        Crear-Acceso (Join-Path $Escritorio "$Nombre.lnk") $navegador "--app=$url/" $navegador
        Crear-Acceso (Join-Path $Escritorio "$Nombre - Punto de venta.lnk") $navegador "--app=$url/pos/" $navegador
    } else {
        Escribir-Aviso 'No se encontró Chrome ni Edge: abre el sistema escribiendo la dirección en el navegador.'
    }
}

# 7. Inicio ------------------------------------------------------------------------
if (-not $NoIniciar) {
    Escribir-Paso 'Iniciando el servidor'
    Iniciar-Servidor
    if (Esperar-Servidor $Puerto) {
        Write-Host "    Servidor activo en $url"
        Start-Process "$url/"
    } else {
        Escribir-Aviso "El servidor no respondió. Revisa $Raiz\instance\logs\servidor.log"
    }
}

Write-Host "`nInstalación terminada." -ForegroundColor Cyan
Write-Host "  En esta PC:      $url"
if (-not $SoloEstaPC) {
    foreach ($ip in Direcciones-Red) { Write-Host "  En las otras PC: http://${ip}:$Puerto" }
    Write-Host '  (Conviene fijar la IP de esta PC en el router.)'
}
Write-Host '  La primera vez se registra la empresa y el usuario administrador.'
Write-Host "  Diagnóstico:     instalador\diagnostico.ps1"
