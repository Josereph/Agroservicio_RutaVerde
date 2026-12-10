# Manual de uso — Agroservicio Ruta Verde

Para las personas que usan el sistema cada día: **cajeros**, **supervisores** y **administradores**. Cómo
instalarlo está en [INSTALACION.md](INSTALACION.md).

El sistema se abre en el navegador (Chrome o Edge) con el acceso directo del escritorio, o escribiendo la
dirección que dio el instalador, por ejemplo `http://192.168.1.10:5000`. Cada persona entra con **su propio
usuario**: todo lo que se hace queda registrado a su nombre.

## 1. Quién puede hacer qué

El menú de la izquierda muestra solo lo que el rol de cada usuario permite.

| Rol | Para quién | Puede |
|---|---|---|
| **Cajero** | Quien vende y cobra | Abrir y cerrar **su** turno, vender, registrar devoluciones, programar entregas, consultar productos, existencias y clientes |
| **Supervisor** | Encargado de tienda | Todo lo del cajero, más: descuentos, condiciones y precios especiales de clientes, anular ventas y compras, ver costos y ganancias, comprar, ajustar inventario, cerrar turnos ajenos, reportes |
| **Administrador** | Dueño o responsable del sistema | Todo, más: usuarios y roles, datos de la empresa y cajas, configuración, respaldos y auditoría |
| **Operador logístico** | Logística propia | Servicios de transporte, entregas, vehículos, conductores, incidencias |
| **Consulta** | Contador, socio | Solo ver |

Los roles se pueden ajustar en Administración → Usuarios y roles.

## 2. Primer ingreso

- La primera vez que se abre el sistema recién instalado pide el **nombre de la empresa** y crea el **usuario
  administrador**. Guarde esa contraseña en un lugar seguro.
- Cuando el administrador crea un usuario, a esa persona se le pide **cambiar la contraseña** al entrar por
  primera vez.
- Después de varios intentos fallidos la cuenta se bloquea unos minutos.
- Para salir: menú del usuario (arriba a la derecha) → **Cerrar sesión**. Ahí también aparece la **versión**
  del sistema, que conviene dar cuando se pide soporte.

## 3. Puesta en marcha (administrador)

Se hace una sola vez, en este orden:

1. **Administración → Empresa y cajas**
   - Nombre comercial, razón social, NIT, NRC, dirección y teléfono. Salen en el ticket.
   - En la sucursal, el municipio y la dirección: desde ahí salen las entregas.
   - Una **caja** por cada computadora que cobre, con un prefijo propio (`C1`, `C2`…).
2. **Administración → Configuración**
   - Mensaje al pie del ticket.
   - Respaldo automático activado.
3. **Administración → Usuarios y roles**: una cuenta por persona, nunca compartida.
4. **Productos → Importar desde Excel**: el catálogo, los precios y el inventario inicial (ver §8).
5. **Clientes → Importar desde Excel**: los clientes habituales (ver §10). Es opcional.

## 4. Caja: abrir y cerrar el turno (cajero)

Sin un turno abierto no se puede vender.

**Abrir**
1. Ir a **Caja**, elegir la caja de esta computadora.
2. Contar el **fondo inicial** (el sencillo con que se empieza) y escribirlo.
3. Pulsar **Abrir turno**.

**Durante el día**
- **Retiro**: para mandar efectivo a la bóveda o al banco. Caja → Movimiento de efectivo → *Retiro*, con el
  motivo.
- **Ingreso**: para agregar sencillo. Caja → Movimiento de efectivo → *Ingreso*.

**Cerrar**
1. Caja → **Cerrar turno**.
2. Contar billetes y monedas y escribir el total contado.
3. El sistema compara lo contado con lo esperado: fondo + ventas en efectivo + ingresos − retiros.
4. Si hay diferencia, escriba la explicación.
5. Confirme e **imprima el corte**.

Un supervisor puede ver todos los turnos en Caja → *Turnos* y cerrar el de otro cajero (por ejemplo, si se
fue sin cerrar).

## 5. Vender (cajero)

