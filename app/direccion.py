"""Perfil DIRECCIÓN: HU-20 a HU-23 (solo lectura)."""
from datetime import date

from flask import Blueprint, flash, render_template, request

from auth import login_required
from db import query_all, query_one

bp = Blueprint("direccion", __name__, url_prefix="/direccion")
solo = login_required("DIRECTOR")

TIPOS_SERVICIO = ["LABORATORIO", "RAYOS_X", "FISIOTERAPIA", "VACUNACION", "OTRO"]


def _fecha(texto):
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return None

@bp.route("/paciente")
@solo
def dir_paciente():
    doc = request.args.get("documento", "").strip()
    desde, hasta = _fecha(request.args.get("desde")), _fecha(request.args.get("hasta"))
    pac, filas = None, []
    if doc:
        pac = query_one("SELECT documento, nombres || ' ' || apellidos AS nombre, categoria "
                        "FROM paciente WHERE documento = %s", (doc,))
        if pac is None:
            flash("No existe un paciente con ese número de identificación.", "warning")
        else:
            filas = query_all(
                """SELECT a.fecha, a.hora_inicio, a.estado, tc.nombre AS tipo,
                          e.nombres || ' ' || e.apellidos AS medico
                     FROM atencion a
                     JOIN cita c ON c.id_atencion = a.id_atencion
                     JOIN tipo_consulta tc ON tc.id_tipo = a.id_tipo
                     JOIN empleado e ON e.documento = a.documento_medico
                    WHERE a.documento_paciente = %(doc)s
                      AND (%(desde)s::date IS NULL OR a.fecha >= %(desde)s::date)
                      AND (%(hasta)s::date IS NULL OR a.fecha <= %(hasta)s::date)
                    ORDER BY a.fecha DESC, a.hora_inicio DESC""",
                {"doc": doc, "desde": desde, "hasta": hasta})
    return render_template("dir_paciente.html", doc=doc, pac=pac, filas=filas,
                           desde=desde, hasta=hasta)

@bp.route("/oferta")
@solo
def dir_oferta():
    tipo = request.args.get("tipo") or None
    if tipo not in TIPOS_SERVICIO:
        tipo = None
    esp = request.args.get("especialidad", type=int)
    servicios = query_all(
        """SELECT nombre, tipo, costo_unitario, activo
             FROM servicio_adicional
            WHERE %(tipo)s::text IS NULL OR tipo = %(tipo)s
            ORDER BY tipo, nombre""", {"tipo": tipo})
    especialidades = query_all(
        """SELECT es.id_especialidad, es.nombre, es.activo,
                  COUNT(me.documento_medico) AS medicos
             FROM especialidad es
             LEFT JOIN medico_especialidad me ON me.id_especialidad = es.id_especialidad
            WHERE %(esp)s::int IS NULL OR es.id_especialidad = %(esp)s::int
            GROUP BY es.id_especialidad, es.nombre, es.activo
            ORDER BY es.nombre""", {"esp": esp})
    todas = query_all("SELECT id_especialidad, nombre FROM especialidad ORDER BY nombre")
    return render_template("dir_oferta.html", servicios=servicios, especialidades=especialidades,
                           todas=todas, tipo=tipo, esp=esp, tipos=TIPOS_SERVICIO)

@bp.route("/ingresos")
@solo
def dir_ingresos():
    hoy = date.today()
    anio = request.args.get("anio", type=int) or hoy.year
    mes = request.args.get("mes", type=int) or hoy.month
    if not 1 <= mes <= 12:
        mes = hoy.month
    filas = query_all(
        """SELECT s.tipo, COUNT(*) AS cargos, SUM(x.cantidad) AS unidades,
                  SUM(x.valor_cobrado) AS bruto,
                  SUM(ROUND(x.valor_cobrado * (1 - f.descuento / 100), 2)) AS neto
             FROM atencion_servicio x
             JOIN servicio_adicional s ON s.id_servicio = x.id_servicio
             JOIN factura f ON f.id_atencion = x.id_atencion
            WHERE EXTRACT(YEAR FROM x.fecha_hora) = %s
              AND EXTRACT(MONTH FROM x.fecha_hora) = %s
            GROUP BY s.tipo
            ORDER BY neto DESC""", (anio, mes))
    total = {"cargos": sum(f["cargos"] for f in filas), "bruto": sum(f["bruto"] for f in filas),
             "neto": sum(f["neto"] for f in filas)}
    return render_template("dir_ingresos.html", filas=filas, total=total, anio=anio, mes=mes)

