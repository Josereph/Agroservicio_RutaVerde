from flask_wtf import FlaskForm
from wtforms import DateTimeLocalField, DecimalField, IntegerField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from app.models import Servicio
from app.modulos.comun import SelectId

FORMATO_DT = '%Y-%m-%dT%H:%M'


class ServicioForm(FlaskForm):
    cliente_id = SelectId('Cliente', validators=[DataRequired(message='Selecciona el cliente.')])
    tipo_servicio_id = SelectId('Tipo de servicio', validators=[DataRequired(message='Selecciona el tipo.')])
    fragilidad_id = SelectId('Fragilidad de la carga')
    prioridad = SelectField('Prioridad', choices=list(Servicio.PRIORIDADES.items()), default='normal')
    origen_id = SelectId('Origen', validators=[DataRequired(message='Selecciona el origen.')])
    destino_id = SelectId('Destino', validators=[DataRequired(message='Selecciona el destino.')])
    descripcion_carga = TextAreaField('Descripción de la carga', validators=[DataRequired(), Length(max=2000)])
    peso_kg = DecimalField('Peso (kg)', places=3, validators=[Optional(), NumberRange(min=0.001)])
    volumen_m3 = DecimalField('Volumen (m³)', places=3, validators=[Optional(), NumberRange(min=0.001)])
    unidades = IntegerField('Bultos / unidades', validators=[Optional(), NumberRange(min=1)])
    precio_acordado = DecimalField('Precio acordado', places=2, default=0, validators=[Optional(), NumberRange(min=0)])
    fecha_programada_inicio = DateTimeLocalField('Inicio programado', format=FORMATO_DT, validators=[Optional()])
    fecha_programada_fin = DateTimeLocalField('Fin programado', format=FORMATO_DT, validators=[Optional()])
    observaciones = TextAreaField('Observaciones', validators=[Optional(), Length(max=2000)])


class AsignacionForm(FlaskForm):
    vehiculo_id = SelectId('Vehículo', validators=[DataRequired(message='Selecciona el vehículo.')])
    conductor_id = SelectId('Conductor', validators=[DataRequired(message='Selecciona el conductor.')])


class EstadoForm(FlaskForm):
    nuevo = SelectField('Nuevo estado', validators=[DataRequired()])
    motivo = StringField('Motivo / descripción', validators=[Optional(), Length(max=500)])
    receptor_nombre = StringField('Recibido por', validators=[Optional(), Length(max=120)])
    receptor_documento = StringField('Documento de quien recibe', validators=[Optional(), Length(max=30)])


class SeguimientoForm(FlaskForm):
    tipo = SelectField('Evento', choices=[('salida', 'Salida del origen'), ('llegada', 'Llegada a destino'),
                                          ('observacion', 'Observación')])
    descripcion = TextAreaField('Descripción', validators=[Optional(), Length(max=1000)])
    fecha = DateTimeLocalField('Fecha y hora (vacío = ahora)', format=FORMATO_DT, validators=[Optional()])


class ReabrirForm(FlaskForm):
    motivo = TextAreaField('Motivo de la reapertura', validators=[DataRequired(), Length(min=10, max=500)])
