import os
import secrets
from decimal import Decimal

from dotenv import load_dotenv
from flask import Flask, abort, render_template, session
from markupsafe import Markup

load_dotenv() 

import admin
import direccion
import recepcion
from auth import bp as auth_bp, login_required
from db import close_db

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "solo-para-desarrollo")
app.teardown_appcontext(close_db)
for bp in (auth_bp, recepcion.bp, admin.bp, direccion.bp):
    app.register_blueprint(bp)

MENUS = {
    "RECEPCIONISTA": [
        ("Pacientes", "recepcion.pacientes", {}, "HU-05, HU-06"),
        ("Agenda y nueva cita", "recepcion.agenda", {}, "HU-01, HU-07"),
        ("Citas de un paciente", "recepcion.citas", {}, "HU-08, HU-09, HU-15"),
        ("Turnos sin cita", "recepcion.turno_nuevo", {}, "HU-10"),
        ("Costos y convenios", "recepcion.costos", {}, "HU-02, HU-03, HU-04"),
        ("Consultas en curso", "recepcion.cuentas", {}, "HU-11, HU-12"),
        ("Facturas y pagos", "recepcion.facturas", {}, "HU-13, HU-14"),
    ],
    "ADMINISTRADOR": [
        ("Tarifas de consulta", "admin.tarifas", {}, "HU-16"),
        ("Convenios", "admin.convenios", {}, "HU-17"),
        ("Especialidades", "admin.catalogos", {"cat": "especialidades"}, "HU-18"),
        ("Aseguradoras", "admin.catalogos", {"cat": "aseguradoras"}, "HU-18"),
        ("Servicios adicionales", "admin.catalogos", {"cat": "servicios"}, "HU-18"),
        ("Médicos y horarios", "admin.medicos", {}, "HU-19"),
    ],
    "DIRECTOR": [
        ("Citas de un paciente", "direccion.dir_paciente", {}, "HU-20"),
        ("Servicios y especialidades", "direccion.dir_oferta", {}, "HU-21"),
        ("Ingresos mensuales", "direccion.dir_ingresos", {}, "HU-22"),
        ("Estadísticas", "direccion.dir_estadisticas", {}, "HU-23"),
    ],
}


@app.route("/")
@login_required()
def inicio():
    return render_template("inicio.html")

def csrf_input():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return Markup(f'<input type="hidden" name="csrf" value="{session["csrf"]}">')


app.jinja_env.globals["csrf_input"] = csrf_input


@app.before_request
def verificar_csrf():
    from flask import request
    if request.method == "POST":
        token = session.get("csrf")
        if not token or not secrets.compare_digest(request.form.get("csrf", ""), token):
            abort(400, "Formulario inválido o sesión vencida. Recargue la página.")


@app.context_processor
def contexto():
    return {"menu": MENUS.get(session.get("rol"), [])}


@app.template_filter("cop")
def cop(valor):
    return "$" + f"{Decimal(valor or 0):,.0f}".replace(",", ".")


@app.template_filter("hm")
def hm(t):
    return t.strftime("%H:%M") if t else ""


if __name__ == "__main__":
    app.run(debug=True)
