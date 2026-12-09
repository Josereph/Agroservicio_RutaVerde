# Flujo de datos y contratos entre dominios

## 1. Recorrido de una operación (implementado)

```
Navegador ─POST─► before_request: sesión activa · contraseña vigente
                  └► ruta (presentación)
                       1. @permiso_requerido('clientes.editar')      → 403 si no tiene permiso
                       2. CSRF + WTForms: formato y obligatorios      → 400 / formulario con errores
                       3. with unidad_de_trabajo():
                            svc_clientes.crear(datos)                 → reglas de negocio
                              ├─ valida (duplicados, estados, saldos…) → ReglaNegocioError
                              ├─ escribe en sus tablas
                              └─ auditoria.registrar(...)  ← ContextoOperacion (usuario, origen, IP)
                          commit si todo fue bien · rollback ante cualquier excepción
                       4. flash + redirect (PRG)  /  formulario con el mensaje del error
                  └► manejo centralizado: errores no capturados → rollback + respuesta uniforme
```

La misma secuencia sirve para la consola (`flask rv …`, origen «consola») y servirá para la API y la
sincronización: solo cambia la capa de presentación; el servicio y la auditoría son los mismos.

## 2. Reglas de todos los contratos

1. **Un caso de uso = una transacción.** Si cualquier dominio participante rechaza, no se guarda nada.
2. **El dominio dueño escribe sus tablas** a través de su servicio; los demás lo llaman (nunca escriben sus tablas).
3. **El coordinador** es el servicio del dominio que inicia el caso de uso; llama a los demás en el orden indicado.
4. **Llamada directa y síncrona** dentro del monolito (no hay bus de eventos). Si un dominio necesita reaccionar a
   otro que no debe conocer, el emisor registra un evento en la bandeja de salida (ver
   [OFFLINE_FIRST.md](OFFLINE_FIRST.md)) y el receptor lo procesa después. Ver
   [ADR-0003](adr/0003-comunicacion-entre-modulos.md).
5. **Nada se borra:** anulaciones y devoluciones generan registros compensatorios con motivo y usuario.
6. **Idempotencia:** las operaciones que crean documentos aceptan una clave de idempotencia generada en el
   formulario (o en el dispositivo); repetirla devuelve el documento existente en lugar de duplicarlo.
7. Cantidades y dinero con `DecimalEscalado` (exacto); fechas en hora local de El Salvador.

## 3. Contratos implementados hoy

| Caso de uso | Coordinador | Participantes | Garantías |
|---|---|---|---|
| Completar mantenimiento | `mantenimiento.completar` | `inventario` (consumo ya registrado), `finanzas.registrar_gasto` | El gasto se registra una sola vez, ligado al mantenimiento; no se anula manualmente |
| Agregar repuesto a mantenimiento | `mantenimiento.agregar_repuesto` | `inventario.registrar_movimiento` (salida) | Sin existencias negativas; kardex con saldo |
| Registrar cobro de servicio | `finanzas.registrar_cobro` | `servicios` (lectura de saldo) | No supera el saldo; servicio cancelado no cobra |
| Incidencia que afecta un servicio | `incidencias.crear` | `servicios` (marca «con incidencia») | Cierre exige evidencia según tipo |

## 4. Contratos definidos para fases posteriores (no implementados)

Se fijan ahora para que cada fase los implemente sin rediseñar. Pasos en orden; todos dentro de la misma
transacción salvo lo marcado como **asíncrono**.

### 4.1 Venta (coordinador: `ventas`)

| # | Dominio | Operación | Rechaza si |
|---|---|---|---|
| 1 | empresas | Resolver empresa, sucursal, bodega y terminal del contexto | Terminal sin caja abierta |
| 2 | clientes | Obtener cliente (o «consumidor final») y datos fiscales | Cliente inactivo |
| 3 | productos | Precios vigentes, impuestos, unidades | Producto inactivo o sin precio |
| 4 | cxc | Si es a crédito: validar límite y mora | Límite excedido sin autorización |
| 5 | inventario | Movimiento de **salida** por línea (lote/vencimiento según política) | Existencias insuficientes |
| 6 | tesoreria | Ingreso en la caja por cada forma de pago (si es de contado) | Caja cerrada; pagos ≠ total |
| 7 | cxc | Documento por cobrar (si es a crédito) | — |
| 8 | facturacion | Crear documento fiscal en estado **Pendiente de transmisión** | Datos fiscales incompletos |
| 9 | auditoria | Registro de la venta | — |
| — | facturacion | **Asíncrono**: transmitir a Hacienda, actualizar estado | Nunca marca «autorizado» sin sello |
| — | contabilidad | **Asíncrono**: partida a partir del evento `venta_registrada` | — |

### 4.2 Compra y recepción (coordinador: `compras`)

1. `proveedores`: proveedor activo. 2. `compras`: orden con líneas (producto, cantidad, costo).
3. Recepción (total o parcial): `inventario` registra **entrada** por línea con lote/vencimiento y recalcula costo.
4. `cxp`: obligación por el documento del proveedor (o `tesoreria`: egreso si es de contado).
5. `auditoria`. **Asíncrono:** `contabilidad`. Recibir más de lo pedido exige permiso específico.

### 4.3 Cobro / abono (coordinador: `cxc`)

1. `cxc`: documentos pendientes del cliente; aplicar el abono (orden configurable: más antiguo primero).
2. `tesoreria`: ingreso en caja abierta o banco. 3. `cxc`: saldo y mora recalculados.
4. `auditoria`. **Asíncrono:** `contabilidad`. Un abono mayor que la deuda queda como saldo a favor, nunca se
   pierde. Anulación = registro compensatorio en `cxc` y `tesoreria`.

### 4.4 Devolución de cliente (coordinador: `ventas`)

1. `ventas`: localizar la venta original; cantidades devueltas ≤ vendidas no devueltas aún.
2. `inventario`: **entrada** por devolución, al mismo lote y costo de la salida original (o a bodega de averías).
3. `tesoreria` (reintegro) o `cxc` (nota de crédito al saldo). 4. `facturacion`: nota de crédito electrónica
   (**asíncrono**, mismo ciclo de estados). 5. `auditoria`. La venta original nunca se modifica.

### 4.5 Aplicación agrícola (coordinador: `aplicaciones_agricolas`)

1. `agricultores` → `fincas` → `cultivos`: la parcela pertenece a la finca del agricultor y tiene un ciclo
   activo; la aplicación queda ligada a agricultor, finca, parcela y ciclo.
2. `productos`: el producto está registrado para ese cultivo; dosis dentro del rango documentado.
3. `inventario` (opcional): si el insumo sale de bodega del agroservicio, movimiento de **salida**.
4. Se calculan carencia y reingreso a partir de la ficha técnica; sin ficha validada no se sugieren dosis.
5. `auditoria`. `asistencia_tecnica` puede originar la aplicación (recomendación → aplicación), nunca al revés.
