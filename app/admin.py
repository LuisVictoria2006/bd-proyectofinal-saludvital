"""Perfil ADMINISTRADOR: HU-16 a HU-19."""
from datetime import date

import psycopg2
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from psycopg2 import sql

from auth import login_required
from db import execute, mensaje_error, query_all, query_one, transaccion

bp = Blueprint("admin", __name__, url_prefix="/admin")
solo = login_required("ADMINISTRADOR")

TIPOS_SERVICIO = ["LABORATORIO", "RAYOS_X", "FISIOTERAPIA", "VACUNACION", "OTRO"]
DIAS = {1: "Lunes", 2: "Martes", 3: "Miércoles", 4: "Jueves", 5: "Viernes", 6: "Sábado", 7: "Domingo"}

CATALOGOS = {
    "especialidades": {"titulo": "Especialidades", "tabla": "especialidad", "pk": "id_especialidad",
                       "campos": [("nombre", "Nombre", "text", None)]},
    "aseguradoras": {"titulo": "Aseguradoras", "tabla": "aseguradora", "pk": "id_aseguradora",
                     "campos": [("nombre", "Nombre", "text", None), ("nit", "NIT", "text", None)]},
    "servicios": {"titulo": "Servicios adicionales", "tabla": "servicio_adicional", "pk": "id_servicio",
                  "campos": [("nombre", "Nombre", "text", None),
                             ("tipo", "Tipo", "select", TIPOS_SERVICIO),
                             ("costo_unitario", "Costo unitario", "number", None)]},
}

@bp.route("/tarifas")
@solo
def tarifas():
    filas = query_all("SELECT id_tipo, nombre, costo_vigente, activo FROM tipo_consulta ORDER BY id_tipo")
    return render_template("tarifas.html", filas=filas)


@bp.route("/tarifas/<int:id_tipo>", methods=["POST"])
@solo
def tarifa_guardar(id_tipo):
    try:
        execute("UPDATE tipo_consulta SET costo_vigente = %s WHERE id_tipo = %s",
                (request.form.get("costo", ""), id_tipo))
        flash("Tarifa actualizada. Las facturas anteriores conservan su valor.", "success")
    except psycopg2.Error as e:
        flash(mensaje_error(e), "danger")
    return redirect(url_for("admin.tarifas"))

@bp.route("/convenios")
@solo
def convenios():
    filas = query_all("SELECT nit, nombre, descuento_porcentaje, vigencia_desde, vigencia_hasta, activo "
                      "FROM empresa_convenio ORDER BY nombre")
    return render_template("convenios.html", filas=filas)


@bp.route("/convenios/nuevo", methods=["POST"])
@solo
def convenio_nuevo():
    f = request.form
    try:
        execute("""INSERT INTO empresa_convenio
                          (nit, nombre, descuento_porcentaje, vigencia_desde, vigencia_hasta)
                   VALUES (%s, %s, %s, %s, %s)""",
                (f.get("nit", "").strip(), f.get("nombre", "").strip(), f.get("descuento"),
                 f.get("desde"), f.get("hasta")))
        flash("Convenio creado.", "success")
    except psycopg2.Error as e:
        flash(mensaje_error(e), "danger")
    return redirect(url_for("admin.convenios"))


@bp.route("/convenios/<nit>/guardar", methods=["POST"])
@solo
def convenio_guardar(nit):
    f = request.form
    try:
        execute("""UPDATE empresa_convenio
                      SET nombre = %s, descuento_porcentaje = %s, vigencia_desde = %s,
                          vigencia_hasta = %s, activo = %s
                    WHERE nit = %s""",
                (f.get("nombre", "").strip(), f.get("descuento"), f.get("desde"),
                 f.get("hasta"), "activo" in f, nit))
        flash("Convenio actualizado.", "success")
    except psycopg2.Error as e:
        flash(mensaje_error(e), "danger")
    return redirect(url_for("admin.convenios"))


def _catalogo(cat):
    if cat not in CATALOGOS:
        abort(404)
    return CATALOGOS[cat]


