# Instalación en Windows

Esta guía es para quien instala y mantiene el sistema en un agroservicio cliente. El uso diario está en
[MANUAL.md](MANUAL.md).

Las instalaciones manuales y de desarrollo, la configuración avanzada (variables de entorno, PostgreSQL,
HTTPS) y la restauración de respaldos están en [DEPLOYMENT.md](DEPLOYMENT.md).

## 1. Cómo se organiza

- **Una PC hace de servidor.** Elija la que más tiempo pasa encendida. Las demás computadoras, tabletas o
  teléfonos de la red local solo abren el navegador.
- Requisitos del servidor:
  - Windows 10 u 11 de 64 bits;
  - 4 GB de RAM;
  - 2 GB libres en disco;
  - Python 3.12 o superior. Si falta, el instalador lo instala con `winget`, siempre que haya internet.
- Todo queda en la carpeta de instalación, por ejemplo `C:\RutaVerde`:

  | Carpeta / archivo | Contenido | ¿Se pierde al actualizar? |
  |---|---|---|
  | `instance\` | Base de datos, respaldos (`backups\`), documentos subidos, registros (`logs\`), clave secreta | **Nunca** |
  | `.env` | Puerto y modo de red | No |
  | `.venv\` | Python del sistema y sus dependencias | Se actualiza |
  | `app\`, `migrations\`, `instalador\`, `docs\` | Programa | Se reemplaza |

## 2. Preparar el paquete (en la PC de desarrollo)

```powershell
.venv\Scripts\python.exe scripts\empaquetar.py                  # dist\AgroservicioRutaVerde-<versión>.zip
.venv\Scripts\python.exe scripts\empaquetar.py --con-paquetes   # ...-sin-internet.zip (incluye dependencias)
```

- El zip contiene una carpeta `RutaVerde` con el programa, el instalador y la documentación.
- **Nunca** incluye datos (`instance\`), secretos (`.env`), entornos ni pruebas.
- Junto al zip queda un archivo `.sha256` con su huella, para comprobar que llegó íntegro:
  `Get-FileHash AgroservicioRutaVerde-1.0.0.zip`.
- Use `--con-paquetes` cuando el cliente no tenga internet o tenga una conexión mala. El paquete incluye las
  dependencias para Python 3.12, 3.13 y 3.14 en 64 bits. Python mismo sí debe estar instalado.

## 3. Instalar

1. Copie el zip a la PC servidor y descomprímalo en `C:\` (queda `C:\RutaVerde`). Evite rutas con acentos o
   dentro de OneDrive.
2. Doble clic en **`INSTALAR.bat`** y acepte el permiso de administrador.
   - Si Windows muestra «Windows protegió su PC», elija *Más información* → *Ejecutar de todas formas*. El
     aviso sale porque el archivo viene de un zip.
   - Si no se acepta el permiso, la instalación sigue igual, pero sin abrir el firewall: las otras PC no
     entrarán hasta repetirla aceptando el permiso.
   - Instale con la **cuenta de Windows de quien usa esa PC**. Los accesos y el arranque automático se crean
     para el usuario que instala.
3. El instalador:
   - busca Python;
   - crea el entorno e instala las dependencias;
   - crea `.env` y la base de datos con todas las migraciones;
   - abre el puerto en el firewall solo para redes **privadas**;
   - configura el arranque automático al iniciar sesión;
   - crea dos accesos en el escritorio: «Ruta Verde» y «Ruta Verde - Punto de venta»;
   - inicia el servidor.
4. Se abre el navegador en la **instalación inicial**: nombre de la empresa y usuario administrador.
5. Continúe con la puesta en marcha del [MANUAL.md](MANUAL.md) §3.

Opciones (ejecutando el script directamente:
`powershell -ExecutionPolicy Bypass -File instalador\instalar.ps1 -Puerto 8080`):

| Opción | Uso |
|---|---|
| `-Puerto 8080` | Otro puerto (por defecto 5000) |
| `-SoloEstaPC` | Sin acceso desde otras computadoras (escucha en 127.0.0.1) |
| `-SinArranqueAutomatico` | No iniciar el servidor al iniciar sesión |
| `-SinAccesos` | No crear accesos en el escritorio |
| `-NoIniciar` | Instalar sin iniciar el servidor |

`INSTALAR.bat` se puede **volver a ejecutar** sin perder nada, por ejemplo si la primera vez no se aceptó el
permiso de administrador y el firewall quedó cerrado.

### Las otras computadoras

1. **Fije la IP de la PC servidor en el router** (reserva DHCP), por ejemplo `192.168.1.10`. Si la IP cambia,
   las demás PC dejan de encontrar el sistema.
2. En cada PC abra `http://192.168.1.10:5000`. Al terminar, el instalador muestra las direcciones.
3. Cree en esas PC un acceso directo con
   `"C:\Program Files\Google\Chrome\Application\chrome.exe" --app=http://192.168.1.10:5000/pos/`.
4. La red de Windows del servidor debe ser de tipo **Privada**: Configuración → Red → propiedades de la
   conexión.
5. Para la impresora térmica, siga [PILOTO.md](PILOTO.md) §4.

## 4. Operación del servidor