Abra **Punto de venta** (o el acceso directo «Punto de venta» del escritorio).

1. **Buscar** el producto: escanee el código de barras o escriba parte del nombre o del código (**F2** pone el
   cursor en la búsqueda). Elija la presentación: saco, libra, litro…
2. Ajuste la **cantidad** de cada línea. Se aceptan fracciones, por ejemplo 2.5 libras.
3. Si la venta es a un cliente registrado, búsquelo por nombre, documento o teléfono en **Cliente** y elíjalo:
   los precios se recalculan con sus condiciones (ver «Precios por cliente» en la sección 8). Si no, queda como
   «Consumidor final» o se escribe un nombre libre.
4. Escriba el **efectivo recibido**. El sistema calcula el cambio. También se puede pagar con **tarjeta** o
   **transferencia**, o combinar formas de pago. **No hay ventas al crédito.**
5. Pulse **Cobrar (F9)**. Se imprime el comprobante según el selector «Imprimir»: Ticket 80 mm, Hoja carta o
   No imprimir. Cada computadora recuerda su elección.

Puntos a tener en cuenta:
- Los precios **incluyen IVA**.
- El sistema no deja vender más de lo que hay en existencia, ni producto vencido.
- Si se cae la luz o se cierra el navegador a media venta, el carrito se recupera al volver a abrir el punto
  de venta. Una venta nunca se cobra dos veces, aunque se pulse *Cobrar* repetidamente.
- Junto al precio de cada línea se ve la tarifa aplicada (**Mayoreo** o **Especial**) y, si el cliente tiene
  descuento, cuánto se le rebaja.
- **Descuentos manuales**: solo un usuario con permiso (supervisor) puede aplicarlos. El descuento del cliente se
  aplica solo y no necesita permiso.
- Lo que imprime el sistema es un **comprobante interno**. La factura electrónica (DTE) llegará en una
  versión posterior; mientras tanto se emite con el proveedor actual.

## 6. Ventas, anulaciones y devoluciones

- **Ventas** lista todas las ventas con filtros. En cada una se puede ver el detalle, reimprimir el ticket o
  el comprobante en hoja carta y programar una entrega.
- **Anular** una venta (por un error al cobrar o una devolución inmediata):
  - abra la venta → **Anular**, con el motivo;
  - solo se puede mientras el turno de esa venta siga abierto;
  - la mercadería vuelve a la existencia y el dinero sale del esperado de la caja;
  - si la venta tenía una entrega programada que aún no sale, la entrega se cancela; si ya salió o se
    entregó, la venta no se puede anular.
- **Devolución** (el cliente regresa mercadería, el mismo día o después). La puede registrar el vendedor o el
  administrador, **haya o no caja abierta**:
  1. Abra la venta (Ventas → buscar por número o cliente) → **Registrar devolución**.
  2. Escriba cuánto devuelve de cada producto. Puede ser una parte, por ejemplo 1 de 3 sacos.
  3. Marque **Dañado** si el producto no se puede volver a vender: no regresa a la existencia.
  4. Elija cómo se reintegra el dinero: efectivo, reverso a tarjeta o transferencia. Escriba el motivo.
  5. Imprima el comprobante y pida la firma del cliente.

  Se reintegra la parte proporcional de lo que se cobró en cada línea, con sus descuentos. Si el efectivo se
  entrega con su turno abierto, sale de su caja y aparece en el arqueo; si no tiene caja abierta, se registra
  como entregado fuera de caja. Una venta con devoluciones ya no se puede anular. Todas las devoluciones están
  en Ventas → **Devoluciones**, y los reportes de ventas ya las descuentan.
- **Ventas → Por producto** (requiere ver reportes y compras): cuánto se vendió de cada producto, el costo, la
  ganancia y el margen de un período. Se puede descargar a Excel (CSV).

## 7. Entregas a domicilio