@bp.route("/catalogos/<cat>")
@solo
def catalogos(cat):
    c = _catalogo(cat)
    filas = query_all(sql.SQL("SELECT * FROM {t} ORDER BY {pk}").format(
        t=sql.Identifier(c["tabla"]), pk=sql.Identifier(c["pk"])))
    return render_template("catalogos.html", cat=cat, c=c, filas=filas, catalogos=CATALOGOS)


@bp.route("/catalogos/<cat>/crear", methods=["POST"])
@solo
def catalogo_crear(cat):
    c = _catalogo(cat)
    cols = [campo[0] for campo in c["campos"]]
    try:
        execute(sql.SQL("INSERT INTO {t} ({cols}) VALUES ({ph})").format(
            t=sql.Identifier(c["tabla"]),
            cols=sql.SQL(", ").join(map(sql.Identifier, cols)),
            ph=sql.SQL(", ").join([sql.Placeholder()] * len(cols))),
            [request.form.get(k, "").strip() for k in cols])
        flash("Registro creado.", "success")
    except psycopg2.Error as e:
        flash(mensaje_error(e), "danger")
    return redirect(url_for("admin.catalogos", cat=cat))


@bp.route("/catalogos/<cat>/<int:id_reg>/guardar", methods=["POST"])
@solo
def catalogo_guardar(cat, id_reg):
    c = _catalogo(cat)
    cols = [campo[0] for campo in c["campos"]]
    valores = [request.form.get(k, "").strip() for k in cols] + ["activo" in request.form, id_reg]
    try:
        execute(sql.SQL("UPDATE {t} SET {sets} WHERE {pk} = %s").format(
            t=sql.Identifier(c["tabla"]),
            sets=sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(k))
                                    for k in cols + ["activo"]),
            pk=sql.Identifier(c["pk"])), valores)
        flash("Registro actualizado.", "success")
    except psycopg2.Error as e:
        flash(mensaje_error(e), "danger")
    return redirect(url_for("admin.catalogos", cat=cat))


@bp.route("/catalogos/<cat>/<int:id_reg>/eliminar", methods=["POST"])
@solo
def catalogo_eliminar(cat, id_reg):
    c = _catalogo(cat)
    try:   
        execute(sql.SQL("DELETE FROM {t} WHERE {pk} = %s").format(
            t=sql.Identifier(c["tabla"]), pk=sql.Identifier(c["pk"])), (id_reg,))
        flash("Registro eliminado.", "success")
    except psycopg2.Error as e:
        flash(mensaje_error(e), "danger")
    return redirect(url_for("admin.catalogos", cat=cat))


@bp.route("/medicos")
@solo
def medicos():
    filas = query_all(
        """SELECT e.documento, e.nombres || ' ' || e.apellidos AS nombre, m.registro_medico,
                  COALESCE((SELECT string_agg(es.nombre, ', ' ORDER BY es.nombre)
                              FROM medico_especialidad me
                              JOIN especialidad es ON es.id_especialidad = me.id_especialidad
                             WHERE me.documento_medico = m.documento), '—') AS especialidades,
                  (SELECT COUNT(*) FROM horario_medico h
                    WHERE h.documento_medico = m.documento) AS franjas
             FROM medico m JOIN empleado e ON e.documento = m.documento
            ORDER BY e.apellidos, e.nombres""")
    return render_template("medicos.html", filas=filas)


def _especialidades():
    return query_all("SELECT id_especialidad, nombre FROM especialidad WHERE activo ORDER BY nombre")


