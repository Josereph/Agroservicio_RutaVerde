<# Detiene el servidor de Agroservicio Ruta Verde de esta instalación. #>
. "$PSScriptRoot\comun.ps1"
$n = Detener-Servidor
if ($n) { Write-Host "Servidor detenido ($n proceso(s))." } else { Write-Host 'El servidor no estaba en ejecución.' }
