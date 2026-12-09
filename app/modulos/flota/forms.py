from flask_wtf import FlaskForm
from wtforms import BooleanField, DateField, DecimalField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Email, Length, NumberRange, Optional, Regexp

from app.models import LICENCIAS, Conductor
from app.modulos.comun import SelectId
from app.utils.fechas import hoy


class VehiculoForm(FlaskForm):
    codigo_unidad = StringField('Código de unidad', validators=[DataRequired(), Length(max=20)])
    placa = StringField('Placa', validators=[DataRequired(), Length(max=15),
                                             Regexp(r'^[A-Za-z0-9 -]+$', message='Solo letras, números, espacios y guiones.')])
    vin = StringField('VIN', validators=[Optional(), Length(min=17, max=17, message='El VIN tiene 17 caracteres.')])
    tipo_id = SelectId('Tipo de vehículo', validators=[DataRequired(message='Selecciona el tipo.')])
    marca = StringField('Marca', validators=[Optional(), Length(max=40)])
    modelo = StringField('Modelo', validators=[Optional(), Length(max=40)])
    anio = IntegerField('Año', validators=[Optional(), NumberRange(min=1950, max=hoy().year + 1)])
    capacidad_kg = DecimalField('Capacidad de carga (kg)', places=3, validators=[DataRequired(), NumberRange(min=0.001)])
    volumen_m3 = DecimalField('Volumen (m³)', places=3, validators=[Optional(), NumberRange(min=0.001)])
    km_actual = IntegerField('Kilometraje actual', default=0, validators=[Optional(), NumberRange(min=0)])
    estado = SelectField('Estado operativo', choices=[('disponible', 'Disponible'), ('fuera_de_servicio', 'Fuera de servicio')])
    aseguradora = StringField('Aseguradora', validators=[Optional(), Length(max=80)])
    poliza_numero = StringField('Número de póliza', validators=[Optional(), Length(max=40)])
    fecha_venc_seguro = DateField('Vencimiento del seguro', validators=[Optional()])
    fecha_venc_circulacion = DateField('Vencimiento de tarjeta de circulación', validators=[Optional()])
    observaciones = TextAreaField('Observaciones', validators=[Optional(), Length(max=2000)])
    activo = BooleanField('Activo (dar de baja si se desmarca)', default=True)


class ConductorForm(FlaskForm):
    nombre = StringField('Nombre completo', validators=[DataRequired(), Length(max=120)])
    documento = StringField('DUI', validators=[DataRequired(), Length(max=20),
                                               Regexp(r'^\d{8}-?\d$', message='Formato de DUI: 00000000-0.')])
    telefono = StringField('Teléfono', validators=[Optional(), Length(max=30)])
    correo = StringField('Correo', validators=[Optional(), Email(message='Correo no válido.'), Length(max=120)])
    licencia_numero = StringField('Número de licencia', validators=[Optional(), Length(max=30)])
    licencia_categoria = SelectField('Categoría de licencia', choices=[(k, k) for k in LICENCIAS])
    licencia_vencimiento = DateField('Vencimiento de licencia', validators=[DataRequired()])
    estado = SelectField('Estado', choices=list(Conductor.ESTADOS.items()))
    notas = StringField('Notas', validators=[Optional(), Length(max=255)])
