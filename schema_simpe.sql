-- =============================================================================
-- SIMPE — Base de datos lista para importar (XAMPP / phpMyAdmin)
--
-- USO: Importar este archivo completo en phpMyAdmin (reemplaza simpe_db si existe).
--
-- Credenciales de prueba (usuarios demo):
--   Correo admin:     admin@simpe-demo.edu
--   Correo psicólogo: psicologo@simpe-demo.edu
--   Contraseña:       Simpe2026!
--
-- La app lee SIMPE_AES_KEY del archivo .env (misma clave que en .env.example).
-- =============================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;
DROP DATABASE IF EXISTS simpe_db;
SET FOREIGN_KEY_CHECKS = 1;

CREATE DATABASE simpe_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE simpe_db;

CREATE TABLE instituciones (
  id              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  nombre          VARCHAR(200) NOT NULL,
  tipo            ENUM('institucion_educativa', 'empresa') NOT NULL,
  nit             VARCHAR(30) NULL,
  activa          TINYINT(1) NOT NULL DEFAULT 1,
  creada_en       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_instituciones_nombre_tipo (nombre, tipo)
) ENGINE=InnoDB;

CREATE TABLE usuarios (
  id                  INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  nombre_completo     VARCHAR(150) NOT NULL,
  correo_electronico  VARCHAR(191) NOT NULL,
  contrasena_hash     VARCHAR(255) NOT NULL,
  rol                 ENUM('Administrador', 'Psicologo') NOT NULL,
  institucion_id      INT UNSIGNED NOT NULL,
  activo              TINYINT(1) NOT NULL DEFAULT 1,
  ultimo_acceso_en    DATETIME NULL,
  creado_en           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  actualizado_en      DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_usuarios_correo (correo_electronico),
  KEY idx_usuarios_institucion (institucion_id),
  CONSTRAINT fk_usuarios_institucion
    FOREIGN KEY (institucion_id) REFERENCES instituciones (id)
) ENGINE=InnoDB;

CREATE TABLE invitados (
  id                          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  codigo_publico              VARCHAR(32) NOT NULL,
  institucion_id              INT UNSIGNED NOT NULL,
  nombre_completo_cifrado     TEXT NOT NULL,
  correo_electronico_cifrado  TEXT NULL,
  documento_cifrado           TEXT NULL,
  telefono_cifrado            TEXT NULL,
  genero                      VARCHAR(30) NULL,
  edad                        TINYINT UNSIGNED NOT NULL,
  fecha_nacimiento              DATE NULL,
  entorno                     ENUM('institucion_educativa', 'empresa') NOT NULL,
  institucion_texto           VARCHAR(200) NULL,
  grado                       VARCHAR(80) NULL,
  cargo                       VARCHAR(120) NULL,
  area                        VARCHAR(120) NULL,
  barrio                      VARCHAR(120) NULL,
  consentimiento_padre_recibido TINYINT(1) NOT NULL DEFAULT 0,
  consentimiento_padre_actualizado_en DATETIME NULL,
  fecha_registro              DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  actualizado_en              DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_invitados_codigo (codigo_publico),
  KEY idx_invitados_institucion (institucion_id),
  KEY idx_invitados_entorno_edad (entorno, edad),
  CONSTRAINT fk_invitados_institucion
    FOREIGN KEY (institucion_id) REFERENCES instituciones (id)
) ENGINE=InnoDB;

CREATE TABLE evaluaciones (
  id                            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  invitado_id                   INT UNSIGNED NULL,
  institucion_id                INT UNSIGNED NOT NULL,
  edad                          TINYINT UNSIGNED NOT NULL,
  entorno                       ENUM('institucion_educativa', 'empresa') NOT NULL,
  respuestas_likert             JSON NOT NULL,
  puntaje_total                 SMALLINT NOT NULL,
  nivel_riesgo_cifrado          TEXT NOT NULL,
  requiere_seguimiento          TINYINT(1) NOT NULL DEFAULT 0,
  analisis_json                 JSON NOT NULL,
  acepto_tratamiento_respuestas TINYINT(1) NOT NULL DEFAULT 0,
  fecha_creacion                DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  KEY idx_eval_fecha (fecha_creacion),
  KEY idx_eval_entorno_fecha (entorno, fecha_creacion),
  KEY idx_eval_invitado (invitado_id),
  KEY idx_eval_institucion (institucion_id),
  CONSTRAINT fk_eval_invitado
    FOREIGN KEY (invitado_id) REFERENCES invitados (id) ON DELETE SET NULL,
  CONSTRAINT fk_eval_institucion
    FOREIGN KEY (institucion_id) REFERENCES instituciones (id)
) ENGINE=InnoDB;

