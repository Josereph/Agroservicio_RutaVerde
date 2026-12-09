from flask_wtf import FlaskForm
from wtforms import PasswordField, StringField
from wtforms.validators import DataRequired, EqualTo, Length, Regexp


class LoginForm(FlaskForm):
    username = StringField('Usuario', validators=[DataRequired(), Length(max=50)])
    password = PasswordField('Contraseña', validators=[DataRequired(), Length(max=128)])


class InstalacionForm(FlaskForm):
    empresa_nombre = StringField('Nombre de la empresa', validators=[DataRequired(), Length(max=120)])
    nombre = StringField('Nombre del administrador', validators=[DataRequired(), Length(max=120)])
    username = StringField('Usuario', validators=[
        DataRequired(), Length(min=3, max=50),
        Regexp(r'^[A-Za-z0-9_.-]+$', message='Usa solo letras, números, punto, guion o guion bajo.')])
    password = PasswordField('Contraseña', validators=[DataRequired(), Length(max=128)])
    confirmar = PasswordField('Confirmar contraseña',
                              validators=[DataRequired(), EqualTo('password', message='Las contraseñas no coinciden.')])


class CambiarPasswordForm(FlaskForm):
    actual = PasswordField('Contraseña actual', validators=[DataRequired()])
    nueva = PasswordField('Nueva contraseña', validators=[DataRequired(), Length(max=128)])
    confirmar = PasswordField('Confirmar nueva contraseña',
                              validators=[DataRequired(), EqualTo('nueva', message='Las contraseñas no coinciden.')])
