"""Perfil RECEPCIONISTA: HU-01 a HU-15."""
from datetime import date
from decimal import Decimal, InvalidOperation

import psycopg2
from flask import Blueprint, flash, redirect, render_template, request, url_for
from psycopg2 import sql

from auth import login_required
from db import ErrorNegocio, execute, mensaje_error, query_all, query_one, transaccion

bp = Blueprint("recepcion", __name__)
solo = login_required("RECEPCIONISTA")

CATEGORIAS = ("AFILIADO", "PARTICULAR", "CONVENIO")
SUBTABLAS = {"AFILIADO": "afiliado", "PARTICULAR": "particular", "CONVENIO": "convenio"}


def _fecha(texto, defecto=None):
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return defecto


def _decimal(texto):
    try:
        return Decimal(texto)
    except (InvalidOperation, TypeError):
        return None

SQL_HORAS_LIBRES = """
SELECT s::time AS hora
  FROM horario_medico h
 CROSS JOIN LATERAL generate_series(
          TIMESTAMP '2000-01-01' + h.hora_inicio,
          TIMESTAMP '2000-01-01' + h.hora_fin - INTERVAL '30 minutes',
          INTERVAL '30 minutes') AS s
 WHERE h.documento_medico = %s
   AND h.dia_semana = %s
   AND NOT EXISTS (SELECT 1 FROM atencion a
                    WHERE a.documento_medico = h.documento_medico
                      AND a.fecha = %s
                      AND a.hora_inicio = s::time
                      AND a.estado <> 'CANCELADA')
   AND (%s::date > CURRENT_DATE OR s::time > LOCALTIME)
 ORDER BY hora
"""


def _horas_libres(medico, fecha):
    filas = query_all(SQL_HORAS_LIBRES, (medico, fecha.isoweekday(), fecha, fecha))
    return [f["hora"].strftime("%H:%M") for f in filas]


def _deuda(documento):
    r = query_one(
        """SELECT COALESCE(SUM(saldo), 0) AS deuda
             FROM v_factura_resumen
            WHERE documento_paciente = %s AND estado = 'EN_DEUDA'""",
        (documento,),
    )
    return r["deuda"]

@bp.route("/pacientes")
@solo
def pacientes():
    q = request.args.get("q", "").strip()
    filas = query_all(
        """SELECT p.documento, p.nombres, p.apellidos, p.categoria,
                  (SELECT string_agg(t.telefono, ', ')
                     FROM paciente_telefono t WHERE t.documento = p.documento) AS telefonos
             FROM paciente p
            WHERE %(q)s = '' OR p.documento ILIKE %(like)s
               OR p.nombres ILIKE %(like)s OR p.apellidos ILIKE %(like)s
            ORDER BY p.apellidos, p.nombres
            LIMIT 100""",
        {"q": q, "like": f"%{q}%"},
    )
    return render_template("pacientes.html", filas=filas, q=q)


def _leer_paciente(f):
    campos = ("documento", "nombres", "apellidos", "fecha_nacimiento", "calle_carrera",
              "barrio", "ciudad", "correo", "categoria", "documento_responsable",
              "parentesco", "id_aseguradora", "numero_afiliacion", "nit_empresa",
              "codigo_beneficiario")
    d = {k: f.get(k, "").strip() for k in campos}
    d["telefonos"] = [t.strip() for t in f.get("telefonos", "").replace("\n", ",").split(",")
                      if t.strip()]
    errores = []
    for k, nombre in (("documento", "el documento"), ("nombres", "los nombres"),
                      ("apellidos", "los apellidos"), ("fecha_nacimiento", "la fecha de nacimiento"),
                      ("calle_carrera", "la dirección (calle/carrera)"), ("ciudad", "la ciudad")):
        if not d[k]:
            errores.append(f"Falta {nombre}.")
    if not d["telefonos"]:
        errores.append("Ingrese al menos un teléfono.")
    if d["categoria"] not in CATEGORIAS:
        errores.append("Seleccione la categoría del paciente.")
    if d["categoria"] == "AFILIADO" and not (d["id_aseguradora"] and d["numero_afiliacion"]):
        errores.append("Un afiliado requiere aseguradora y número de afiliación.")
    if d["categoria"] == "CONVENIO" and not (d["nit_empresa"] and d["codigo_beneficiario"]):
        errores.append("Un paciente de convenio requiere empresa y código de beneficiario.")
    for k in ("barrio", "correo", "documento_responsable", "parentesco"):
        d[k] = d[k] or None
    return d, errores


