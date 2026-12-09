# Piloto en el agro propio (H5)

Guía para poner el sistema a vender en la casa matriz: 1 sucursal, 3 computadoras, impresora térmica de
tickets e impresora carta. Mientras dure el piloto, la facturación legal (DTE) sigue saliendo del proveedor
actual. Los tickets del sistema son comprobantes internos (hito H8).

## 1. Servidor (una de las 3 PC)

Elegir la PC que más tiempo pasa encendida; las otras dos solo usan el navegador.

1. Instalar siguiendo [DEPLOYMENT.md](DEPLOYMENT.md) §«Instalación en el agroservicio», con
   `RUTAVERDE_HOST=0.0.0.0`, el puerto 5000 abierto **solo en red privada** y el inicio automático configurado.
2. Fijar la IP de esa PC en el router (p. ej. `192.168.1.10`). Las otras PC entran a `http://192.168.1.10:5000`.
3. El piloto corre en la rama `ERP_Desarrollo` hasta que se decida fusionarla. Si ya existía una base de datos,
   **primero** `flask rv respaldo` y luego `flask rv inicializar`. Este comando aplica las migraciones H1–H4 y
   crea la empresa, la «Caja 1» y el rol Cajero.

## 2. Configuración inicial (como administrador)

| Dónde | Qué |
|---|---|
| Administración → Empresa y cajas | Nombre comercial, razón social, NIT, NRC, dirección y teléfono (salen en el ticket). En la sucursal, **municipio y dirección**: son el punto de salida de las entregas. Una caja por cada PC que cobre, con prefijo propio (`C1`, `C2`…). |
| Administración → Configuración | «Mensaje al pie del ticket». Respaldo automático activado. |
| Administración → Usuarios y roles | Una cuenta por persona, nunca compartida. Rol **Cajero** para quien cobra y **Supervisor** para el encargado: anula ventas, aplica descuentos, ve costos y ganancias y cierra turnos ajenos. |

## 3. Catálogo e inventario inicial

1. Productos → **Importar desde Excel** → *Descargar plantilla*.
2. Llenar una fila por presentación: saco, libra, litro… Las columnas se explican en la misma pantalla.
   - Precio de venta **con IVA**.
   - Existencia y costo **en esa presentación**, con el costo **sin IVA**.
3. Guardar como CSV, subir y usar **Revisar sin guardar** hasta que no haya errores. Después, **Importar**.
4. Contar físicamente antes de abrir la primera caja. Si después aparece una diferencia, se corrige con
   Existencias → producto → *Ajuste por conteo*. No se vuelve a hacer el inventario inicial.
5. Más adelante, la misma importación sirve para **cambiar precios en lote**.

## 4. Impresora térmica de 80 mm

1. Instalar el controlador del fabricante en la PC de la caja y probar una página desde Windows.
2. En Windows, papel de **80 mm**, ancho imprimible de 72 mm.
3. Primera impresión desde el punto de venta (Chrome o Edge):
   - elegir la impresora térmica;
   - márgenes **Ninguno**;
   - quitar «Encabezados y pies de página».

   El navegador recuerda esos ajustes.
4. Opcional, para imprimir **sin el cuadro de diálogo**, usar un acceso directo:
   `chrome.exe --kiosk-printing --app=http://192.168.1.10:5000/pos/`
   Con esa opción todo va a la impresora predeterminada. Úsela solo en la PC que imprime solo tickets.
5. En el punto de venta, el selector «Imprimir» (Ticket 80 mm / Hoja carta / No imprimir) queda recordado en
   cada PC.

## 5. El día de trabajo

| Momento | Quién | Dónde |
|---|---|---|
| Apertura | Cajero | Caja → elegir caja, contar el fondo → **Abrir turno** |
| Venta | Cajero | Punto de venta: escanear o buscar (F2), cantidades, efectivo recibido → **Cobrar (F9)** |
| Retiro a bóveda o depósito | Cajero | Caja → Movimiento de efectivo → Retiro, con motivo |
| Entrega a domicilio | Cajero | Tras cobrar, **Programar entrega** (o desde la venta): quién recibe, dirección, fecha. La logística asigna vehículo y conductor; se sigue en Comercial → Entregas |
| Error en una venta | Supervisor | Ventas → la venta → **Anular** con motivo (solo con el turno abierto) |
| Cierre | Cajero | Caja → Cerrar turno → contar billetes y monedas → explicar cualquier diferencia → imprimir el corte |
| Revisión | Dueño | Panel (vendido, ganancia, lo más vendido); Ventas → *Por producto*; Existencias → bajo mínimo |

## 6. Respaldos

- El sistema hace una copia diaria automática (la primera vez que alguien abre el panel cada día) y conserva
  30 copias en `instance/respaldos`.
- **Al cerrar el día**, copiar el respaldo más reciente a una memoria USB o a una carpeta en la nube. Una copia
  dentro de la misma PC no protege de un daño del disco.
- Antes de cualquier actualización del sistema: `flask rv respaldo`.

## 7. Qué anotar durante el piloto

Para ajustar el sistema hace falta lo que se observa en el uso real. Conviene anotar cada caso con fecha y
hora:

- Lo que tarda o estorba al vender: pasos de más, teclas, búsquedas que no encuentran.
- Productos que se venden de forma no prevista, por ejemplo por fracción, por mezcla o por bolsas armadas.
- Diferencias de caja o de inventario y su causa.
- Problemas al imprimir.
- Lo que hoy se resuelve fuera del sistema (papel, cuaderno, WhatsApp).

Criterio de salida del piloto (ROADMAP H5): **semanas de operación diaria sin pérdida de datos**, con las
cajas cuadradas y las existencias coincidiendo con el conteo físico.
