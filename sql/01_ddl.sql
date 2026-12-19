CREATE EXTENSION IF NOT EXISTS btree_gist;
CREATE TYPE timerange AS RANGE (subtype = time);


--1. Catalogos y entidades

CREATE TABLE aseguradora (
    id_aseguradora INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre         VARCHAR(100) NOT NULL,
    nit            VARCHAR(20)  NOT NULL UNIQUE,
    activo         BOOLEAN      NOT NULL DEFAULT TRUE
);

CREATE TABLE empresa_convenio (
    nit                  VARCHAR(20)  PRIMARY KEY,
    nombre               VARCHAR(100) NOT NULL,
    descuento_porcentaje NUMERIC(5,2) NOT NULL
        CHECK (descuento_porcentaje BETWEEN 0 AND 100),
    vigencia_desde       DATE         NOT NULL,
    vigencia_hasta       DATE         NOT NULL,
    activo               BOOLEAN      NOT NULL DEFAULT TRUE,
    CONSTRAINT ck_convenio_vigencia CHECK (vigencia_hasta >= vigencia_desde)
);

CREATE TABLE tipo_consulta (
    id_tipo        SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre         VARCHAR(40)   NOT NULL UNIQUE,
    costo_vigente  NUMERIC(12,2) NOT NULL CHECK (costo_vigente >= 0),
    activo         BOOLEAN       NOT NULL DEFAULT TRUE
);

CREATE TABLE servicio_adicional (
    id_servicio    INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre         VARCHAR(100)  NOT NULL UNIQUE,
    tipo           VARCHAR(20)   NOT NULL
        CHECK (tipo IN ('LABORATORIO','RAYOS_X','FISIOTERAPIA','VACUNACION','OTRO')),
    costo_unitario NUMERIC(12,2) NOT NULL CHECK (costo_unitario >= 0),
    activo         BOOLEAN       NOT NULL DEFAULT TRUE
);

CREATE TABLE especialidad (
    id_especialidad SMALLINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre          VARCHAR(80) NOT NULL UNIQUE,
    activo          BOOLEAN     NOT NULL DEFAULT TRUE
);

-- 2. Pacientes

CREATE TABLE paciente (
    documento             VARCHAR(20) PRIMARY KEY,
    nombres               VARCHAR(80)  NOT NULL,
    apellidos             VARCHAR(80)  NOT NULL,
    fecha_nacimiento      DATE         NOT NULL
        CHECK (fecha_nacimiento <= CURRENT_DATE),
    calle_carrera         VARCHAR(100) NOT NULL,
    barrio                VARCHAR(60),
    ciudad                VARCHAR(60)  NOT NULL,
    correo                VARCHAR(100) UNIQUE,
    categoria             VARCHAR(12)  NOT NULL
        CHECK (categoria IN ('AFILIADO','PARTICULAR','CONVENIO')),
    documento_responsable VARCHAR(20),
    parentesco            VARCHAR(30),
    CONSTRAINT fk_paciente_responsable FOREIGN KEY (documento_responsable)
        REFERENCES paciente (documento) ON DELETE RESTRICT,
    CONSTRAINT ck_paciente_no_autoresponsable
        CHECK (documento_responsable <> documento),
    CONSTRAINT ck_paciente_parentesco
        CHECK ((documento_responsable IS NULL) = (parentesco IS NULL))
);

CREATE TABLE paciente_telefono (
    documento VARCHAR(20) NOT NULL,
    telefono  VARCHAR(20) NOT NULL,
    PRIMARY KEY (documento, telefono),
    FOREIGN KEY (documento) REFERENCES paciente (documento) ON DELETE CASCADE
);

CREATE TABLE afiliado (
    documento         VARCHAR(20) PRIMARY KEY,
    numero_afiliacion VARCHAR(30) NOT NULL,
    id_aseguradora    INTEGER     NOT NULL,
    FOREIGN KEY (documento) REFERENCES paciente (documento) ON DELETE CASCADE,
    FOREIGN KEY (id_aseguradora) REFERENCES aseguradora (id_aseguradora)
        ON DELETE RESTRICT,
    CONSTRAINT uq_afiliado_aseguradora_numero
        UNIQUE (id_aseguradora, numero_afiliacion)
);