1. Después de cobrar (o desde el detalle de la venta), pulse **Programar entrega**.
2. Indique quién recibe, el teléfono, la dirección o ubicación y la fecha y hora.
3. El sistema calcula el peso de la carga a partir de lo vendido.
4. La entrega aparece en **Comercial → Entregas** y en el panel. Logística le asigna vehículo y conductor desde
   el servicio de transporte correspondiente y registra la entrega con evidencias.

## 8. Productos y precios

- **Productos** es el catálogo. Cada producto tiene una **unidad base** (libra, litro, unidad…) y una o varias
  **presentaciones** con su factor y su precio. Por ejemplo, para la urea: *Saco 100 lb* con factor 100 y
  *Libra* con factor 1.
- Las existencias se llevan siempre en la unidad base. Vender un saco descuenta 100 libras.
- **Importar desde Excel** (Productos → Importar desde Excel):
  1. Descargue la plantilla y llene una fila por presentación.
  2. Escriba el precio **con IVA**. La existencia y el costo (**sin IVA**) van en esa presentación.
  3. Guarde el archivo como **CSV** (Excel: *Archivo → Guardar como → CSV UTF-8* o *CSV delimitado por comas*).
  4. Súbalo y pulse **Revisar sin guardar**. El sistema muestra los errores por número de fila; corríjalos
     hasta que no haya ninguno.
  5. Pulse **Importar**. Si hay un solo error no se guarda nada.

  La misma pantalla sirve después para **cambiar precios en lote** o agregar productos. Las columnas opcionales
  `precio_mayoreo` y `mayoreo_desde` cargan el precio mayorista; si se dejan vacías, se conserva el que ya tenía
  la presentación.

**Precios por cliente**

El sistema elige el precio de cada línea en este orden:

1. **Precio especial**: el pactado con ese cliente para esa presentación. Se cobra tal cual, sin otros
   descuentos del cliente.
2. **Precio mayorista**: cada presentación puede tener un precio mayorista (menor que el normal) y, si se quiere,
   una cantidad mínima («desde»). Lo paga el **cliente mayorista** siempre, y cualquier cliente cuando compra al
   menos esa cantidad en la línea.
3. **Precio normal** de la presentación.

Sobre el mayorista y el normal se aplica el **descuento general del cliente** (porcentaje).

- El precio mayorista se define al editar la presentación (Productos → el producto → presentación).
- «Mayorista» y el descuento general se marcan en la ficha del cliente (Editar → *Condiciones comerciales*).
- Los precios especiales se agregan o quitan en la ficha del cliente, tarjeta **Condiciones comerciales**.
- Cambiar condiciones y precios especiales requiere el permiso «Asignar a clientes precios especiales, descuento y condición de mayorista»
  (administrador y supervisor). Todo cambio queda en la auditoría.

## 9. Existencias y compras

**Existencias**
- Muestra lo que hay de cada producto, con alertas de bajo mínimo.
- **Vencimientos** lista los lotes por vencer. Al vender, el sistema descuenta primero el lote que vence
  antes.
- El detalle de un producto muestra su historial de movimientos.
- **Ajuste por conteo** (supervisor): cuando el conteo físico no coincide, escriba la cantidad real y el
  motivo. Queda registrado quién lo hizo y cuándo.

**Conteo físico** (Existencias → Conteos físicos)
1. **Nuevo conteo**: elija la bodega y, si quiere contar por partes, una categoría. El sistema guarda lo que tiene
   registrado en ese momento. Solo puede haber un conteo en curso por bodega.
2. Imprima la **hoja de conteo**. No muestra lo que dice el sistema, para no influir en quien cuenta.
3. Escriba lo contado y pulse **Guardar lo contado**; puede seguir otro día. La pantalla muestra la diferencia de
   cada línea y su valor al costo.
4. Pulse **Aplicar ajustes**. Si faltan líneas por contar, marque «Lo que no se contó queda como está».

Se puede seguir vendiendo mientras se cuenta: al aplicar, el sistema suma la **diferencia** entre lo contado y lo
que había al iniciar, sin borrar lo vendido o comprado entretanto. Un conteo que no se va a usar se cancela con
motivo y el inventario no cambia.