Ejecute los scripts desde `C:\RutaVerde` con `powershell -ExecutionPolicy Bypass -File instalador\<script>`:

| Script | Qué hace |
|---|---|
| `iniciar.ps1` | Inicia o reinicia el servidor (en segundo plano, sin ventana) |
| `detener.ps1` | Detiene el servidor |
| `diagnostico.ps1` | Versión, base de datos, esquema, integridad, último respaldo, espacio libre, puerto y si el servidor está en ejecución |

El servidor escribe su registro en `instance\logs\servidor.log` y los errores de la aplicación en
`instance\logs\`.

## 5. Actualizar a una versión nueva

1. Descomprima el zip nuevo en **otra** carpeta, por ejemplo `C:\Temp\RutaVerde-1.1.0`.
2. Ejecute desde esa carpeta, como administrador:
   ```powershell
   cd C:\Temp\RutaVerde-1.1.0
   powershell -ExecutionPolicy Bypass -File instalador\actualizar.ps1 -Instalacion C:\RutaVerde
   ```
3. El script:
   - detiene el servidor;
   - hace un **respaldo completo** con la versión instalada;
   - reemplaza el programa;
   - instala las dependencias;
   - aplica las migraciones;
   - reinicia el servidor.

   No toca `instance\`, `.env` ni `.venv\`.
4. Compruebe con `instalador\diagnostico.ps1` que el esquema dice **(al día)** y que la versión es la nueva.

Hágalo fuera del horario de venta, con todas las cajas cerradas. Si algo falla después del respaldo, restaure
ese respaldo ([DEPLOYMENT.md](DEPLOYMENT.md) §Respaldo y restauración).

## 6. Desinstalar

Doble clic en **`DESINSTALAR.bat`**. Acepte el permiso de administrador para que también se quite la regla del
firewall.

> **Durante las pruebas técnicas solo está disponible la opción 1.** «Borrar todo» está desactivado con
> `$PermitirBorrarTodo = $false` en `instalador/desinstalar.ps1`; se reactivará para producción.
> `DESINSTALAR.bat` nunca actúa en la carpeta del código fuente (con `.git`).

Opciones:

1. **Conservar los datos (recomendado).**
   - Detiene el servidor.
   - Quita el arranque automático, los accesos, la regla del firewall y el entorno de Python.
   - `instance\` queda intacta: para volver a usar el sistema, `INSTALAR.bat` y todo sigue como estaba.
2. **Borrar todo.**
   - Pide escribir `BORRAR`.
   - Antes de borrar, deja en el **escritorio** un respaldo final (`respaldo_<fecha>_manual.zip`) con la base y
     los documentos. Si el respaldo no se puede crear, no borra nada.
   - Después elimina la carpeta completa.
   - Para recuperar esos datos en otra instalación: copie el zip a `instance\backups\` y restáurelo en
     Administración → Respaldos.

## 7. Respaldos fuera del equipo

- La copia diaria automática queda en `instance\backups\` y se conservan 30.
- Esa carpeta **no protege** si el disco se daña o la PC se pierde. Acuerde con el cliente una de estas
  opciones:
  - copiar cada día el respaldo más reciente a una memoria USB;
  - sincronizar `instance\backups\` con una carpeta en la nube (OneDrive, Google Drive). Sincronice **solo**
    esa carpeta, nunca `instance\` completa: la base de datos en uso no debe sincronizarse.

## 8. Problemas frecuentes

| Síntoma | Causa probable | Solución |
|---|---|---|
| `No se puede cargar ... porque la ejecución de scripts está deshabilitada` | Política de PowerShell | Use `INSTALAR.bat`, o `powershell -ExecutionPolicy Bypass -File ...` |
| La ventana de `INSTALAR.bat` se cierra sola | Se abrió otra ventana como administrador | La instalación sigue en esa otra ventana; espere a que diga «Instalación terminada» |
| «No se encontró Python 3.12 o superior» | Sin Python y sin internet o sin winget | Instale Python desde python.org (marque *Add to PATH*) y repita |
| Falla la instalación de dependencias | Sin internet | Use el paquete `-sin-internet` |
| Las otras PC no entran después de instalar sin permiso | Firewall cerrado | `INSTALAR.bat` de nuevo, aceptando el permiso |
| Las otras PC no entran | Firewall cerrado, red pública o IP cambiada | Repita el instalador como administrador; ponga la red como Privada; fije la IP |
| `diagnostico` dice **PENDIENTE** en el esquema | Actualización a medias | `instalador\actualizar.ps1` otra vez, o en la carpeta: `.venv\Scripts\python.exe -m flask --app run rv inicializar` |
| El servidor no arranca | Puerto ocupado u otro error | Revise `instance\logs\servidor.log`; pruebe otro puerto con `instalar.ps1 -Puerto 5001` |
| «Poco espacio» en el diagnóstico | Disco casi lleno | Libere espacio. Los respaldos antiguos se depuran solos (quedan 30) |

Para pedir soporte, envíe la salida de `instalador\diagnostico.ps1` y el final de
`instance\logs\servidor.log`. **Nunca** envíe la carpeta `instance\` completa ni el archivo `.env`.