CREATE TABLE particular (
    documento VARCHAR(20) PRIMARY KEY,
    FOREIGN KEY (documento) REFERENCES paciente (documento) ON DELETE CASCADE
);

CREATE TABLE convenio (
    documento           VARCHAR(20) PRIMARY KEY,
    codigo_beneficiario VARCHAR(30) NOT NULL,
    nit_empresa         VARCHAR(20) NOT NULL,
    FOREIGN KEY (documento) REFERENCES paciente (documento) ON DELETE CASCADE,
    FOREIGN KEY (nit_empresa) REFERENCES empresa_convenio (nit)
        ON DELETE RESTRICT,
    CONSTRAINT uq_convenio_empresa_codigo UNIQUE (nit_empresa, codigo_beneficiario)
);

-- 3. Empleados

CREATE TABLE empleado (
    documento     VARCHAR(20) PRIMARY KEY,
    nombres       VARCHAR(80)  NOT NULL,
    apellidos     VARCHAR(80)  NOT NULL,
    correo        VARCHAR(100) UNIQUE,
    fecha_ingreso DATE         NOT NULL,
    tipo_empleado VARCHAR(15)  NOT NULL
        CHECK (tipo_empleado IN ('MEDICO','RECEPCIONISTA','ADMINISTRADOR','DIRECTOR'))
);

CREATE TABLE empleado_telefono (
    documento VARCHAR(20) NOT NULL,
    telefono  VARCHAR(20) NOT NULL,
    PRIMARY KEY (documento, telefono),
    FOREIGN KEY (documento) REFERENCES empleado (documento) ON DELETE CASCADE
);

CREATE TABLE medico (
    documento       VARCHAR(20) PRIMARY KEY,
    registro_medico VARCHAR(20) NOT NULL UNIQUE,
    ejerce_desde    DATE        NOT NULL CHECK (ejerce_desde <= CURRENT_DATE),
    FOREIGN KEY (documento) REFERENCES empleado (documento) ON DELETE CASCADE
);

CREATE TABLE recepcionista (
    documento VARCHAR(20) PRIMARY KEY,
    FOREIGN KEY (documento) REFERENCES empleado (documento) ON DELETE CASCADE
);

CREATE TABLE administrador (
    documento VARCHAR(20) PRIMARY KEY,
    FOREIGN KEY (documento) REFERENCES empleado (documento) ON DELETE CASCADE
);

CREATE TABLE director (
    documento VARCHAR(20) PRIMARY KEY,
    FOREIGN KEY (documento) REFERENCES empleado (documento) ON DELETE CASCADE
);

CREATE TABLE supervisa (
    documento_supervisado VARCHAR(20) PRIMARY KEY,
    documento_supervisor  VARCHAR(20)  NOT NULL,
    fecha_inicio          DATE         NOT NULL,
    procedimiento         VARCHAR(100) NOT NULL,
    FOREIGN KEY (documento_supervisado) REFERENCES medico (documento)
        ON DELETE RESTRICT,
    FOREIGN KEY (documento_supervisor) REFERENCES medico (documento)
        ON DELETE RESTRICT,
    CONSTRAINT ck_supervisa_distintos
        CHECK (documento_supervisor <> documento_supervisado)
);

CREATE TABLE medico_especialidad (
    documento_medico VARCHAR(20) NOT NULL,
    id_especialidad  SMALLINT    NOT NULL,
    PRIMARY KEY (documento_medico, id_especialidad),
    FOREIGN KEY (documento_medico) REFERENCES medico (documento)
        ON DELETE CASCADE,
    FOREIGN KEY (id_especialidad) REFERENCES especialidad (id_especialidad)
        ON DELETE RESTRICT
);