**Compras** (supervisor)
- **Proveedores**: datos de cada proveedor y sus compras.
- **Nueva compra**:
  1. Elija el proveedor y escriba el número de su documento.
  2. Agregue los productos con su cantidad y su costo **sin IVA**. Si traen lote y vencimiento, regístrelos.
  3. Al guardar, la mercadería entra a la existencia y se recalcula el **costo promedio ponderado** del
     producto.
- Una compra registrada por error se **anula** con motivo. Solo se puede si la mercadería de esa compra
  (el mismo lote) sigue en existencia.

## 10. Clientes

- No hace falta registrar a quien compra de contado. Sí conviene registrar a los clientes frecuentes, a las
  empresas que piden comprobante a su nombre y a quien recibe entregas.
- **Clientes → Importar desde Excel**:
  1. Descargue la plantilla. Solo la columna **nombre** es obligatoria. Las demás son tipo
     (`particular`/`empresa`), documento (DUI o NIT), NRC, contacto, teléfono, correo, dirección, municipio,
     departamento y notas.
  2. Los encabezados se reconocen aunque estén escritos de otra forma («Razón social», «DUI/NIT», «Celular»,
     «E-mail»…).
  3. El municipio se busca sin importar tildes ni mayúsculas. Si el nombre existe en dos departamentos, llene
     también la columna departamento.
  4. Revise primero y después importe. Los clientes que ya existen (mismo documento, o mismo nombre si no tienen
     documento) se omiten, así que el mismo archivo se puede subir de nuevo sin duplicar.
- Un cliente con ventas, servicios o documentos **no se elimina**: se desactiva, para conservar el historial.

## 11. Panel y reportes

- **Panel** (página de inicio):
  - lo vendido hoy, la ganancia y lo más vendido;
  - el estado del turno propio;
  - productos bajo mínimo y entregas pendientes.

  Cada quien ve solo lo que su rol permite.
- **Reportes** reúne los informes de la operación logística y sus exportaciones.

## 12. Respaldos

- El sistema hace una **copia automática diaria** y conserva las últimas 30.
- **Administración → Respaldos**:
  - crear una copia en el momento;
  - descargar una copia;
  - verificar una copia;
  - restaurar una copia. Antes de restaurar, el sistema guarda una copia del estado actual.
- **Al cerrar el día**, copie el respaldo más reciente a una memoria USB o a la nube. Una copia que solo está en
  la misma computadora no protege de un daño del disco ni de un robo.

## 13. Auditoría

**Administración → Auditoría** registra quién hizo qué y cuándo: ventas anuladas, ajustes de inventario,
cambios de precio, usuarios, respaldos y otros. Sirve para aclarar diferencias.

## 14. Problemas frecuentes

| Qué pasa | Qué hacer |
|---|---|
| «No se puede acceder a este sitio» | El servidor está apagado. En la PC servidor, cierre sesión de Windows y vuelva a entrar (arranca solo) o ejecute `instalador\iniciar.ps1`. Si sigue igual, `instalador\diagnostico.ps1` (ver [INSTALACION.md](INSTALACION.md)). |
| Las otras PC no entran pero la PC servidor sí | La PC servidor cambió de IP o el firewall bloquea el puerto. Fije la IP en el router y vuelva a ejecutar `INSTALAR.bat` aceptando el permiso de administrador. |
| «Debe abrir un turno» al vender | Caja → Abrir turno. |
| No deja anular la venta | El turno de esa venta ya se cerró, o la venta ya tiene devoluciones. Registre una **devolución** desde la venta. |
| No deja vender: «existencia insuficiente» | Revise Existencias. Si falta registrar una compra, regístrela. Si el conteo físico es distinto, haga un ajuste por conteo. |
| El ticket sale cortado o con márgenes | En el diálogo de impresión: márgenes **Ninguno**, papel 80 mm, sin encabezados ni pies de página ([PILOTO.md](PILOTO.md) §4). |
| Olvidé la contraseña | Pida al administrador que la restablezca en Usuarios y roles. |
