import csv
from datetime import date, timedelta
from io import BytesIO, StringIO

from flask import Blueprint, Response, render_template, request, send_file
from flask_login import current_user

from app.models import Servicio
from app.modulos.comun import rango_fechas
from app.nucleo.transaccion import unidad_de_trabajo
from app.permisos import permiso_requerido
from app.services import auditoria, configuracion
from app.services import reportes as svc
from app.utils.fechas import ahora, hoy

bp = Blueprint('reportes', __name__, url_prefix='/reportes')


def _periodo():
    dia = hoy()
    def leer(nombre, defecto):
        try:
            return date.fromisoformat(request.args[nombre]) if request.args.get(nombre) else defecto
        except ValueError:
            return defecto
    desde = leer('desde', date(dia.year, dia.month, 1))
    hasta = leer('hasta', dia)
    if hasta < desde:
        desde, hasta = hasta, desde
    if (hasta - desde) > timedelta(days=731):
        desde = hasta - timedelta(days=731)
    return desde, hasta


@bp.route('/')
@permiso_requerido('reportes.ver')
def inicio():
    desde, hasta = _periodo()
    datos = svc.operativo(*rango_fechas(desde, hasta))
    return render_template('reportes/inicio.html', d=datos, desde=desde, hasta=hasta, Servicio=Servicio)


def _registrar_exportacion(formato, desde, hasta):
    with unidad_de_trabajo():
        auditoria.registrar('exportar', 'reporte', None, f'Reporte operativo {formato} {desde} a {hasta}')


@bp.route('/exportar.csv')
@permiso_requerido('reportes.exportar')
def exportar_csv():
    desde, hasta = _periodo()
    d = svc.operativo(*rango_fechas(desde, hasta))
    salida = StringIO()
    salida.write('﻿')
    w = csv.writer(salida, delimiter=';')
    w.writerow(['Reporte operativo', configuracion.obtener('empresa_nombre'), f'{desde} a {hasta}'])
    w.writerow([])
    w.writerow(['Servicios por estado'])
    for estado, n in d['por_estado'].items():
        w.writerow([Servicio.ESTADOS[estado], n])
    w.writerow(['Cumplimiento de entregas a tiempo (%)', d['cumplimiento'] if d['cumplimiento'] is not None else 'N/D'])
    for titulo, clave in (('Por cliente', 'por_cliente'), ('Por vehículo', 'por_vehiculo'), ('Por conductor', 'por_conductor')):
        w.writerow([])
        w.writerow([titulo, 'Servicios', 'Entregados', 'Importe', 'Peso kg'])
        for f in d[clave]:
            w.writerow([f['nombre'], f['servicios'], f['entregados'], f['importe'], f['peso']])
    w.writerow([])
    w.writerow(['Finanzas'])
    for clave in ('cotizado', 'devengado', 'cobrado', 'gastos', 'resultado_caja', 'saldo_pendiente'):
        w.writerow([clave, d['finanzas'][clave]])
    _registrar_exportacion('CSV', desde, hasta)
    return Response(salida.getvalue(), mimetype='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename=reporte_{desde}_{hasta}.csv'})


@bp.route('/exportar.pdf')
@permiso_requerido('reportes.exportar')
def exportar_pdf():
    from fpdf import FPDF
    desde, hasta = _periodo()
    d = svc.operativo(*rango_fechas(desde, hasta))
    simbolo = configuracion.obtener('simbolo_moneda')

    class PDF(FPDF):
        def normalize_text(self, text):
            # Las fuentes base solo cubren Latin-1: se sustituye lo que no se pueda representar.
            return super().normalize_text(str(text).replace('—', '-').replace('–', '-')
                                          .encode('latin-1', 'replace').decode('latin-1'))

    pdf = PDF(format='Letter')
    pdf.set_auto_page_break(True, margin=15)
    pdf.add_page()
    pdf.set_font('Helvetica', 'B', 15)
    pdf.cell(0, 9, configuracion.obtener('empresa_nombre'), new_x='LMARGIN', new_y='NEXT')
    pdf.set_font('Helvetica', '', 10)
    pdf.cell(0, 6, f'Reporte operativo del {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}', new_x='LMARGIN', new_y='NEXT')
    pdf.cell(0, 6, f'Generado el {ahora():%d/%m/%Y %H:%M} por {current_user.nombre}', new_x='LMARGIN', new_y='NEXT')

    def titulo(texto):
        pdf.ln(4)
        pdf.set_font('Helvetica', 'B', 11)
        pdf.cell(0, 7, texto, new_x='LMARGIN', new_y='NEXT')
        pdf.set_font('Helvetica', '', 9)

    def tabla(encabezados, filas, anchos):
        pdf.set_font('Helvetica', 'B', 9)
        for enc, ancho in zip(encabezados, anchos):
            pdf.cell(ancho, 6, enc, border=1)
        pdf.ln()
        pdf.set_font('Helvetica', '', 9)
        for fila in filas:
            for valor, ancho in zip(fila, anchos):
                pdf.cell(ancho, 6, str(valor)[:48], border=1)
            pdf.ln()

    titulo('Servicios por estado')
    tabla(['Estado', 'Cantidad'], [(Servicio.ESTADOS[e], n) for e, n in d['por_estado'].items()], [80, 30])
    cumplimiento = f"{d['cumplimiento']} %" if d['cumplimiento'] is not None else 'N/D'
    pdf.cell(0, 6, f"Total: {d['total']} · Entregados: {d['entregados']} · A tiempo: {cumplimiento}",
             new_x='LMARGIN', new_y='NEXT')
    f = d['finanzas']
    titulo('Resumen financiero operativo')
    tabla(['Concepto', 'Importe'], [(etq, f'{simbolo}{f[k]:,.2f}') for etq, k in (
        ('Cotizado', 'cotizado'), ('Devengado', 'devengado'), ('Cobrado', 'cobrado'), ('Gastos', 'gastos'),
        ('Resultado de caja', 'resultado_caja'), ('Saldo pendiente', 'saldo_pendiente'))], [80, 40])
    for texto, clave in (('Servicios por cliente', 'por_cliente'), ('Servicios por vehículo', 'por_vehiculo'),
                         ('Servicios por conductor', 'por_conductor')):
        titulo(texto)
        tabla(['Nombre', 'Servicios', 'Entregados', 'Importe'],
              [(r['nombre'], r['servicios'], r['entregados'], f"{simbolo}{r['importe']:,.2f}") for r in d[clave][:25]],
              [90, 30, 30, 40])
    titulo('Incidencias por tipo')
    tabla(['Tipo', 'Cantidad'], list(d['incidencias_por_tipo'].items()) or [('Sin incidencias', 0)], [80, 30])

    _registrar_exportacion('PDF', desde, hasta)
    return send_file(BytesIO(bytes(pdf.output())), mimetype='application/pdf', as_attachment=True,
                     download_name=f'reporte_{desde}_{hasta}.pdf')
