<# Muestra el estado de la instalación (versión, base de datos, respaldos, disco, servidor). #>
. "$PSScriptRoot\comun.ps1"
Ejecutar-Flask @('rv', 'diagnostico')
$procesos = @(Procesos-Servidor)
Write-Host ("Servidor         " + $(if ($procesos.Count) { "en ejecución (PID $($procesos.ProcessId -join ', '))" } else { 'DETENIDO' }))
