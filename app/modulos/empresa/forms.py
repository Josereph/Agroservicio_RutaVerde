from flask_wtf import FlaskForm
from wtforms import BooleanField, SelectField, StringField
from wtforms.validators import DataRequired, Email, Length, Optional, Regexp

from app.models import Sucursal
from app.modulos.clientes.forms import validar_documento
from app.modulos.comun import SelectId


class EmpresaForm(FlaskForm):
    nombre_comercial = StringField('Nombre comercial', validators=[DataRequired(), Length(max=150)])
    razon_social = StringField('Razón social', validators=[Optional(), Length(max=200)])
    nit = StringField('NIT', validators=[Optional(), Length(max=20), validar_documento])
    nrc = StringField('NRC', validators=[Optional(), Length(max=20)])
    actividad_codigo = StringField('Código de actividad económica', validators=[Optional(), Length(max=10)])
    actividad_descripcion = StringField('Actividad económica', validators=[Optional(), Length(max=200)])
    municipio_id = SelectId('Municipio')
    direccion = StringField('Dirección', validators=[Optional(), Length(max=255)])
    telefono = StringField('Teléfono', validators=[Optional(), Length(max=30)])
    correo = StringField('Correo electrónico', validators=[Optional(), Email(message='Correo no válido.'),
                                                           Length(max=150)])


class SucursalForm(FlaskForm):
    nombre = StringField('Nombre', validators=[DataRequired(), Length(max=100)])
    tipo = SelectField('Tipo', choices=list(Sucursal.TIPOS.items()), validators=[DataRequired()])
    codigo_establecimiento = StringField('Código de establecimiento (Hacienda)', validators=[Optional(), Length(max=10)])
    municipio_id = SelectId('Municipio')
    direccion = StringField('Dirección', validators=[Optional(), Length(max=255)])
    telefono = StringField('Teléfono', validators=[Optional(), Length(max=30)])
    activo = BooleanField('Activa', default=True)


class BodegaForm(FlaskForm):
    nombre = StringField('Nombre', validators=[DataRequired(), Length(max=80)])
    activo = BooleanField('Activa', default=True)


class PuntoVentaForm(FlaskForm):
    nombre = StringField('Nombre', validators=[DataRequired(), Length(max=60)])
    prefijo = StringField('Prefijo del número de venta', validators=[
        DataRequired(), Length(max=10),
        Regexp(r'^[A-Za-z0-9-]+$', message='Usa solo letras, números o guiones.')])
    bodega_id = SelectId('Descuenta existencias de')
    codigo_hacienda = StringField('Código de punto de venta (Hacienda)', validators=[Optional(), Length(max=10)])
    activo = BooleanField('Activa', default=True)
