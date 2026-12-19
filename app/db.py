"""Acceso a PostgreSQL con psycopg2 (driver nativo, sin ORM).
Todas las consultas se escriben a mano y usan parámetros (%s o %(nombre)s):
nunca se concatenan valores dentro del texto SQL."""
import os
from contextlib import contextmanager

import psycopg2
import psycopg2.extras
from flask import g
from psycopg2 import errors


class ErrorNegocio(Exception):
    """Regla de negocio incumplida; el texto se muestra al usuario."""


def get_db():
    """Una conexión por petición, guardada en g."""
    if "db" not in g:
        g.db = psycopg2.connect(
            host=os.environ.get("DB_HOST", "localhost"),
            port=os.environ.get("DB_PORT", "5432"),
            dbname=os.environ.get("DB_NAME", "salud_vital"),
            user=os.environ.get("DB_USER", "postgres"),
            password=os.environ.get("DB_PASSWORD", ""),
            options="-c client_encoding=UTF8",
        )
    return g.db


def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def query_all(sql, params=()):
    """SELECT que devuelve una lista de diccionarios."""
    with get_db().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(sql, params)
        return cur.fetchall()


def query_one(sql, params=()):
    """SELECT que devuelve una fila (diccionario) o None."""
    with get_db().cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def execute(sql, params=()):
    """INSERT/UPDATE/DELETE con commit; ante un error hace rollback y lo relanza.
    Devuelve el número de filas afectadas."""
    db = get_db()
    try:
        with db.cursor() as cur:
            cur.execute(sql, params)
            filas = cur.rowcount
        db.commit()
        return filas
    except Exception:
        db.rollback()
        raise


@contextmanager
def transaccion():
    """Varias sentencias como una sola unidad: todo o nada.
        with transaccion() as cur:
            cur.execute(...)
    Si ocurre cualquier excepción se hace rollback."""
    db = get_db()
    cur = db.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    try:
        yield cur
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        cur.close()


# Mensajes amigables para las restricciones definidas en el DDL
MENSAJES = {
    "paciente_pkey": "Ya existe un paciente con ese documento.",
    "paciente_correo_key": "Ese correo ya está registrado en otro paciente.",
    "uq_atencion_medico_horario_activo": "El médico ya tiene una atención en esa fecha y hora.",
    "ex_horario_sin_traslape": "La franja se traslapa con otra franja del mismo médico.",
    "horario_medico_pkey": "Ya existe una franja que inicia a esa hora.",
    "empleado_pkey": "Ya existe un empleado con ese documento.",
    "empleado_correo_key": "Ese correo ya está registrado.",
    "medico_registro_medico_key": "Ese registro médico ya existe.",
    "empresa_convenio_pkey": "Ya existe una empresa con ese NIT.",
    "ck_horario_horas": "La hora de fin debe ser posterior a la de inicio.",
    "ck_convenio_vigencia": "La vigencia final no puede ser anterior a la inicial.",
    "ck_paciente_parentesco": "Indique el parentesco junto con el documento del responsable (o deje ambos vacíos).",
    "empresa_convenio_descuento_porcentaje_check": "El descuento debe estar entre 0 y 100.",
    "tipo_consulta_costo_vigente_check": "El costo no puede ser negativo.",
}


def mensaje_error(e):
    """Traduce un error de psycopg2 a un texto entendible para el usuario."""
    d = e.diag
    c = d.constraint_name or ""
    if c in MENSAJES:
        return MENSAJES[c]
    if isinstance(e, errors.RaiseException):      
        return d.message_primary
    if isinstance(e, errors.UniqueViolation):
        return "Ya existe un registro con ese valor."
    if isinstance(e, errors.ForeignKeyViolation):
        if "still referenced" in (d.message_detail or ""):
            return "No se puede eliminar: el registro está en uso. Puede desactivarlo."
        return "Hace referencia a un registro que no existe."
    if isinstance(e, errors.CheckViolation):
        return "Hay un dato fuera del rango permitido."
    if isinstance(e, (errors.InvalidTextRepresentation, errors.InvalidDatetimeFormat,
                      errors.DatetimeFieldOverflow, errors.NumericValueOutOfRange)):
        return "Hay un dato con formato inválido."
    return "Error en la base de datos: " + (d.message_primary or "desconocido")