@bp.route("/medicos/nuevo", methods=["GET", "POST"])
@solo
def medico_nuevo():
    if request.method == "POST":
        f = request.form
        esp = f.getlist("esp")
        doc = f.get("documento", "").strip()
        if not esp:
            flash("Seleccione al menos una especialidad.", "danger")
        else:
            try:
                with transaccion() as cur:
                    cur.execute(
                        """INSERT INTO empleado (documento, nombres, apellidos, correo,
                                  fecha_ingreso, tipo_empleado)
                           VALUES (%s, %s, %s, %s, %s, 'MEDICO')""",
                        (doc, f.get("nombres", "").strip(), f.get("apellidos", "").strip(),
                         f.get("correo", "").strip() or None, date.today()))
                    cur.execute("INSERT INTO medico (documento, registro_medico, ejerce_desde) "
                                "VALUES (%s, %s, %s)",
                                (doc, f.get("registro_medico", "").strip(), f.get("ejerce_desde")))
                    for e in esp:
                        cur.execute("INSERT INTO medico_especialidad (documento_medico, id_especialidad) "
                                    "VALUES (%s, %s)", (doc, int(e)))
                flash("Médico creado. Ahora defina sus horarios.", "success")
                return redirect(url_for("admin.medico_editar", documento=doc))
            except psycopg2.Error as e:
                flash(mensaje_error(e), "danger")
        return render_template("medico_form.html", m=dict(f), sel=[int(x) for x in esp],
                               especialidades=_especialidades(), nuevo=True, franjas=[], DIAS=DIAS)
    return render_template("medico_form.html", m={}, sel=[], especialidades=_especialidades(),
                           nuevo=True, franjas=[], DIAS=DIAS)


@bp.route("/medicos/<documento>", methods=["GET", "POST"])
@solo
def medico_editar(documento):
    m = query_one(
        """SELECT e.documento, e.nombres, e.apellidos, e.correo, m.registro_medico, m.ejerce_desde
             FROM medico m JOIN empleado e ON e.documento = m.documento
            WHERE m.documento = %s""", (documento,))
    if m is None:
        flash("El médico no existe.", "warning")
        return redirect(url_for("admin.medicos"))
    if request.method == "POST":
        f = request.form
        esp = f.getlist("esp")
        if not esp:
            flash("Un médico debe tener al menos una especialidad.", "danger")
        else:
            try:
                with transaccion() as cur:
                    cur.execute("UPDATE empleado SET nombres=%s, apellidos=%s, correo=%s "
                                "WHERE documento=%s",
                                (f.get("nombres", "").strip(), f.get("apellidos", "").strip(),
                                 f.get("correo", "").strip() or None, documento))
                    cur.execute("UPDATE medico SET registro_medico=%s, ejerce_desde=%s "
                                "WHERE documento=%s",
                                (f.get("registro_medico", "").strip(), f.get("ejerce_desde"), documento))
                    cur.execute("DELETE FROM medico_especialidad WHERE documento_medico = %s", (documento,))
                    for e in esp:
                        cur.execute("INSERT INTO medico_especialidad (documento_medico, id_especialidad) "
                                    "VALUES (%s, %s)", (documento, int(e)))
                flash("Médico actualizado.", "success")
            except psycopg2.Error as e:
                flash(mensaje_error(e), "danger")
        return redirect(url_for("admin.medico_editar", documento=documento))
    sel = [r["id_especialidad"] for r in query_all(
        "SELECT id_especialidad FROM medico_especialidad WHERE documento_medico = %s", (documento,))]
    franjas = query_all("SELECT dia_semana, hora_inicio, hora_fin FROM horario_medico "
                        "WHERE documento_medico = %s ORDER BY dia_semana, hora_inicio", (documento,))
    return render_template("medico_form.html", m=m, sel=sel, especialidades=_especialidades(),
                           nuevo=False, franjas=franjas, DIAS=DIAS)


@bp.route("/medicos/<documento>/horarios", methods=["POST"])
@solo
def horario_agregar(documento):
    f = request.form
    try:
        execute("INSERT INTO horario_medico (documento_medico, dia_semana, hora_inicio, hora_fin) "
                "VALUES (%s, %s, %s, %s)",
                (documento, f.get("dia"), f.get("inicio"), f.get("fin")))
        flash("Franja agregada.", "success")
    except psycopg2.Error as e:
        flash(mensaje_error(e), "danger")
    return redirect(url_for("admin.medico_editar", documento=documento))


@bp.route("/medicos/<documento>/horarios/eliminar", methods=["POST"])
@solo
def horario_eliminar(documento):
    f = request.form
    execute("DELETE FROM horario_medico WHERE documento_medico = %s AND dia_semana = %s "
            "AND hora_inicio = %s", (documento, f.get("dia"), f.get("inicio")))
    flash("Franja eliminada.", "success")
    return redirect(url_for("admin.medico_editar", documento=documento))
