-- Salud Vital · Datos de prueba (DML) · ejecutar DESPUÉS de 01_ddl.sql
-- Base vacía
-- Contraseña de todos los usuarios demo: Salud2026*

-- Catalogos
INSERT INTO aseguradora (nombre, nit) VALUES
  ('EPS Sura',   '800000001'),
  ('Sanitas',    '800000002'),
  ('Nueva EPS',  '800000003');

INSERT INTO empresa_convenio (nit, nombre, descuento_porcentaje, vigencia_desde, vigencia_hasta) VALUES
  ('900111222', 'Industrias del Valle S.A.S.', 10.00, '2026-01-01', '2030-12-31'),
  ('900333444', 'Cooperativa Agro Tuluá',      15.00, '2026-01-01', '2030-12-31');

INSERT INTO tipo_consulta (nombre, costo_vigente) VALUES
  ('GENERAL',       50000),
  ('ESPECIALIZADA', 90000),
  ('ODONTOLOGICA',  70000),
  ('URGENCIAS',    120000);

INSERT INTO servicio_adicional (nombre, tipo, costo_unitario) VALUES
  ('Hemograma completo',       'LABORATORIO',  25000),
  ('Radiografía de tórax',     'RAYOS_X',      60000),
  ('Sesión de fisioterapia',   'FISIOTERAPIA', 45000),
  ('Vacuna contra la influenza','VACUNACION',  38000),
  ('Perfil lipídico',          'LABORATORIO',  40000),
  ('Certificado médico',       'OTRO',         15000);

INSERT INTO especialidad (nombre) VALUES
  ('Medicina General'), ('Cardiología'), ('Odontología'), ('Pediatría');

-- Pacientes
INSERT INTO paciente (documento, nombres, apellidos, fecha_nacimiento, calle_carrera, barrio, ciudad, correo, categoria) VALUES
  ('1001', 'Carlos',  'Ríos',     '1985-03-14', 'Cra 25 # 10-20',  'Centro',     'Tuluá', 'carlos.rios@correo.com',  'AFILIADO'),
  ('1002', 'María',   'Gómez',    '1992-07-02', 'Calle 30 # 5-18', 'Alvernia',   'Tuluá', 'maria.gomez@correo.com',  'AFILIADO'),
  ('1003', 'Pedro',   'Salazar',  '1978-11-23', 'Cra 40 # 22-35',  'Fátima',     'Tuluá', NULL,                      'PARTICULAR'),
  ('1004', 'Laura',   'Ortiz',    '2001-01-30', 'Calle 12 # 8-40', NULL,         'Buga',  'laura.ortiz@correo.com',  'PARTICULAR'),
  ('1005', 'Andrés',  'Cruz',     '1989-09-09', 'Cra 19 # 33-12',  'La Graciela','Tuluá', 'andres.cruz@correo.com',  'CONVENIO');
INSERT INTO paciente (documento, nombres, apellidos, fecha_nacimiento, calle_carrera, barrio, ciudad, categoria, documento_responsable, parentesco) VALUES
  ('1006', 'Sofía',   'Cruz',     '2015-05-17', 'Cra 19 # 33-12',  'La Graciela','Tuluá', 'CONVENIO', '1005', 'Hija');

INSERT INTO paciente_telefono VALUES
  ('1001','3101234567'), ('1002','3109876543'), ('1002','3205551122'),
  ('1003','3157778899'), ('1004','3001112233'), ('1005','3182223344'), ('1006','3182223344');

INSERT INTO afiliado   VALUES ('1001','AF-1001',1), ('1002','AF-1002',2);
INSERT INTO particular VALUES ('1003'), ('1004');
INSERT INTO convenio   VALUES ('1005','BEN-001','900111222'), ('1006','BEN-002','900111222');

-- Empleados
INSERT INTO empleado (documento, nombres, apellidos, correo, fecha_ingreso, tipo_empleado) VALUES
  ('2001','Ana',     'Restrepo', 'admin@saludvital.co',   '2020-02-01','ADMINISTRADOR'),
  ('2002','Jorge',   'Martínez', 'direccion@saludvital.co','2018-06-15','DIRECTOR'),
  ('2003','Diana',   'Vélez',    'recepcion1@saludvital.co','2022-03-10','RECEPCIONISTA'),
  ('2004','Camilo',  'Prado',    'recepcion2@saludvital.co','2023-08-21','RECEPCIONISTA'),
  ('3001','Luisa',   'Herrera',  NULL, '2019-01-07','MEDICO'),
  ('3002','Ricardo', 'Mejía',    NULL, '2017-04-03','MEDICO'),
  ('3003','Paula',   'Londoño',  NULL, '2021-09-13','MEDICO'),
  ('3004','Felipe',  'Aguirre',  NULL, '2020-11-02','MEDICO');

INSERT INTO empleado_telefono VALUES ('2001','3112223344'), ('3001','3123334455'), ('3002','3134445566');
INSERT INTO administrador  VALUES ('2001');
INSERT INTO director       VALUES ('2002');
INSERT INTO recepcionista  VALUES ('2003'), ('2004');
INSERT INTO medico (documento, registro_medico, ejerce_desde) VALUES
  ('3001','RM-0001','2012-01-15'),
  ('3002','RM-0002','2008-03-01'),
  ('3003','RM-0003','2018-06-20'),
  ('3004','RM-0004','2015-02-10');

