"""Login por perfil. El rol sale de EMPLEADO.tipo_empleado (no se guarda aparte)."""
from functools import wraps
import bcrypt
from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from db import execute, query_one

bp = Blueprint("auth", __name__)

PERFILES = {"RECEPCIONISTA", "ADMINISTRADOR", "DIRECTOR"}


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        documento = request.form.get("documento", "").strip()
        password = request.form.get("password", "")
        fila = query_one(
            """SELECT e.documento, e.nombres, e.apellidos, e.tipo_empleado,
                      c.password_hash, c.activo
                 FROM empleado e
                 JOIN credencial_acceso c ON c.documento = e.documento
                WHERE e.documento = %s""",
            (documento,),
        )
        valido = (
            fila is not None
            and fila["activo"]
            and fila["tipo_empleado"] in PERFILES
            and bcrypt.checkpw(password.encode(), fila["password_hash"].encode())
        )
        if valido:
            execute(
                "UPDATE credencial_acceso SET ultimo_acceso = NOW() WHERE documento = %s",
                (documento,),
            )
            session.clear()
            session["documento"] = fila["documento"]
            session["nombre"] = f'{fila["nombres"]} {fila["apellidos"]}'
            session["rol"] = fila["tipo_empleado"]
            return redirect(url_for("inicio"))
        flash("Documento o contraseña incorrectos.", "danger")
    return render_template("login.html")


@bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


def login_required(*roles):
    """Exige sesión iniciada y, si se indican, que el rol esté en la lista."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            if "documento" not in session:
                return redirect(url_for("auth.login"))
            if roles and session.get("rol") not in roles:
                flash("No tiene permisos para acceder a esa sección.", "warning")
                return redirect(url_for("inicio"))
            return vista(*args, **kwargs)
        return envoltura
    return decorador