CREATE TABLE horario_medico (
    documento_medico VARCHAR(20) NOT NULL,
    dia_semana       SMALLINT    NOT NULL CHECK (dia_semana BETWEEN 1 AND 7),
    hora_inicio      TIME        NOT NULL,
    hora_fin         TIME        NOT NULL,
    PRIMARY KEY (documento_medico, dia_semana, hora_inicio),
    FOREIGN KEY (documento_medico) REFERENCES medico (documento)
        ON DELETE CASCADE,
    CONSTRAINT ck_horario_horas CHECK (hora_fin > hora_inicio),
    CONSTRAINT ex_horario_sin_traslape EXCLUDE USING gist (
        documento_medico WITH =,
        dia_semana       WITH =,
        timerange(hora_inicio, hora_fin) WITH &&
    )
);
CREATE TABLE credencial_acceso (
    documento     VARCHAR(20) PRIMARY KEY,
    password_hash VARCHAR(255) NOT NULL,
    activo        BOOLEAN      NOT NULL DEFAULT TRUE,
    ultimo_acceso TIMESTAMP,
    FOREIGN KEY (documento) REFERENCES empleado (documento) ON DELETE CASCADE
);
-- 4. Atenciones, servicios y facturacion

CREATE TABLE atencion (
    id_atencion        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fecha              DATE        NOT NULL,
    hora_inicio        TIME        NOT NULL,
    hora_fin           TIME,
    estado             VARCHAR(15) NOT NULL
        CHECK (estado IN ('PROGRAMADA','EN_CURSO','FINALIZADA','CANCELADA','NO_ASISTIO')),
    modalidad          VARCHAR(5)  NOT NULL CHECK (modalidad IN ('CITA','TURNO')),
    documento_paciente VARCHAR(20) NOT NULL,
    id_tipo            SMALLINT    NOT NULL,
    documento_medico   VARCHAR(20) NOT NULL,
    FOREIGN KEY (documento_paciente) REFERENCES paciente (documento)
        ON DELETE RESTRICT,
    FOREIGN KEY (id_tipo) REFERENCES tipo_consulta (id_tipo)
        ON DELETE RESTRICT,
    FOREIGN KEY (documento_medico) REFERENCES medico (documento)
        ON DELETE RESTRICT,
    CONSTRAINT ck_atencion_horas CHECK (hora_fin > hora_inicio)
);
CREATE UNIQUE INDEX uq_atencion_medico_horario_activo
    ON atencion (documento_medico, fecha, hora_inicio)
    WHERE estado <> 'CANCELADA';

CREATE TABLE cita (
    id_atencion        BIGINT PRIMARY KEY,
    fecha_registro     TIMESTAMP NOT NULL,
    motivo_cancelacion VARCHAR(200),
    FOREIGN KEY (id_atencion) REFERENCES atencion (id_atencion)
        ON DELETE CASCADE
);

CREATE TABLE turno (
    id_atencion  BIGINT PRIMARY KEY,
    num_turno    INTEGER NOT NULL CHECK (num_turno > 0),
    hora_llegada TIME    NOT NULL,
    FOREIGN KEY (id_atencion) REFERENCES atencion (id_atencion)
        ON DELETE CASCADE
);

CREATE TABLE atencion_servicio (
    id_atencion   BIGINT        NOT NULL,
    id_servicio   INTEGER       NOT NULL,
    fecha_hora    TIMESTAMP     NOT NULL,
    cantidad      INTEGER       NOT NULL CHECK (cantidad > 0),
    valor_cobrado NUMERIC(12,2) NOT NULL CHECK (valor_cobrado >= 0),
    PRIMARY KEY (id_atencion, id_servicio, fecha_hora),
    FOREIGN KEY (id_atencion) REFERENCES atencion (id_atencion)
        ON DELETE CASCADE,
    FOREIGN KEY (id_servicio) REFERENCES servicio_adicional (id_servicio)
        ON DELETE RESTRICT
);

