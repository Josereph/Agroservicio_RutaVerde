# Dependencias

Tres niveles de dependencia, cada uno verificado por `tests/architecture/test_arquitectura.py`.

## 1. Entre capas

```
presentación ──► aplicación ──► dominio ──► núcleo
     │               │            │
     └───────────────┴────────────┴──► comunes: extensions · config · permisos · arquitectura
```

| Capa | Puede importar | Prueba |
|---|---|---|
| núcleo (`app.nucleo`) | stdlib, Flask, Flask-Login, SQLAlchemy, `app.extensions` | `test_nucleo_solo_depende_de_flask_sqlalchemy_y_extensiones` |
| dominio (`app.models`, `app.utils`) | núcleo | `test_capas_respetan_dependencias_permitidas` |
| aplicación (`app.services`) | núcleo, dominio | ídem + `test_servicios_no_usan_objetos_de_presentacion` |
| presentación (`app.modulos`, `app.plantillas`, `app.cli`) | todas | `test_presentacion_no_escribe_en_la_base_de_datos` |

Además: ningún ciclo de importación (`test_grafo_de_importaciones_internas_sin_ciclos`) y cada módulo se importa
solo en un intérprete limpio (`test_sin_importaciones_circulares_en_nivel_superior`).

## 2. Entre dominios

Un servicio solo puede usar servicios de su dominio, de los dominios declarados en `depende_de` y de los
transversales (`administracion`, `seguridad`, `auditoria`). El grafo declarado es acíclico
(`test_grafo_de_dominios_sin_ciclos`).

```mermaid
graph LR
  empresas --> clientes & proveedores & productos & inventario & tesoreria & rrhh & sincronizacion & facturacion
  proveedores --> productos & compras & cxp
  productos --> inventario & compras & ventas & asistencia_tecnica & aplicaciones_agricolas
  inventario --> compras & ventas & aplicaciones_agricolas & logistica
  clientes --> ventas & facturacion & cxc & agricultores & logistica
  tesoreria --> pos & ventas & cxc & cxp & contabilidad & logistica
  cxc --> ventas & contabilidad
  cxp --> compras & contabilidad
  facturacion --> ventas
  ventas --> pos
  agricultores --> fincas & asistencia_tecnica
  fincas --> cultivos & asistencia_tecnica & aplicaciones_agricolas
  cultivos --> asistencia_tecnica & aplicaciones_agricolas & automatizacion
  logistica --> automatizacion & reportes
```

(La flecha se lee «es usado por». `reportes` lee de todos; `respaldos`, `api` y los transversales no aparecen.)

### Dependencias reales hoy entre servicios

| Servicio (dominio) | Usa | Motivo |
|---|---|---|
| `alertas` (automatizacion) | `configuracion`, `mantenimiento`, `auditoria` | Umbrales, próximos mantenimientos |
| `clientes` (clientes) | `archivos`, `auditoria` | Un cliente con documentos no se elimina |
| `incidencias` (logistica) | `servicios` | Marcar el servicio «con incidencia» |
| `mantenimiento` (logistica) | `inventario`, `finanzas`, `auditoria` | Consumo de repuestos y gasto del mantenimiento |
| `reportes` (reportes) | `finanzas` | Resumen financiero |
| `servicios` (logistica) | `configuracion`, `auditoria` | Prefijo del código |
| `inicializacion` (administracion) | `configuracion`, `usuarios`, `auditoria` | Instalación inicial |
| `respaldos`, `usuarios`, `flota`, `ubicaciones`, `configuracion`, `finanzas`, `inventario`, `archivos` | `auditoria` | Trazabilidad |

Corrección hecha en la Fase 1: `mantenimiento` escribía la tabla `gastos` directamente; ahora llama a
`finanzas.registrar_gasto`, único punto de alta de gastos.

### Cómo agregar una dependencia entre dominios

1. Comprobar que el sentido es correcto (el dominio más general no conoce al más específico).
2. Añadirla en `depende_de` de `app/arquitectura.py`; la prueba de ciclos debe seguir pasando.
3. Si invierte una relación existente o crea un acoplamiento fuerte, escribir un ADR.

## 3. Dependencias externas

| Paquete | Versión | Uso | Capa |
|---|---|---|---|
| Flask | 3.1.3 | Framework web | todas (núcleo/presentación) |
| Werkzeug | 3.1.9 | Servidor WSGI base, utilidades HTTP | presentación |
| Flask-SQLAlchemy / SQLAlchemy | 3.1.1 / 2.1.6 | ORM, una sola instancia (`app.extensions.db`) | dominio/aplicación |
| Flask-Migrate / alembic | 4.1.0 / 1.20.1 | Migraciones versionadas | infraestructura |
| Flask-Login | 0.6.3 | Sesiones de usuario | presentación (+ `UserMixin` en el modelo) |
| Flask-WTF / WTForms | 1.3.0 / 3.3.0 | Formularios y CSRF | presentación |
| python-dotenv | 1.2.4 | Lectura de `.env` (desde la Fase 1) | configuración |
| waitress | 3.0.2 | Servidor de producción | infraestructura |
| fpdf2 / pillow | 2.8.9 / 13.0.0 | Exportación PDF | presentación (reportes) |
| pytest / coverage | 9.1.1 / 7.18.0 | Pruebas (solo desarrollo) | — |

Recursos de interfaz servidos localmente (`app/static/vendor/`): Bootstrap 5, Bootstrap Icons, Chart.js.

**Fase 1: no se agregó ni eliminó ninguna dependencia.** `python-dotenv` ya estaba declarada pero no se usaba;
ahora carga `.env`. Criterio para incorporar una nueva: que resuelva algo que no cubren la biblioteca estándar ni
las dependencias actuales, que funcione sin internet, con versión fijada y registrada en esta tabla.