INSERT INTO supervisa VALUES ('3003','3001','2021-10-01','Consulta general supervisada');

INSERT INTO medico_especialidad VALUES (3001,1),(3002,2),(3003,1),(3003,4),(3004,3);

-- Horarios: lunes a viernes, mañana y tarde
INSERT INTO horario_medico (documento_medico, dia_semana, hora_inicio, hora_fin)
SELECT m.documento, d, h.ini, h.fin
FROM medico m
CROSS JOIN generate_series(1,5) AS d
CROSS JOIN (VALUES ('08:00'::time,'12:00'::time), ('14:00'::time,'18:00'::time)) AS h(ini, fin);

-- Credenciales (solo perfiles con acceso a la aplicación)
INSERT INTO credencial_acceso (documento, password_hash) VALUES
  ('2001','$2b$12$zVuqiJPXc23k6eDVk39pyePPBUYOI7GlW2iVkLXurjoO/uSdrw4U2'), ('2002','$2b$12$zVuqiJPXc23k6eDVk39pyePPBUYOI7GlW2iVkLXurjoO/uSdrw4U2'), ('2003','$2b$12$zVuqiJPXc23k6eDVk39pyePPBUYOI7GlW2iVkLXurjoO/uSdrw4U2'), ('2004','$2b$12$zVuqiJPXc23k6eDVk39pyePPBUYOI7GlW2iVkLXurjoO/uSdrw4U2');

-- Atenciones 
INSERT INTO atencion (fecha, hora_inicio, hora_fin, estado, modalidad, documento_paciente, id_tipo, documento_medico) VALUES
  ('2026-11-10','08:00','08:30','FINALIZADA','CITA', '1001',1,'3001'),  -- 1
  ('2026-11-10','09:00','09:45','FINALIZADA','CITA', '1002',2,'3002'),  -- 2
  ('2026-11-12','10:00',NULL,   'CANCELADA', 'CITA', '1003',1,'3001'),  -- 3
  ('2026-11-15','08:30','09:15','FINALIZADA','TURNO','1004',4,'3003'),  -- 4
  ('2026-12-02','09:00','09:40','FINALIZADA','CITA', '1005',3,'3004'),  -- 5
  ('2026-12-05','14:00','15:00','FINALIZADA','CITA', '1006',2,'3002'),  -- 6
  ('2026-12-10','10:00',NULL,   'NO_ASISTIO','CITA', '1001',1,'3001'),  -- 7
  ('2026-12-21','08:00',NULL,   'PROGRAMADA','CITA', '1002',2,'3002'),  -- 8
  ('2026-12-22','09:00',NULL,   'PROGRAMADA','CITA', '1003',1,'3001'),  -- 9
  ('2026-12-18','11:00',NULL,   'EN_CURSO',  'CITA', '1004',1,'3001'),  -- 10
  ('2026-12-18','08:00',NULL,   'EN_CURSO',  'TURNO','1005',4,'3003');  -- 11

INSERT INTO cita (id_atencion, fecha_registro, motivo_cancelacion) VALUES
  (1,'2026-11-05 10:00',NULL), (2,'2026-11-05 10:05',NULL),
  (3,'2026-11-08 09:00','El paciente no puede asistir'),
  (5,'2026-11-28 15:00',NULL), (6,'2026-12-01 11:30',NULL),
  (7,'2026-12-03 08:15',NULL), (8,'2026-12-15 16:00',NULL),
  (9,'2026-12-16 09:30',NULL), (10,'2026-12-17 14:00',NULL);

INSERT INTO turno (id_atencion, num_turno, hora_llegada) VALUES
  (4,1,'08:20'), (11,1,'07:55');

-- Servicios adicionales cargados 
INSERT INTO atencion_servicio (id_atencion, id_servicio, fecha_hora, cantidad, valor_cobrado) VALUES
  (1,1,'2026-11-10 08:40',1,25000),
  (2,5,'2026-11-10 09:40',1,40000),
  (4,2,'2026-11-15 09:00',1,60000),
  (5,1,'2026-12-02 09:30',1,25000),
  (6,3,'2026-12-05 14:50',2,90000),
  (11,1,'2026-12-18 08:30',1,25000);

-- Facturas 
INSERT INTO factura (id_atencion, fecha_emision, valor_consulta, descuento, estado) VALUES
  (1,'2026-11-10 08:50', 50000, 0,  'PAGADA'),
  (2,'2026-11-10 09:50', 90000, 0,  'PAGADA'),
  (4,'2026-11-15 09:20',120000, 0,  'EN_DEUDA'),
  (5,'2026-12-02 09:45', 70000, 10, 'PAGADA'),
  (6,'2026-12-05 15:05', 90000, 10, 'EN_DEUDA');

INSERT INTO pago (num_factura, fecha, valor, metodo) VALUES
  (1,'2026-11-10 08:55', 75000,'EFECTIVO'),
  (2,'2026-11-10 09:55',130000,'TARJETA'),
  (4,'2026-12-02 09:50', 85500,'TRANSFERENCIA'),
  (5,'2026-12-05 15:10', 60000,'EFECTIVO');
