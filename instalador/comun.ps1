# Funciones compartidas por los scripts del instalador (se carga con «. $PSScriptRoot\comun.ps1»).
$ErrorActionPreference = 'Stop'
$Raiz = Split-Path -Parent $PSScriptRoot
$Nombre = 'Agroservicio Ruta Verde'
$PythonVenv = Join-Path $Raiz '.venv\Scripts\python.exe'
$PythonwVenv = Join-Path $Raiz '.venv\Scripts\pythonw.exe'

function Escribir-Paso($texto) { Write-Host "`n==> $texto" -ForegroundColor Green }
function Escribir-Aviso($texto) { Write-Host "    ! $texto" -ForegroundColor Yellow }

function Es-Administrador {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    return (New-Object Security.Principal.WindowsPrincipal $id).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Leer-Env {
    $valores = @{}
    $ruta = Join-Path $Raiz '.env'
    if (Test-Path $ruta) {
        foreach ($linea in Get-Content $ruta) {
            if ($linea -match '^\s*([A-Z_]+)\s*=\s*(.*)$') { $valores[$Matches[1]] = $Matches[2].Trim() }
        }
    }
    return $valores
}

function Ejecutar-Flask([string[]] $argumentos) {
    Push-Location $Raiz
    try {
        & $PythonVenv -m flask --app run @argumentos
        if ($LASTEXITCODE -ne 0) { throw "Falló: flask $($argumentos -join ' ')" }
    } finally { Pop-Location }
}

function Procesos-Servidor {
    # Procesos python/pythonw de esta instalación que ejecutan run.py.
    $patron = [regex]::Escape((Join-Path $Raiz '.venv'))
    Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
        Where-Object { $_.CommandLine -match 'run\.py' -and $_.ExecutablePath -match $patron }
}

function Detener-Servidor {
    $procesos = @(Procesos-Servidor)
    foreach ($p in $procesos) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
    if ($procesos.Count) { Start-Sleep -Seconds 2 }
    return $procesos.Count
}

function Iniciar-Servidor {
    Start-Process -FilePath $PythonwVenv -ArgumentList 'run.py' -WorkingDirectory $Raiz -WindowStyle Hidden
}

function Esperar-Servidor([int] $puerto, [int] $segundos = 40) {
    $limite = (Get-Date).AddSeconds($segundos)
    while ((Get-Date) -lt $limite) {
        try {
            $r = Invoke-WebRequest -Uri "http://127.0.0.1:$puerto/auth/login" -UseBasicParsing -TimeoutSec 3
            if ($r.StatusCode -eq 200) { return $true }
        } catch { Start-Sleep -Milliseconds 700 }
    }
    return $false
}

function Direcciones-Red {
    Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -match '^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)' } |
        Select-Object -ExpandProperty IPAddress
}

function Crear-Acceso([string] $ruta, [string] $destino, [string] $argumentos = '', [string] $icono = '') {
    $shell = New-Object -ComObject WScript.Shell
    $acceso = $shell.CreateShortcut($ruta)
    $acceso.TargetPath = $destino
    $acceso.Arguments = $argumentos
    $acceso.WorkingDirectory = $Raiz
    if ($icono) { $acceso.IconLocation = $icono }
    $acceso.Save()
}

function Navegador {
    foreach ($ruta in @("$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
                        "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
                        "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
                        "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe",
                        "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe")) {
        if ($ruta -and (Test-Path $ruta)) { return $ruta }
    }
    return $null
}

$AccesoInicio = Join-Path ([Environment]::GetFolderPath('Startup')) "$Nombre (servidor).lnk"
$Escritorio = [Environment]::GetFolderPath('Desktop')
$ReglaFirewall = $Nombre
