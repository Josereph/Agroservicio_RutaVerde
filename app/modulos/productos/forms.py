from flask_wtf import FlaskForm
from wtforms import BooleanField, DecimalField, SelectField, StringField, TextAreaField
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional

from app.models import Producto
from app.modulos.comun import SelectId


class ProductoForm(FlaskForm):
    sku = StringField('Código interno', validators=[Optional(), Length(max=30)])
    nombre = StringField('Nombre', validators=[DataRequired(), Length(max=150)])
    tipo = SelectField('Tipo', choices=list(Producto.TIPOS.items()), validators=[DataRequired()])
    categoria_id = SelectId('Categoría')
    marca_id = SelectId('Marca')
    unidad_base_id = SelectId('Unidad de control de existencia')
    impuesto = SelectField('IVA', choices=list(Producto.IMPUESTOS.items()), validators=[DataRequired()])
    ingrediente_activo = StringField('Ingrediente activo / composición', validators=[Optional(), Length(max=200)])
    registro_sanitario = StringField('Registro (MAG / sanitario)', validators=[Optional(), Length(max=60)])
    existencia_minima = DecimalField('Existencia mínima (en unidad de control)', places=None, default=0,
                                     validators=[Optional(), NumberRange(min=0)])
    controla_lote = BooleanField('Controla lotes')
    controla_vencimiento = BooleanField('Controla fecha de vencimiento')
    descripcion = TextAreaField('Descripción', validators=[Optional(), Length(max=2000)])
    activo = BooleanField('Activo', default=True)


class PresentacionForm(FlaskForm):
    nombre = StringField('Presentación', validators=[DataRequired(), Length(max=60)])
    factor = DecimalField('Contenido (en unidad de control)', places=None, default=1,
                          validators=[DataRequired(), NumberRange(min=0.000000001)])
    precio = DecimalField('Precio de venta (IVA incluido)', places=2, validators=[InputRequired(message='Indica el precio.'),
                                                                                  NumberRange(min=0)])
    codigo_barras = StringField('Código de barras', validators=[Optional(), Length(max=40)])
    precio_mayoreo = DecimalField('Precio mayorista (IVA incluido)', places=2, validators=[Optional(), NumberRange(min=0)])
    mayoreo_desde = DecimalField('Mayoreo desde (cantidad)', places=None, validators=[Optional(), NumberRange(min=0.001)])
    activo = BooleanField('Activa', default=True)


class NuevoProductoForm(ProductoForm):
    """Alta de producto: incluye su presentación principal."""
    pres_nombre = StringField('Presentación principal', validators=[DataRequired(), Length(max=60)])
    pres_factor = DecimalField('Contenido (en unidad de control)', places=None, default=1,
                               validators=[DataRequired(), NumberRange(min=0.000000001)])
    pres_precio = DecimalField('Precio de venta (IVA incluido)', places=2,
                               validators=[InputRequired(message='Indica el precio.'), NumberRange(min=0)])
    pres_codigo_barras = StringField('Código de barras', validators=[Optional(), Length(max=40)])


class NombreForm(FlaskForm):
    nombre = StringField('Nombre', validators=[DataRequired(), Length(max=80)])
    activo = BooleanField('Activo', default=True)