CREATE TABLE factura (
    num_factura    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_atencion    BIGINT        NOT NULL UNIQUE,
    fecha_emision  TIMESTAMP     NOT NULL,
    valor_consulta NUMERIC(12,2) NOT NULL CHECK (valor_consulta >= 0),
    descuento      NUMERIC(5,2)  NOT NULL DEFAULT 0
        CHECK (descuento BETWEEN 0 AND 100),
    estado         VARCHAR(10)   NOT NULL
        CHECK (estado IN ('PENDIENTE','PAGADA','EN_DEUDA')),
    FOREIGN KEY (id_atencion) REFERENCES atencion (id_atencion)
        ON DELETE RESTRICT
);

CREATE TABLE pago (
    id_pago     BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    num_factura BIGINT        NOT NULL,
    fecha       TIMESTAMP     NOT NULL,
    valor       NUMERIC(12,2) NOT NULL CHECK (valor > 0),
    metodo      VARCHAR(15)   NOT NULL
        CHECK (metodo IN ('EFECTIVO','TARJETA','TRANSFERENCIA')),
    FOREIGN KEY (num_factura) REFERENCES factura (num_factura)
        ON DELETE RESTRICT
);

-- 5. Indices de apoyo

CREATE INDEX ix_atencion_paciente     ON atencion (documento_paciente, fecha);
CREATE INDEX ix_atencion_medico_fecha ON atencion (documento_medico, fecha);
CREATE INDEX ix_atencion_tipo         ON atencion (id_tipo);
CREATE INDEX ix_atencion_servicio_svc ON atencion_servicio (id_servicio);
CREATE INDEX ix_pago_factura          ON pago (num_factura);
CREATE INDEX ix_factura_estado        ON factura (estado);
CREATE INDEX ix_medico_esp_especialidad ON medico_especialidad (id_especialidad);

-- 6. Triggers
CREATE OR REPLACE FUNCTION fn_validar_subtipo() RETURNS TRIGGER AS $$
DECLARE
    v_actual TEXT;
BEGIN
    EXECUTE format('SELECT %I::text FROM %I WHERE %I = %L',
                   TG_ARGV[2], TG_ARGV[0], TG_ARGV[1],
                   to_jsonb(NEW) ->> TG_ARGV[1])
       INTO v_actual;
    IF v_actual IS DISTINCT FROM TG_ARGV[3] THEN
        RAISE EXCEPTION 'La fila de % no es coherente: % debe ser % (actual: %)',
            TG_TABLE_NAME, TG_ARGV[2], TG_ARGV[3], COALESCE(v_actual, 'NULL');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_afiliado_subtipo BEFORE INSERT OR UPDATE ON afiliado
    FOR EACH ROW EXECUTE FUNCTION fn_validar_subtipo('paciente','documento','categoria','AFILIADO');
CREATE TRIGGER trg_particular_subtipo BEFORE INSERT OR UPDATE ON particular
    FOR EACH ROW EXECUTE FUNCTION fn_validar_subtipo('paciente','documento','categoria','PARTICULAR');
CREATE TRIGGER trg_convenio_subtipo BEFORE INSERT OR UPDATE ON convenio
    FOR EACH ROW EXECUTE FUNCTION fn_validar_subtipo('paciente','documento','categoria','CONVENIO');

CREATE TRIGGER trg_medico_subtipo BEFORE INSERT OR UPDATE ON medico
    FOR EACH ROW EXECUTE FUNCTION fn_validar_subtipo('empleado','documento','tipo_empleado','MEDICO');
CREATE TRIGGER trg_recepcionista_subtipo BEFORE INSERT OR UPDATE ON recepcionista
    FOR EACH ROW EXECUTE FUNCTION fn_validar_subtipo('empleado','documento','tipo_empleado','RECEPCIONISTA');
CREATE TRIGGER trg_administrador_subtipo BEFORE INSERT OR UPDATE ON administrador
    FOR EACH ROW EXECUTE FUNCTION fn_validar_subtipo('empleado','documento','tipo_empleado','ADMINISTRADOR');
CREATE TRIGGER trg_director_subtipo BEFORE INSERT OR UPDATE ON director
    FOR EACH ROW EXECUTE FUNCTION fn_validar_subtipo('empleado','documento','tipo_empleado','DIRECTOR');

