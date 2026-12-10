<#
.SYNOPSIS
  Quita el arranque automático, los accesos directos y la regla del Firewall.

.DESCRIPTION
  NO borra los datos: la carpeta instance\ (base de datos, respaldos y archivos) queda intacta.
  Para eliminar todo, primero copia instance\backups a un lugar seguro y luego borra la carpeta
  de la instalación manualmente.
#>
. "$PSScriptRoot\comun.ps1"
Detener-Servidor | Out-Null
foreach ($ruta in @($AccesoInicio, (Join-Path $Escritorio "$Nombre.lnk"), (Join-Path $Escritorio "$Nombre - Punto de venta.lnk"))) {
    if (Test-Path $ruta) { Remove-Item $ruta; Write-Host "Eliminado: $ruta" }
}
if (Es-Administrador) {
    Get-NetFirewallRule -DisplayName $ReglaFirewall -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    Write-Host 'Regla del Firewall eliminada.'
} else {
    Escribir-Aviso 'Ejecuta como administrador para quitar también la regla del Firewall.'
}
Write-Host "`nLos datos se conservan en $Raiz\instance" -ForegroundColor Cyan
