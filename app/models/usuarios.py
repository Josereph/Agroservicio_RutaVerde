# app/models/usuarios.py
import json

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models.base import IdentidadGlobal, MarcasTiempo, Versionado


class Rol(IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'roles'

    id = db.Column(db.Integer, primary_key=True)
    nombre = db.Column(db.String(50), nullable=False, unique=True)
    descripcion = db.Column(db.String(200))
    permisos_json = db.Column(db.Text, nullable=False, default='[]')
    es_sistema = db.Column(db.Boolean, nullable=False, default=False)

    usuarios = db.relationship('Usuario', back_populates='rol')

    @property
    def permisos(self) -> set:
        return set(json.loads(self.permisos_json or '[]'))

    @permisos.setter
    def permisos(self, valores):
        self.permisos_json = json.dumps(sorted(set(valores)))

    def __repr__(self):
        return f'<Rol {self.nombre}>'


class Usuario(UserMixin, IdentidadGlobal, Versionado, MarcasTiempo, db.Model):
    __tablename__ = 'usuarios'
    __table_args__ = (db.CheckConstraint('intentos_fallidos >= 0', name='intentos_no_negativos'),)

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(50), nullable=False, unique=True)
    nombre = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120))
    password_hash = db.Column(db.String(255), nullable=False)
    rol_id = db.Column(db.Integer, db.ForeignKey('roles.id'), nullable=False)
    activo = db.Column(db.Boolean, nullable=False, default=True)
    debe_cambiar_password = db.Column(db.Boolean, nullable=False, default=False)
    intentos_fallidos = db.Column(db.Integer, nullable=False, default=0)
    bloqueado_hasta = db.Column(db.DateTime)
    ultimo_acceso = db.Column(db.DateTime)

    rol = db.relationship('Rol', back_populates='usuarios')

    def set_password(self, password: str):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self):
        return self.activo

    def puede(self, permiso: str) -> bool:
        return self.activo and self.rol is not None and permiso in self.rol.permisos

    def __repr__(self):
        return f'<Usuario {self.username}>'