CREATE TRIGGER trg_cita_subtipo BEFORE INSERT OR UPDATE ON cita
    FOR EACH ROW EXECUTE FUNCTION fn_validar_subtipo('atencion','id_atencion','modalidad','CITA');
CREATE TRIGGER trg_turno_subtipo BEFORE INSERT OR UPDATE ON turno
    FOR EACH ROW EXECUTE FUNCTION fn_validar_subtipo('atencion','id_atencion','modalidad','TURNO');
CREATE OR REPLACE FUNCTION fn_validar_motivo_cancelacion() RETURNS TRIGGER AS $$
DECLARE
    v_estado VARCHAR(15);
BEGIN
    SELECT estado INTO v_estado FROM atencion WHERE id_atencion = NEW.id_atencion;
    IF NEW.motivo_cancelacion IS NOT NULL AND v_estado <> 'CANCELADA' THEN
        RAISE EXCEPTION 'Solo una atención CANCELADA puede tener motivo de cancelación';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_cita_motivo BEFORE INSERT OR UPDATE ON cita
    FOR EACH ROW EXECUTE FUNCTION fn_validar_motivo_cancelacion();

CREATE OR REPLACE FUNCTION fn_validar_num_turno() RETURNS TRIGGER AS $$
DECLARE
    v_fecha DATE;
BEGIN
    SELECT fecha INTO v_fecha FROM atencion WHERE id_atencion = NEW.id_atencion;
    IF EXISTS (
        SELECT 1
          FROM turno t
          JOIN atencion a ON a.id_atencion = t.id_atencion
         WHERE a.fecha = v_fecha
           AND t.num_turno = NEW.num_turno
           AND t.id_atencion <> NEW.id_atencion
    ) THEN
        RAISE EXCEPTION 'El turno % ya existe para la fecha %', NEW.num_turno, v_fecha;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_turno_numero BEFORE INSERT OR UPDATE ON turno
    FOR EACH ROW EXECUTE FUNCTION fn_validar_num_turno();
CREATE OR REPLACE FUNCTION fn_validar_supervision() RETURNS TRIGGER AS $$
DECLARE
    v_desde_supervisor  DATE;
    v_desde_supervisado DATE;
BEGIN
    SELECT ejerce_desde INTO v_desde_supervisor
      FROM medico WHERE documento = NEW.documento_supervisor;
    SELECT ejerce_desde INTO v_desde_supervisado
      FROM medico WHERE documento = NEW.documento_supervisado;
    IF v_desde_supervisor >= v_desde_supervisado THEN
        RAISE EXCEPTION 'El supervisor debe tener más experiencia que el supervisado';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_supervisa_experiencia BEFORE INSERT OR UPDATE ON supervisa
    FOR EACH ROW EXECUTE FUNCTION fn_validar_supervision();
CREATE VIEW v_factura_resumen AS
SELECT f.num_factura,
       f.id_atencion,
       f.fecha_emision,
       f.estado,
       f.valor_consulta,
       f.descuento,
       a.documento_paciente,
       COALESCE(sv.total_servicios, 0)                                   AS total_servicios,
       f.valor_consulta + COALESCE(sv.total_servicios, 0)                AS subtotal,
       ROUND((f.valor_consulta + COALESCE(sv.total_servicios, 0))
             * (1 - f.descuento / 100), 2)                               AS total,
       COALESCE(pg.pagado, 0)                                            AS pagado,
       ROUND((f.valor_consulta + COALESCE(sv.total_servicios, 0))
             * (1 - f.descuento / 100), 2) - COALESCE(pg.pagado, 0)      AS saldo
  FROM factura f
  JOIN atencion a ON a.id_atencion = f.id_atencion
  LEFT JOIN (SELECT id_atencion, SUM(valor_cobrado) AS total_servicios
               FROM atencion_servicio GROUP BY id_atencion) sv
         ON sv.id_atencion = f.id_atencion
  LEFT JOIN (SELECT num_factura, SUM(valor) AS pagado
               FROM pago GROUP BY num_factura) pg
         ON pg.num_factura = f.num_factura;