CREATE TABLE invitaciones_consentimiento (
  id                        INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  nombre_menor_cifrado      TEXT NOT NULL,
  correo_acudiente_cifrado  TEXT NOT NULL,
  firmado                   TINYINT(1) NOT NULL DEFAULT 0,
  institucion_id            INT UNSIGNED NOT NULL DEFAULT 1,
  invitado_id               INT UNSIGNED NULL,
  enviado_por               VARCHAR(150) NOT NULL,
  enviado_en                DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  actualizado_en            DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  KEY idx_inv_consent_fecha (enviado_en),
  KEY idx_inv_consent_invitado (invitado_id),
  CONSTRAINT fk_inv_consent_inst
    FOREIGN KEY (institucion_id) REFERENCES instituciones (id),
  CONSTRAINT fk_inv_consent_inv
    FOREIGN KEY (invitado_id) REFERENCES invitados (id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE consentimientos_informados (
  id                            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  invitado_id                   INT UNSIGNED NULL,
  evaluacion_id                 INT UNSIGNED NULL,
  institucion_id                INT UNSIGNED NOT NULL,
  tipo                          ENUM(
    'previo_evaluacion',
    'cuestionario',
    'registro_datos_invitado',
    'padre_tutor_menor'
  ) NOT NULL,
  aceptado                      TINYINT(1) NOT NULL DEFAULT 1,
  nombre_responsable_cifrado    TEXT NULL,
  documento_responsable_cifrado TEXT NULL,
  correo_responsable_cifrado    TEXT NULL,
  parentesco                    VARCHAR(60) NULL,
  version_documento             VARCHAR(40) NOT NULL DEFAULT 'legal-v1',
  ip_origen                     VARCHAR(45) NULL,
  user_agent                    VARCHAR(255) NULL,
  registrado_en                 DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_consent_invitado (invitado_id),
  KEY idx_consent_eval (evaluacion_id),
  CONSTRAINT fk_consent_invitado
    FOREIGN KEY (invitado_id) REFERENCES invitados (id) ON DELETE SET NULL,
  CONSTRAINT fk_consent_eval
    FOREIGN KEY (evaluacion_id) REFERENCES evaluaciones (id) ON DELETE SET NULL,
  CONSTRAINT fk_consent_institucion
    FOREIGN KEY (institucion_id) REFERENCES instituciones (id)
) ENGINE=InnoDB;

CREATE TABLE registros_seguimiento (
  id                              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  invitado_id                     INT UNSIGNED NOT NULL,
  evaluacion_id                   INT UNSIGNED NULL,
  seguimiento_automatico_pausado  TINYINT(1) NOT NULL DEFAULT 0,
  cita_agendada                   TINYINT(1) NOT NULL DEFAULT 0,
  cita_agendada_en                DATETIME NULL,
  solicitud_cita_voluntaria       TINYINT(1) NOT NULL DEFAULT 0,
  envios_automaticos_json         JSON NULL,
  creado_en                       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_seguimiento_eval (evaluacion_id),
  KEY idx_seguimiento_invitado (invitado_id),
  CONSTRAINT fk_seguimiento_invitado
    FOREIGN KEY (invitado_id) REFERENCES invitados (id) ON DELETE CASCADE,
  CONSTRAINT fk_seguimiento_eval
    FOREIGN KEY (evaluacion_id) REFERENCES evaluaciones (id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE mensajes_seguimiento (
  id                      INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  registro_seguimiento_id INT UNSIGNED NOT NULL,
  texto                   TEXT NOT NULL,
  asunto                  VARCHAR(255) NOT NULL,
  email_destino_cifrado   TEXT NULL,
  automatico              TINYINT(1) NOT NULL DEFAULT 0,
  slot                    VARCHAR(20) NULL,
  enviado_por             VARCHAR(150) NOT NULL,
  envio_ok                TINYINT(1) NOT NULL DEFAULT 0,
  detalle_envio           VARCHAR(500) NULL,
  creado_en               DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_mensajes_registro (registro_seguimiento_id),
  CONSTRAINT fk_mensajes_registro
    FOREIGN KEY (registro_seguimiento_id) REFERENCES registros_seguimiento (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE recomendaciones_producto (
  id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  evaluacion_id INT UNSIGNED NULL,
  invitado_id   INT UNSIGNED NULL,
  texto         TEXT NOT NULL,
  ip_origen     VARCHAR(45) NULL,
  user_agent    VARCHAR(255) NULL,
  creado_en     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_reco_eval (evaluacion_id),
  KEY idx_reco_inv (invitado_id),
  CONSTRAINT fk_reco_eval
    FOREIGN KEY (evaluacion_id) REFERENCES evaluaciones (id) ON DELETE SET NULL,
  CONSTRAINT fk_reco_inv
    FOREIGN KEY (invitado_id) REFERENCES invitados (id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE TABLE citas_seguimiento (
  id                      INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  registro_seguimiento_id INT UNSIGNED NOT NULL,
  fecha_hora              DATETIME NOT NULL,
  modalidad               ENUM('presencial', 'virtual') NOT NULL DEFAULT 'presencial',
  notas                   VARCHAR(500) NULL,
  creado_por              VARCHAR(150) NOT NULL,
  creado_en               DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_citas_registro (registro_seguimiento_id),
  CONSTRAINT fk_citas_registro
    FOREIGN KEY (registro_seguimiento_id) REFERENCES registros_seguimiento (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE notificaciones_vistas (
  usuario_id      INT UNSIGNED NOT NULL,
  notificacion_id VARCHAR(80) NOT NULL,
  visto_en        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (usuario_id, notificacion_id),
  CONSTRAINT fk_notif_usuario
    FOREIGN KEY (usuario_id) REFERENCES usuarios (id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Instituciones demo (id 1 = educación, id 2 = empresa)
INSERT INTO instituciones (id, nombre, tipo) VALUES
  (1, 'Colegio Demo SIMPE', 'institucion_educativa'),
  (2, 'Empresa Demo SIMPE', 'empresa');

-- Contraseña: Simpe2026!
INSERT INTO usuarios (nombre_completo, correo_electronico, contrasena_hash, rol, institucion_id) VALUES
  (
    'Administrador Demo',
    'admin@simpe-demo.edu',
    '$2b$12$aV5JXoEd/6ptoIPp07KKVeIdf/i8BfY2DKLlPlqBZhdUX9nTWOBJS',
    'Administrador',
    1
  ),
  (
    'Psicóloga Demo',
    'psicologo@simpe-demo.edu',
    '$2b$12$aV5JXoEd/6ptoIPp07KKVeIdf/i8BfY2DKLlPlqBZhdUX9nTWOBJS',
    'Psicologo',
    1
  );