def _insertar_subtipo(cur, d):
    if d["categoria"] == "AFILIADO":
        cur.execute("INSERT INTO afiliado (documento, numero_afiliacion, id_aseguradora) "
                    "VALUES (%s, %s, %s)",
                    (d["documento"], d["numero_afiliacion"], int(d["id_aseguradora"])))
    elif d["categoria"] == "CONVENIO":
        cur.execute("INSERT INTO convenio (documento, codigo_beneficiario, nit_empresa) "
                    "VALUES (%s, %s, %s)",
                    (d["documento"], d["codigo_beneficiario"], d["nit_empresa"]))
    else:
        cur.execute("INSERT INTO particular (documento) VALUES (%s)", (d["documento"],))


def _catalogos_paciente():
    return dict(
        aseguradoras=query_all("SELECT id_aseguradora, nombre FROM aseguradora WHERE activo ORDER BY nombre"),
        empresas=query_all("SELECT nit, nombre FROM empresa_convenio WHERE activo ORDER BY nombre"),
    )


@bp.route("/pacientes/nuevo", methods=["GET", "POST"])
@solo
def paciente_nuevo():
    if request.method == "POST":
        d, errores = _leer_paciente(request.form)
        for e in errores:
            flash(e, "danger")
        if not errores:
            try:
                with transaccion() as cur:
                    cur.execute(
                        """INSERT INTO paciente (documento, nombres, apellidos, fecha_nacimiento,
                                  calle_carrera, barrio, ciudad, correo, categoria,
                                  documento_responsable, parentesco)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (d["documento"], d["nombres"], d["apellidos"], d["fecha_nacimiento"],
                         d["calle_carrera"], d["barrio"], d["ciudad"], d["correo"],
                         d["categoria"], d["documento_responsable"], d["parentesco"]))
                    for t in d["telefonos"]:
                        cur.execute("INSERT INTO paciente_telefono (documento, telefono) "
                                    "VALUES (%s, %s)", (d["documento"], t))
                    _insertar_subtipo(cur, d)
                flash("Paciente registrado correctamente.", "success")
                return redirect(url_for("recepcion.pacientes", q=d["documento"]))
            except psycopg2.Error as e:
                flash(mensaje_error(e), "danger")
        return render_template("paciente_form.html", p=d, tel=", ".join(d["telefonos"]),
                               editando=False, **_catalogos_paciente())
    return render_template("paciente_form.html", p={}, tel="", editando=False,
                           **_catalogos_paciente())


@bp.route("/pacientes/<documento>/editar", methods=["GET", "POST"])
@solo
def paciente_editar(documento):
    actual = query_one(
        """SELECT p.*, a.numero_afiliacion, a.id_aseguradora,
                  c.codigo_beneficiario, c.nit_empresa,
                  (SELECT string_agg(t.telefono, ', ') FROM paciente_telefono t
                    WHERE t.documento = p.documento) AS tel
             FROM paciente p
             LEFT JOIN afiliado a ON a.documento = p.documento
             LEFT JOIN convenio c ON c.documento = p.documento
            WHERE p.documento = %s""",
        (documento,))
    if actual is None:
        flash("El paciente no existe.", "warning")
        return redirect(url_for("recepcion.pacientes"))
    if request.method == "POST":
        d, errores = _leer_paciente(request.form)
        d["documento"] = documento       
        for e in errores:
            flash(e, "danger")
        if not errores:
            try:
                with transaccion() as cur:
                    cambio = d["categoria"] != actual["categoria"]
                    if cambio:
                        cur.execute(sql.SQL("DELETE FROM {} WHERE documento = %s").format(
                            sql.Identifier(SUBTABLAS[actual["categoria"]])), (documento,))
                    cur.execute(
                        """UPDATE paciente
                              SET nombres=%s, apellidos=%s, fecha_nacimiento=%s,
                                  calle_carrera=%s, barrio=%s, ciudad=%s, correo=%s,
                                  categoria=%s, documento_responsable=%s, parentesco=%s
                            WHERE documento=%s""",
                        (d["nombres"], d["apellidos"], d["fecha_nacimiento"], d["calle_carrera"],
                         d["barrio"], d["ciudad"], d["correo"], d["categoria"],
                         d["documento_responsable"], d["parentesco"], documento))
                    if cambio:
                        _insertar_subtipo(cur, d)
                    elif d["categoria"] == "AFILIADO":
                        cur.execute("UPDATE afiliado SET numero_afiliacion=%s, id_aseguradora=%s "
                                    "WHERE documento=%s",
                                    (d["numero_afiliacion"], int(d["id_aseguradora"]), documento))
                    elif d["categoria"] == "CONVENIO":
                        cur.execute("UPDATE convenio SET codigo_beneficiario=%s, nit_empresa=%s "
                                    "WHERE documento=%s",
                                    (d["codigo_beneficiario"], d["nit_empresa"], documento))
                    cur.execute("DELETE FROM paciente_telefono WHERE documento = %s", (documento,))
                    for t in d["telefonos"]:
                        cur.execute("INSERT INTO paciente_telefono (documento, telefono) "
                                    "VALUES (%s, %s)", (documento, t))
                flash("Datos actualizados.", "success")
                return redirect(url_for("recepcion.pacientes", q=documento))
            except psycopg2.Error as e:
                flash(mensaje_error(e), "danger")
        return render_template("paciente_form.html", p=d, tel=", ".join(d["telefonos"]),
                               editando=True, **_catalogos_paciente())
    return render_template("paciente_form.html", p=actual, tel=actual["tel"] or "",
                           editando=True, **_catalogos_paciente())

@bp.route("/costos")
@solo
def costos():
    tipos = query_all("SELECT id_tipo, nombre, costo_vigente FROM tipo_consulta "
                      "WHERE activo ORDER BY id_tipo")
    convenios = query_all(
        """SELECT nit, nombre, descuento_porcentaje, vigencia_desde, vigencia_hasta
             FROM empresa_convenio WHERE activo ORDER BY nombre""")
    doc = request.args.get("documento", "").strip()
    id_tipo = request.args.get("tipo", type=int)
    pac, calculo = None, None
    if doc:
        pac = query_one(
            """SELECT p.documento, p.nombres || ' ' || p.apellidos AS nombre, p.categoria,
                      ec.nombre AS empresa, ec.descuento_porcentaje,
                      (ec.activo AND CURRENT_DATE BETWEEN ec.vigencia_desde
                                                      AND ec.vigencia_hasta) AS vigente
                 FROM paciente p
                 LEFT JOIN convenio c ON c.documento = p.documento
                 LEFT JOIN empresa_convenio ec ON ec.nit = c.nit_empresa
                WHERE p.documento = %s""",
            (doc,))
        if pac is None:
            flash("No existe un paciente con la identificación indicada.", "danger")
        else:
            desc = Decimal(pac["descuento_porcentaje"]) if pac["vigente"] else Decimal(0)
            pac["descuento"] = desc
            tipo = next((t for t in tipos if t["id_tipo"] == id_tipo), None)
            if tipo:
                valor = Decimal(tipo["costo_vigente"])
                calculo = {"tipo": tipo["nombre"], "valor": valor, "descuento": desc,
                           "total": (valor * (100 - desc) / 100).quantize(Decimal("0.01"))}
    return render_template("costos.html", tipos=tipos, convenios=convenios,
                           doc=doc, id_tipo=id_tipo, pac=pac, calculo=calculo)

@bp.route("/agenda")
@solo
def agenda():
    esp = request.args.get("especialidad", type=int)
    fecha = _fecha(request.args.get("fecha"), date.today())
    especialidades = query_all("SELECT id_especialidad, nombre FROM especialidad "
                               "WHERE activo ORDER BY nombre")
    medicos = []
    if esp:
        if fecha < date.today():
            flash("La fecha no puede ser anterior a hoy.", "warning")
        else:
            candidatos = query_all(
                """SELECT e.documento, e.nombres || ' ' || e.apellidos AS nombre
                     FROM medico m
                     JOIN empleado e ON e.documento = m.documento
                     JOIN medico_especialidad me ON me.documento_medico = m.documento
                    WHERE me.id_especialidad = %s
                    ORDER BY nombre""", (esp,))
            for m in candidatos:
                horas = _horas_libres(m["documento"], fecha)
                if horas:                      # solo médicos con horario libre
                    m["horas"] = horas
                    medicos.append(m)
    return render_template("agenda.html", especialidades=especialidades, esp=esp,
                           fecha=fecha, medicos=medicos, hoy=date.today())


@bp.route("/citas/nueva", methods=["GET", "POST"])
@solo
def cita_nueva():
    medico = request.values.get("medico", "")
    fecha = _fecha(request.values.get("fecha"))
    info = query_one("SELECT e.nombres || ' ' || e.apellidos AS nombre FROM medico m "
                     "JOIN empleado e ON e.documento = m.documento WHERE m.documento = %s",
                     (medico,))
    if info is None or fecha is None or fecha < date.today():
        flash("Seleccione primero un médico y una fecha válidos.", "warning")
        return redirect(url_for("recepcion.agenda"))
    horas = _horas_libres(medico, fecha)
    if request.method == "POST":
        doc = request.form.get("documento", "").strip()
        hora = request.form.get("hora", "")
        tipo = request.form.get("tipo", type=int)
        if query_one("SELECT 1 AS ok FROM paciente WHERE documento = %s", (doc,)) is None:
            flash("El paciente no existe. Regístrelo primero en Pacientes.", "danger")
        elif hora not in horas:
            flash("Esa hora ya no está disponible.", "danger")
        else:
            try:
                with transaccion() as cur:
                    cur.execute(
                        """INSERT INTO atencion (fecha, hora_inicio, estado, modalidad,
                                  documento_paciente, id_tipo, documento_medico)
                           VALUES (%s, %s, 'PROGRAMADA', 'CITA', %s, %s, %s)
                           RETURNING id_atencion""",
                        (fecha, hora, doc, tipo, medico))
                    cur.execute("INSERT INTO cita (id_atencion, fecha_registro) "
                                "VALUES (%s, LOCALTIMESTAMP)", (cur.fetchone()["id_atencion"],))
                flash("Cita programada correctamente.", "success")
                deuda = _deuda(doc)
                if deuda > 0:
                    flash(f"Atención: el paciente tiene una deuda pendiente de ${deuda:,.0f}.", "warning")
                return redirect(url_for("recepcion.citas", documento=doc))
            except psycopg2.Error as e:
                flash(mensaje_error(e), "danger")
    tipos = query_all("SELECT id_tipo, nombre FROM tipo_consulta WHERE activo ORDER BY id_tipo")
    return render_template("cita_nueva.html", medico=medico, nombre_medico=info["nombre"],
                           fecha=fecha, horas=horas, tipos=tipos)


@bp.route("/citas")
@solo
def citas():
    doc = request.args.get("documento", "").strip()
    pac, filas, deuda = None, [], 0
    if doc:
        pac = query_one("SELECT documento, nombres || ' ' || apellidos AS nombre, categoria "
                        "FROM paciente WHERE documento = %s", (doc,))
        if pac is None:
            flash("No existe un paciente con ese documento.", "warning")
        else:
            filas = query_all(
                """SELECT a.id_atencion, a.fecha, a.hora_inicio, a.estado, c.motivo_cancelacion,
                          tc.nombre AS tipo, e.nombres || ' ' || e.apellidos AS medico
                     FROM atencion a
                     JOIN cita c ON c.id_atencion = a.id_atencion
                     JOIN tipo_consulta tc ON tc.id_tipo = a.id_tipo
                     JOIN empleado e ON e.documento = a.documento_medico
                    WHERE a.documento_paciente = %s
                    ORDER BY a.fecha DESC, a.hora_inicio DESC""", (doc,))
            deuda = _deuda(doc)
    return render_template("citas.html", doc=doc, pac=pac, filas=filas, deuda=deuda)


@bp.route("/citas/<int:id_atencion>/llegada", methods=["POST"])
@solo
def cita_llegada(id_atencion):
    n = execute(
        """UPDATE atencion SET estado = 'EN_CURSO'
            WHERE id_atencion = %s AND estado = 'PROGRAMADA'
              AND EXISTS (SELECT 1 FROM cita c WHERE c.id_atencion = atencion.id_atencion)""",
        (id_atencion,))
    flash("Llegada registrada: la consulta está en curso." if n
          else "No existe una reserva programada para registrar la llegada.",
          "success" if n else "danger")
    return redirect(url_for("recepcion.citas", documento=request.form.get("documento", "")))


@bp.route("/citas/<int:id_atencion>/cancelar", methods=["POST"])
@solo
def cita_cancelar(id_atencion):
    motivo = request.form.get("motivo", "").strip()
    if not motivo:
        flash("Debe indicar el motivo de la cancelación.", "danger")
    else:
        try:
            with transaccion() as cur:
                cur.execute("UPDATE atencion SET estado = 'CANCELADA' "
                            "WHERE id_atencion = %s AND estado = 'PROGRAMADA'", (id_atencion,))
                if cur.rowcount != 1:
                    raise ErrorNegocio("Solo se pueden cancelar citas en estado PROGRAMADA.")
                cur.execute("UPDATE cita SET motivo_cancelacion = %s WHERE id_atencion = %s",
                            (motivo[:200], id_atencion))
            flash("Cita cancelada. El horario quedó disponible.", "success")
        except ErrorNegocio as e:
            flash(str(e), "danger")
        except psycopg2.Error as e:
            flash(mensaje_error(e), "danger")
    return redirect(url_for("recepcion.citas", documento=request.form.get("documento", "")))


@bp.route("/citas/<int:id_atencion>/reprogramar", methods=["GET", "POST"])
@solo
def cita_reprogramar(id_atencion):
    cita = query_one(
        """SELECT a.id_atencion, a.fecha, a.hora_inicio, a.estado, a.documento_medico,
                  a.documento_paciente, e.nombres || ' ' || e.apellidos AS medico
             FROM atencion a
             JOIN cita c ON c.id_atencion = a.id_atencion
             JOIN empleado e ON e.documento = a.documento_medico
            WHERE a.id_atencion = %s""", (id_atencion,))
    if cita is None or cita["estado"] != "PROGRAMADA":
        flash("Solo se pueden reprogramar citas en estado PROGRAMADA.", "warning")
        return redirect(url_for("recepcion.citas"))
    fecha = _fecha(request.values.get("fecha"), max(cita["fecha"], date.today()))
    horas = _horas_libres(cita["documento_medico"], fecha) if fecha >= date.today() else []
    if request.method == "POST":
        hora = request.form.get("hora", "")
        if hora not in horas:
            flash("Esa hora no está disponible.", "danger")
        else:
            try:
                execute("UPDATE atencion SET fecha = %s, hora_inicio = %s "
                        "WHERE id_atencion = %s AND estado = 'PROGRAMADA'",
                        (fecha, hora, id_atencion))
                flash("Cita reprogramada.", "success")
                return redirect(url_for("recepcion.citas", documento=cita["documento_paciente"]))
            except psycopg2.Error as e:
                flash(mensaje_error(e), "danger")
    return render_template("cita_reprogramar.html", cita=cita, fecha=fecha, horas=horas,
                           hoy=date.today())

SQL_MEDICOS_AHORA = """
SELECT e.documento, e.nombres || ' ' || e.apellidos AS nombre,
       (SELECT string_agg(es.nombre, ', ')
          FROM medico_especialidad me
          JOIN especialidad es ON es.id_especialidad = me.id_especialidad
         WHERE me.documento_medico = m.documento) AS especialidades
  FROM medico m
  JOIN empleado e ON e.documento = m.documento
 WHERE EXISTS (SELECT 1 FROM horario_medico h
                WHERE h.documento_medico = m.documento
                  AND h.dia_semana = EXTRACT(ISODOW FROM CURRENT_DATE)
                  AND LOCALTIME BETWEEN h.hora_inicio AND h.hora_fin)
   AND NOT EXISTS (SELECT 1 FROM atencion a
                    WHERE a.documento_medico = m.documento AND a.estado = 'EN_CURSO')
   AND (%(esp)s::int IS NULL OR EXISTS (SELECT 1 FROM medico_especialidad me
                                         WHERE me.documento_medico = m.documento
                                           AND me.id_especialidad = %(esp)s::int))
 ORDER BY nombre
"""


@bp.route("/turnos/nuevo", methods=["GET", "POST"])
@solo
def turno_nuevo():
    esp = request.values.get("especialidad", type=int)
    disponibles = query_all(SQL_MEDICOS_AHORA, {"esp": esp})
    if request.method == "POST":
        doc = request.form.get("documento", "").strip()
        medico = request.form.get("medico", "")
        tipo = request.form.get("tipo", type=int)
        if query_one("SELECT 1 AS ok FROM paciente WHERE documento = %s", (doc,)) is None:
            flash("El paciente no existe. Regístrelo primero en Pacientes.", "danger")
        elif medico not in [m["documento"] for m in disponibles]:
            flash("Ese médico ya no está disponible.", "danger")
        else:
            try:
                with transaccion() as cur:
                    cur.execute("LOCK TABLE turno IN SHARE ROW EXCLUSIVE MODE")
                    cur.execute(
                        """SELECT COALESCE(MAX(t.num_turno), 0) + 1 AS n
                             FROM turno t JOIN atencion a ON a.id_atencion = t.id_atencion
                            WHERE a.fecha = CURRENT_DATE""")
                    n = cur.fetchone()["n"]
                    cur.execute(
                        """INSERT INTO atencion (fecha, hora_inicio, estado, modalidad,
                                  documento_paciente, id_tipo, documento_medico)
                           VALUES (CURRENT_DATE, LOCALTIME(0), 'EN_CURSO', 'TURNO', %s, %s, %s)
                           RETURNING id_atencion""", (doc, tipo, medico))
                    cur.execute("INSERT INTO turno (id_atencion, num_turno, hora_llegada) "
                                "VALUES (%s, %s, LOCALTIME(0))",
                                (cur.fetchone()["id_atencion"], n))
                flash(f"Turno asignado: número {n}.", "success")
                deuda = _deuda(doc)
                if deuda > 0:
                    flash(f"Atención: el paciente tiene una deuda pendiente de ${deuda:,.0f}.", "warning")
                return redirect(url_for("recepcion.cuentas"))
            except psycopg2.Error as e:
                flash(mensaje_error(e), "danger")
    tipos = query_all("SELECT id_tipo, nombre FROM tipo_consulta WHERE activo ORDER BY id_tipo")
    especialidades = query_all("SELECT id_especialidad, nombre FROM especialidad "
                               "WHERE activo ORDER BY nombre")
    return render_template("turno_nuevo.html", disponibles=disponibles, tipos=tipos,
                           especialidades=especialidades, esp=esp)

@bp.route("/cuentas")
@solo
def cuentas():
    filas = query_all(
        """SELECT a.id_atencion, a.fecha, a.hora_inicio, a.modalidad,
                  p.documento, p.nombres || ' ' || p.apellidos AS paciente,
                  tc.nombre AS tipo, e.nombres || ' ' || e.apellidos AS medico,
                  (SELECT COUNT(*) FROM atencion_servicio s
                    WHERE s.id_atencion = a.id_atencion) AS cargos
             FROM atencion a
             JOIN paciente p ON p.documento = a.documento_paciente
             JOIN tipo_consulta tc ON tc.id_tipo = a.id_tipo
             JOIN empleado e ON e.documento = a.documento_medico
            WHERE a.estado = 'EN_CURSO'
            ORDER BY a.fecha, a.hora_inicio""")
    servicios = query_all("SELECT id_servicio, nombre, costo_unitario FROM servicio_adicional "
                          "WHERE activo ORDER BY nombre")
    return render_template("cuentas.html", filas=filas, servicios=servicios)


@bp.route("/cuentas/<int:id_atencion>/servicio", methods=["POST"])
@solo
def cuenta_servicio(id_atencion):
    cantidad = request.form.get("cantidad", type=int) or 0
    id_servicio = request.form.get("id_servicio", type=int)
    if cantidad < 1:
        flash("La cantidad debe ser al menos 1.", "danger")
    else:
        try:
            n = execute(
                """INSERT INTO atencion_servicio
                          (id_atencion, id_servicio, fecha_hora, cantidad, valor_cobrado)
                   SELECT a.id_atencion, s.id_servicio, LOCALTIMESTAMP, %s, s.costo_unitario * %s
                     FROM atencion a, servicio_adicional s
                    WHERE a.id_atencion = %s AND a.estado = 'EN_CURSO'
                      AND s.id_servicio = %s AND s.activo""",
                (cantidad, cantidad, id_atencion, id_servicio))
            flash("Servicio cargado a la cuenta." if n
                  else "Solo se pueden cargar servicios a consultas en curso.",
                  "success" if n else "danger")
        except psycopg2.Error as e:
            flash(mensaje_error(e), "danger")
    return redirect(url_for("recepcion.cuentas"))


@bp.route("/cuentas/<int:id_atencion>/facturar", methods=["POST"])
@solo
def cuenta_facturar(id_atencion):
    try:
        with transaccion() as cur:
            cur.execute(
                """UPDATE atencion
                      SET estado = 'FINALIZADA',
                          hora_fin = GREATEST(LOCALTIME(0), hora_inicio + INTERVAL '1 minute')
                    WHERE id_atencion = %s AND estado = 'EN_CURSO'""", (id_atencion,))
            if cur.rowcount != 1:
                raise ErrorNegocio("Solo se puede facturar una consulta en curso.")
            cur.execute(
                """INSERT INTO factura (id_atencion, fecha_emision, valor_consulta, descuento, estado)
                   SELECT a.id_atencion, LOCALTIMESTAMP, tc.costo_vigente,
                          COALESCE(ec.descuento_porcentaje, 0), 'PENDIENTE'
                     FROM atencion a
                     JOIN tipo_consulta tc ON tc.id_tipo = a.id_tipo
                     LEFT JOIN convenio c ON c.documento = a.documento_paciente
                     LEFT JOIN empresa_convenio ec
                            ON ec.nit = c.nit_empresa AND ec.activo
                           AND a.fecha BETWEEN ec.vigencia_desde AND ec.vigencia_hasta
                    WHERE a.id_atencion = %s
                RETURNING num_factura""", (id_atencion,))
            num = cur.fetchone()["num_factura"]
        flash("Consulta finalizada y factura generada.", "success")
        return redirect(url_for("recepcion.factura", num=num))
    except ErrorNegocio as e:
        flash(str(e), "danger")
    except psycopg2.Error as e:
        flash(mensaje_error(e), "danger")
    return redirect(url_for("recepcion.cuentas"))


@bp.route("/facturas")
@solo
def facturas():
    estado = request.args.get("estado", "")
    if estado not in ("PENDIENTE", "PAGADA", "EN_DEUDA"):
        estado = None
    filas = query_all(
        """SELECT v.num_factura, v.fecha_emision, v.estado, v.total, v.pagado, v.saldo,
                  p.documento, p.nombres || ' ' || p.apellidos AS paciente
             FROM v_factura_resumen v
             JOIN paciente p ON p.documento = v.documento_paciente
            WHERE %(estado)s::text IS NULL OR v.estado = %(estado)s
            ORDER BY v.fecha_emision DESC""", {"estado": estado})
    return render_template("facturas.html", filas=filas, estado=estado or "")


@bp.route("/facturas/<int:num>")
@solo
def factura(num):
    f = query_one(
        """SELECT v.*, p.nombres || ' ' || p.apellidos AS paciente, tc.nombre AS tipo
             FROM v_factura_resumen v
             JOIN paciente p ON p.documento = v.documento_paciente
             JOIN atencion a ON a.id_atencion = v.id_atencion
             JOIN tipo_consulta tc ON tc.id_tipo = a.id_tipo
            WHERE v.num_factura = %s""", (num,))
    if f is None:
        flash("La factura no existe.", "warning")
        return redirect(url_for("recepcion.facturas"))
    servicios = query_all(
        """SELECT s.nombre, x.cantidad, x.valor_cobrado, x.fecha_hora
             FROM atencion_servicio x
             JOIN servicio_adicional s ON s.id_servicio = x.id_servicio
            WHERE x.id_atencion = %s ORDER BY x.fecha_hora""", (f["id_atencion"],))
    pagos = query_all("SELECT fecha, valor, metodo FROM pago WHERE num_factura = %s "
                      "ORDER BY fecha", (num,))
    return render_template("factura.html", f=f, servicios=servicios, pagos=pagos)


@bp.route("/facturas/<int:num>/pagar", methods=["POST"])
@solo
def factura_pagar(num):
    valor = _decimal(request.form.get("valor", ""))
    metodo = request.form.get("metodo", "")
    try:
        if valor is None or valor <= 0:
            raise ErrorNegocio("Ingrese un valor de pago mayor que cero.")
        if metodo not in ("EFECTIVO", "TARJETA", "TRANSFERENCIA"):
            raise ErrorNegocio("Seleccione el método de pago.")
        with transaccion() as cur:
            cur.execute("SELECT 1 FROM factura WHERE num_factura = %s FOR UPDATE", (num,))
            cur.execute("SELECT estado, saldo FROM v_factura_resumen WHERE num_factura = %s", (num,))
            f = cur.fetchone()
            if f is None:
                raise ErrorNegocio("La factura no existe.")
            if f["estado"] == "PAGADA":
                raise ErrorNegocio("La factura ya está pagada.")
            if valor > f["saldo"]:
                raise ErrorNegocio(f"El pago no puede superar el saldo (${f['saldo']:,.0f}).")
            cur.execute("INSERT INTO pago (num_factura, fecha, valor, metodo) "
                        "VALUES (%s, LOCALTIMESTAMP, %s, %s)", (num, valor, metodo))
            if valor == f["saldo"]:
                cur.execute("UPDATE factura SET estado = 'PAGADA' WHERE num_factura = %s", (num,))
        flash("Pago registrado.", "success")
    except ErrorNegocio as e:
        flash(str(e), "danger")
    except psycopg2.Error as e:
        flash(mensaje_error(e), "danger")
    return redirect(url_for("recepcion.factura", num=num))


@bp.route("/facturas/<int:num>/deuda", methods=["POST"])
@solo
def factura_deuda(num):
    n = execute("UPDATE factura SET estado = 'EN_DEUDA' "
                "WHERE num_factura = %s AND estado = 'PENDIENTE'", (num,))
    flash("Deuda registrada: el paciente se retiró sin pagar." if n
          else "Solo una factura pendiente puede pasar a deuda.", "warning" if n else "danger")
    return redirect(url_for("recepcion.factura", num=num))
