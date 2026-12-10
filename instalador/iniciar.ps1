<# Inicia (o reinicia) el servidor de Agroservicio Ruta Verde en segundo plano. #>
. "$PSScriptRoot\comun.ps1"
Detener-Servidor | Out-Null
Iniciar-Servidor
$puerto = (Leer-Env)['RUTAVERDE_PORT']; if (-not $puerto) { $puerto = 5000 }
if (Esperar-Servidor ([int]$puerto)) { Write-Host "Servidor activo en http://localhost:$puerto" }
else { Write-Host "El servidor no respondió. Revisa $Raiz\instance\logs\servidor.log" -ForegroundColor Yellow }
