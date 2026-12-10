import re

from flask_wtf import FlaskForm
from wtforms import BooleanField, DecimalField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Email, Length, NumberRange, Optional, ValidationError

from app.models import Cliente
from app.modulos.comun import SelectId

# DUI: 8 dígitos + verificador. NIT: 14 dígitos (desde 2021 el DUI también es NIT de personas naturales).
PATRON_DUI = re.compile(r'^\d{8}-\d$')
PATRON_NIT = re.compile(r'^\d{4}-\d{6}-\d{3}-\d$')


def normalizar_documento(valor: str | None) -> str | None:
    valor = re.sub(r'\s+', '', valor or '')
    if not valor:
        return None
    digitos = re.sub(r'\D', '', valor)
    if len(digitos) == 9:
        return f'{digitos[:8]}-{digitos[8]}'
    if len(digitos) == 14:
        return f'{digitos[:4]}-{digitos[4:10]}-{digitos[10:13]}-{digitos[13]}'
    return valor


def validar_documento(_form, field):
    valor = normalizar_documento(field.data)
    if valor and not (PATRON_DUI.match(valor) or PATRON_NIT.match(valor)):
        raise ValidationError('Usa un DUI (00000000-0) o NIT (0000-000000-000-0) válido.')
    field.data = valor


class ClienteForm(FlaskForm):
    tipo = SelectField('Tipo', choices=list(Cliente.TIPOS.items()), validators=[DataRequired()])
    nombre = StringField('Nombre o razón social', validators=[DataRequired(), Length(max=150)])
    documento = StringField('DUI / NIT', validators=[Optional(), Length(max=30), validar_documento])
    nrc = StringField('NRC', validators=[Optional(), Length(max=30)])
    contacto_nombre = StringField('Persona de contacto', validators=[Optional(), Length(max=120)])
    telefono = StringField('Teléfono', validators=[Optional(), Length(max=30)])
    correo = StringField('Correo electrónico', validators=[Optional(), Email(message='Correo no válido.'), Length(max=150)])
    municipio_id = SelectId('Municipio')
    direccion = StringField('Dirección', validators=[Optional(), Length(max=255)])
    notas = TextAreaField('Notas', validators=[Optional(), Length(max=2000)])
    activo = BooleanField('Activo', default=True)
    # Condiciones comerciales: solo se guardan con el permiso «clientes.precios».
    mayorista = BooleanField('Cliente mayorista (paga el precio mayorista de cada producto)')
    descuento = DecimalField('Descuento general (%)', places=2, default=0,
                             validators=[Optional(), NumberRange(min=0, max=99.99, message='Entre 0 y 99.99 %.')])