@bp.route("/estadisticas")
@solo
def dir_estadisticas():
    hoy = date.today()
    desde = _fecha(request.args.get("desde")) or hoy.replace(day=1)
    hasta = _fecha(request.args.get("hasta")) or hoy
    p = {"desde": desde, "hasta": hasta}
    ocupacion = query_all(
        """WITH dias AS (
                SELECT d::date AS fecha
                  FROM generate_series(%(desde)s::date, %(hasta)s::date, INTERVAL '1 day') AS d),
                cap AS (
                SELECT h.documento_medico,
                       SUM(FLOOR(EXTRACT(EPOCH FROM (h.hora_fin - h.hora_inicio)) / 1800)) AS cupos
                  FROM dias JOIN horario_medico h ON h.dia_semana = EXTRACT(ISODOW FROM dias.fecha)
                 GROUP BY h.documento_medico),
                oc AS (
                SELECT documento_medico, COUNT(*) AS atenciones
                  FROM atencion
                 WHERE fecha BETWEEN %(desde)s AND %(hasta)s AND estado <> 'CANCELADA'
                 GROUP BY documento_medico)
           SELECT e.nombres || ' ' || e.apellidos AS medico,
                  COALESCE(cap.cupos, 0) AS cupos, COALESCE(oc.atenciones, 0) AS atenciones,
                  CASE WHEN COALESCE(cap.cupos, 0) > 0
                       THEN ROUND(100.0 * COALESCE(oc.atenciones, 0) / cap.cupos, 1)
                       ELSE 0 END AS ocupacion
             FROM medico m
             JOIN empleado e ON e.documento = m.documento
             LEFT JOIN cap ON cap.documento_medico = m.documento
             LEFT JOIN oc ON oc.documento_medico = m.documento
            ORDER BY ocupacion DESC, medico""", p)
    adicionales = query_all(
        """SELECT s.nombre, SUM(x.cantidad) AS unidades, SUM(x.valor_cobrado) AS ingresos
             FROM atencion_servicio x
             JOIN servicio_adicional s ON s.id_servicio = x.id_servicio
            WHERE x.fecha_hora::date BETWEEN %(desde)s AND %(hasta)s
            GROUP BY s.nombre ORDER BY unidades DESC, s.nombre LIMIT 10""", p)
    consultas = query_all(
        """SELECT tc.nombre, COUNT(*) AS atenciones
             FROM atencion a JOIN tipo_consulta tc ON tc.id_tipo = a.id_tipo
            WHERE a.fecha BETWEEN %(desde)s AND %(hasta)s AND a.estado <> 'CANCELADA'
            GROUP BY tc.nombre ORDER BY atenciones DESC, tc.nombre""", p)
    canc = query_one(
        """SELECT COUNT(*) AS agendadas,
                  COUNT(*) FILTER (WHERE estado = 'CANCELADA') AS canceladas
             FROM atencion
            WHERE modalidad = 'CITA' AND fecha BETWEEN %(desde)s AND %(hasta)s""", p)
    tasa = round(100 * canc["canceladas"] / canc["agendadas"], 1) if canc["agendadas"] else None
    return render_template("dir_estadisticas.html", desde=desde, hasta=hasta, ocupacion=ocupacion,
                           adicionales=adicionales, consultas=consultas, canc=canc, tasa=tasa)
