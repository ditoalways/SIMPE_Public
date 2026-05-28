"""Persistencia MySQL para SIMPE."""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import date, datetime
from threading import Lock
from typing import Any, Generator, Optional

import pymysql
from pymysql.cursors import DictCursor

from simpe_crypto import decrypt_text, encrypt_text, verify_password

_store_lock = Lock()

_INSTITUCION_POR_ENTORNO = {
    "institucion_educativa": int(os.getenv("SIMPE_INSTITUCION_EDUCATIVA_ID", "1")),
    "empresa": int(os.getenv("SIMPE_INSTITUCION_EMPRESA_ID", "2")),
}


def institucion_id_desde_entorno(entorno: str) -> int:
    try:
        return _INSTITUCION_POR_ENTORNO[entorno]
    except KeyError as exc:
        raise ValueError(f"Entorno no válido: {entorno}") from exc


def _db_config() -> dict[str, Any]:
    return {
        "host": os.getenv("MYSQLHOST", "127.0.0.1"),
        "port": int(os.getenv("MYSQLPORT", "3306")),
        "user": os.getenv("MYSQLUSER", "root"),
        "password": os.getenv("MYSQLPASSWORD", ""),
        "database": os.getenv("MYSQLDATABASE", "simpe_db"),
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": False,
    }


@contextmanager
def _connection() -> Generator[pymysql.connections.Connection, None, None]:
    conn = pymysql.connect(**_db_config())
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def verificar_conexion() -> None:
    with _connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            _asegurar_tabla_citas(cur)
            _asegurar_columna_solicitud_cita(cur)
            _asegurar_tabla_recomendaciones(cur)
            _asegurar_columna_consentimiento_padre(cur)
            _asegurar_tabla_invitaciones_consentimiento(cur)


def _asegurar_columna_solicitud_cita(cur: pymysql.cursors.Cursor) -> None:
    cur.execute(
        """
        SELECT COUNT(*) AS n FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'registros_seguimiento'
          AND COLUMN_NAME = 'solicitud_cita_voluntaria'
        """
    )
    if int(cur.fetchone()["n"]) == 0:
        cur.execute(
            """
            ALTER TABLE registros_seguimiento
            ADD COLUMN solicitud_cita_voluntaria TINYINT(1) NOT NULL DEFAULT 0
            AFTER cita_agendada_en
            """
        )


def _asegurar_tabla_citas(cur: pymysql.cursors.Cursor) -> None:
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS citas_seguimiento (
          id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
          registro_seguimiento_id INT UNSIGNED NOT NULL,
          fecha_hora DATETIME NOT NULL,
          modalidad ENUM('presencial', 'virtual') NOT NULL DEFAULT 'presencial',
          notas VARCHAR(500) NULL,
          creado_por VARCHAR(150) NOT NULL,
          creado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          KEY idx_citas_registro (registro_seguimiento_id)
        ) ENGINE=InnoDB
        """
    )


def _asegurar_columna_consentimiento_padre(cur: pymysql.cursors.Cursor) -> None:
    cur.execute(
        """
        SELECT COUNT(*) AS n FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = 'invitados'
          AND COLUMN_NAME = 'consentimiento_padre_recibido'
        """
    )
    if int(cur.fetchone()["n"]) == 0:
        cur.execute(
            """
            ALTER TABLE invitados
            ADD COLUMN consentimiento_padre_recibido TINYINT(1) NOT NULL DEFAULT 0
            AFTER barrio,
            ADD COLUMN consentimiento_padre_actualizado_en DATETIME NULL
            AFTER consentimiento_padre_recibido
            """
        )


def _asegurar_tabla_recomendaciones(cur: pymysql.cursors.Cursor) -> None:
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS recomendaciones_producto (
          id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
          evaluacion_id INT UNSIGNED NULL,
          invitado_id INT UNSIGNED NULL,
          texto TEXT NOT NULL,
          ip_origen VARCHAR(45) NULL,
          user_agent VARCHAR(255) NULL,
          creado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          KEY idx_reco_eval (evaluacion_id),
          KEY idx_reco_inv (invitado_id)
        ) ENGINE=InnoDB
        """
    )


def _dt_iso(value: Any) -> str:
    if isinstance(value, datetime):
        return value.replace(microsecond=0).isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    return str(value) if value is not None else ""


def _ambiente_etiqueta(entorno: str) -> str:
    if entorno == "institucion_educativa":
        return "Educación"
    if entorno == "empresa":
        return "Empresa"
    return entorno


def _split_nombre_completo(nombre: str) -> tuple[str, str]:
    partes = nombre.strip().split(None, 1)
    if not partes:
        return "", ""
    if len(partes) == 1:
        return partes[0], ""
    return partes[0], partes[1]


def invitado_a_preview(row: dict) -> dict:
    nombre = decrypt_text(row.get("nombre_completo_cifrado") or "")
    first, last = _split_nombre_completo(nombre)
    correo = decrypt_text(row.get("correo_electronico_cifrado") or "")
    documento = decrypt_text(row.get("documento_cifrado") or "")
    telefono = decrypt_text(row.get("telefono_cifrado") or "")
    entorno = row["entorno"]
    preview: dict[str, Any] = {
        "first_name": first,
        "last_name": last,
        "document": documento,
        "birth_date": _dt_iso(row.get("fecha_nacimiento")),
        "email": correo,
        "gender": row.get("genero") or "",
        "age": int(row["edad"]),
        "phone": telefono,
        "neighborhood": row.get("barrio") or "",
        "category": entorno,
        "codigo_publico": row.get("codigo_publico"),
    }
    if entorno == "institucion_educativa":
        preview["institution"] = row.get("institucion_texto") or ""
        preview["grade"] = row.get("grado") or ""
        preview["company"] = ""
        preview["position"] = ""
        preview["area"] = ""
    else:
        preview["institution"] = ""
        preview["grade"] = ""
        preview["company"] = row.get("institucion_texto") or ""
        preview["position"] = row.get("cargo") or ""
        preview["area"] = row.get("area") or ""
    return preview


def _row_a_evaluacion(row: dict) -> dict:
    analisis = row.get("analisis_json")
    if isinstance(analisis, str):
        analisis = json.loads(analisis)
    nivel_id = decrypt_text(row.get("nivel_riesgo_cifrado") or "")
    global_info = (analisis or {}).get("global") or {}
    return {
        "id": str(row["id"]),
        "fecha": _dt_iso(row["fecha_creacion"]),
        "edad": int(row["edad"]),
        "ambiente": row["entorno"],
        "ambiente_etiqueta": _ambiente_etiqueta(row["entorno"]),
        "total": int(row["puntaje_total"]),
        "nivel": global_info.get("nivel", ""),
        "nivel_id": nivel_id or global_info.get("nivel_id", ""),
        "requiere_seguimiento": bool(row["requiere_seguimiento"]),
        "caso_psicologico": ((analisis or {}).get("caso_psicologico") or "").strip(),
        "analisis": analisis or {},
        "acepto_tratamiento_respuestas": bool(row["acepto_tratamiento_respuestas"]),
        "invitado_id": str(row["invitado_id"]) if row.get("invitado_id") else None,
        "codigo_publico": row.get("codigo_publico"),
    }


def _row_a_registro(row: dict, invitado: dict) -> dict:
    envios = row.get("envios_automaticos_json")
    if isinstance(envios, str):
        envios = json.loads(envios)
    if not isinstance(envios, list):
        envios = []
    preview = invitado_a_preview(invitado)
    return {
        "id": str(row["id"]),
        "fecha": _dt_iso(row["creado_en"]),
        "preview": preview,
        "evaluacion_id": str(row["evaluacion_id"]) if row.get("evaluacion_id") else None,
        "ambiente_etiqueta": _ambiente_etiqueta(invitado["entorno"]),
        "seguimiento_automatico_pausado": bool(row["seguimiento_automatico_pausado"]),
        "cita_agendada": bool(row["cita_agendada"]),
        "cita_agendada_en": _dt_iso(row["cita_agendada_en"]) if row.get("cita_agendada_en") else None,
        "solicitud_cita_voluntaria": bool(row.get("solicitud_cita_voluntaria")),
        "envios_automaticos_hoy": envios,
        "envios_automaticos_fecha": None,
        "invitado_id": str(invitado["id"]),
        "codigo_publico": invitado.get("codigo_publico"),
        "consentimiento_padre_recibido": bool(invitado.get("consentimiento_padre_recibido")),
    }


def autenticar_usuario(correo: str, contrasena: str) -> Optional[dict]:
    correo = correo.strip().lower()
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, nombre_completo, correo_electronico, contrasena_hash, rol, institucion_id
            FROM usuarios
            WHERE correo_electronico = %s AND activo = 1
            LIMIT 1
            """,
            (correo,),
        )
        row = cur.fetchone()
        if not row or not verify_password(contrasena, row["contrasena_hash"]):
            return None
        cur.execute("UPDATE usuarios SET ultimo_acceso_en = NOW() WHERE id = %s", (row["id"],))
    return {
        "user_id": int(row["id"]),
        "identifier": row["correo_electronico"],
        "nombre": row["nombre_completo"],
        "rol": row["rol"],
        "institucion_id": int(row["institucion_id"]),
    }


def registrar_consentimiento(
    *,
    tipo: str,
    institucion_id: int,
    aceptado: bool = True,
    evaluacion_id: Optional[int] = None,
    invitado_id: Optional[int] = None,
    ip_origen: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> None:
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO consentimientos_informados (
              invitado_id, evaluacion_id, institucion_id, tipo, aceptado,
              ip_origen, user_agent
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                invitado_id,
                evaluacion_id,
                institucion_id,
                tipo,
                1 if aceptado else 0,
                ip_origen,
                (user_agent or "")[:255] or None,
            ),
        )


def registrar_recomendacion_producto(
    *,
    texto: str,
    evaluacion_id: Optional[str] = None,
    invitado_id: Optional[str] = None,
    ip_origen: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> str:
    eval_int: Optional[int] = None
    inv_int: Optional[int] = None
    if evaluacion_id:
        try:
            eval_int = int(evaluacion_id)
        except (TypeError, ValueError):
            eval_int = None
    if invitado_id:
        try:
            inv_int = int(invitado_id)
        except (TypeError, ValueError):
            inv_int = None
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO recomendaciones_producto (evaluacion_id, invitado_id, texto, ip_origen, user_agent)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (eval_int, inv_int, (texto or "")[:4000], ip_origen, (user_agent or "")[:255] or None),
        )
        rid = int(cur.lastrowid)
    return str(rid)


def registrar_evaluacion(
    analysis: dict,
    requiere_seguimiento: bool,
    *,
    acepto_tratamiento_respuestas: bool,
    respuestas_raw: dict[int, int],
) -> str:
    categoria = analysis["categoria"]
    institucion_id = institucion_id_desde_entorno(categoria)
    nivel_id = analysis["global"]["nivel_id"]
    snap = json.loads(json.dumps(analysis))
    with _store_lock:
        with _connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO evaluaciones (
                  invitado_id, institucion_id, edad, entorno,
                  respuestas_likert, puntaje_total, nivel_riesgo_cifrado,
                  requiere_seguimiento, analisis_json, acepto_tratamiento_respuestas
                ) VALUES (NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    institucion_id,
                    int(analysis["edad"]),
                    categoria,
                    json.dumps({str(k): v for k, v in respuestas_raw.items()}),
                    int(analysis["total_direccional"]),
                    encrypt_text(nivel_id),
                    1 if requiere_seguimiento else 0,
                    json.dumps(snap, ensure_ascii=False),
                    1 if acepto_tratamiento_respuestas else 0,
                ),
            )
            eid = int(cur.lastrowid)
    return str(eid)


def vincular_consentimiento_evaluacion(evaluacion_id: int, tipo: str, institucion_id: int) -> None:
    """Registra consentimiento del cuestionario u otros ligados a la evaluación."""
    registrar_consentimiento(
        tipo=tipo,
        institucion_id=institucion_id,
        evaluacion_id=evaluacion_id,
    )


def listar_evaluaciones(limite: int = 500) -> list[dict]:
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT e.*, i.codigo_publico
            FROM evaluaciones e
            LEFT JOIN invitados i ON i.id = e.invitado_id
            ORDER BY e.fecha_creacion DESC
            LIMIT %s
            """,
            (limite,),
        )
        rows = cur.fetchall()
    return [_row_a_evaluacion(r) for r in rows]


def buscar_evaluacion(eid: str) -> Optional[dict]:
    try:
        eid_int = int(eid)
    except (TypeError, ValueError):
        return None
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT e.*, i.codigo_publico
            FROM evaluaciones e
            LEFT JOIN invitados i ON i.id = e.invitado_id
            WHERE e.id = %s
            LIMIT 1
            """,
            (eid_int,),
        )
        row = cur.fetchone()
    return _row_a_evaluacion(row) if row else None


def _siguiente_codigo_publico(cur: pymysql.cursors.Cursor) -> str:
    cur.execute("SELECT COALESCE(MAX(id), 0) + 1 AS n FROM invitados")
    n = int(cur.fetchone()["n"])
    return f"ID-{n:03d}"


def crear_invitado_y_seguimiento(preview: dict, evaluacion_id: Optional[str]) -> str:
    category = preview["category"]
    institucion_id = institucion_id_desde_entorno(category)
    nombre = f"{preview.get('first_name', '').strip()} {preview.get('last_name', '').strip()}".strip()
    edad = int(preview["age"])
    institucion_texto = preview.get("institution") or preview.get("company") or ""

    with _store_lock:
        with _connection() as conn, conn.cursor() as cur:
            codigo = _siguiente_codigo_publico(cur)
            cur.execute(
                """
                INSERT INTO invitados (
                  codigo_publico, institucion_id, nombre_completo_cifrado,
                  correo_electronico_cifrado, documento_cifrado, telefono_cifrado,
                  genero, edad, fecha_nacimiento, entorno, institucion_texto,
                  grado, cargo, area, barrio
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    codigo,
                    institucion_id,
                    encrypt_text(nombre or "Invitado"),
                    encrypt_text(preview.get("email") or ""),
                    encrypt_text(preview.get("document") or ""),
                    encrypt_text(preview.get("phone") or ""),
                    preview.get("gender") or None,
                    edad,
                    preview.get("birth_date") or None,
                    category,
                    institucion_texto or None,
                    preview.get("grade") or None,
                    preview.get("position") or None,
                    preview.get("area") or None,
                    preview.get("neighborhood") or None,
                ),
            )
            invitado_id = int(cur.lastrowid)

            eval_int = None
            if evaluacion_id:
                try:
                    eval_int = int(evaluacion_id)
                except (TypeError, ValueError):
                    eval_int = None
                if eval_int:
                    cur.execute(
                        "UPDATE evaluaciones SET invitado_id = %s WHERE id = %s",
                        (invitado_id, eval_int),
                    )

            cur.execute(
                """
                INSERT INTO registros_seguimiento (invitado_id, evaluacion_id, envios_automaticos_json)
                VALUES (%s, %s, %s)
                """,
                (invitado_id, eval_int, json.dumps([])),
            )
            registro_id = int(cur.lastrowid)

            cur.execute(
                """
                INSERT INTO consentimientos_informados (
                  invitado_id, evaluacion_id, institucion_id, tipo, aceptado
                ) VALUES (%s, %s, %s, 'registro_datos_invitado', 1)
                """,
                (invitado_id, eval_int, institucion_id),
            )

    return str(registro_id)


_SQL_REGISTRO_JOIN = """
    SELECT
      r.id AS id,
      r.evaluacion_id,
      r.seguimiento_automatico_pausado,
      r.cita_agendada,
      r.cita_agendada_en,
      r.solicitud_cita_voluntaria,
      r.envios_automaticos_json,
      r.creado_en,
      i.id AS invitado_pk,
      i.codigo_publico,
      i.nombre_completo_cifrado,
      i.correo_electronico_cifrado,
      i.documento_cifrado,
      i.telefono_cifrado,
      i.genero,
      i.edad,
      i.fecha_nacimiento,
      i.entorno,
      i.institucion_texto,
      i.grado,
      i.cargo,
      i.area,
      i.barrio,
      i.consentimiento_padre_recibido,
      i.consentimiento_padre_actualizado_en
    FROM registros_seguimiento r
    INNER JOIN invitados i ON i.id = r.invitado_id
"""


def _parse_registro_join(row: dict) -> dict:
    reg = {
        "id": row["id"],
        "evaluacion_id": row.get("evaluacion_id"),
        "seguimiento_automatico_pausado": row["seguimiento_automatico_pausado"],
        "cita_agendada": row["cita_agendada"],
        "cita_agendada_en": row.get("cita_agendada_en"),
        "solicitud_cita_voluntaria": row.get("solicitud_cita_voluntaria", 0),
        "envios_automaticos_json": row.get("envios_automaticos_json"),
        "creado_en": row["creado_en"],
    }
    inv = {
        "id": row["invitado_pk"],
        "codigo_publico": row["codigo_publico"],
        "nombre_completo_cifrado": row["nombre_completo_cifrado"],
        "correo_electronico_cifrado": row.get("correo_electronico_cifrado"),
        "documento_cifrado": row.get("documento_cifrado"),
        "telefono_cifrado": row.get("telefono_cifrado"),
        "genero": row.get("genero"),
        "edad": row["edad"],
        "fecha_nacimiento": row.get("fecha_nacimiento"),
        "entorno": row["entorno"],
        "institucion_texto": row.get("institucion_texto"),
        "grado": row.get("grado"),
        "cargo": row.get("cargo"),
        "area": row.get("area"),
        "barrio": row.get("barrio"),
        "consentimiento_padre_recibido": bool(row.get("consentimiento_padre_recibido")),
        "consentimiento_padre_actualizado_en": row.get("consentimiento_padre_actualizado_en"),
    }
    return _row_a_registro(reg, inv)


def actualizar_consentimiento_padre(invitado_id: str, *, recibido: bool) -> None:
    try:
        iid = int(invitado_id)
    except (TypeError, ValueError):
        return
    with _store_lock:
        with _connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                UPDATE invitados
                SET consentimiento_padre_recibido = %s,
                    consentimiento_padre_actualizado_en = NOW()
                WHERE id = %s
                """,
                (1 if recibido else 0, iid),
            )


def _asegurar_tabla_invitaciones_consentimiento(cur: pymysql.cursors.Cursor) -> None:
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS invitaciones_consentimiento (
          id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
          nombre_menor_cifrado TEXT NOT NULL,
          correo_acudiente_cifrado TEXT NOT NULL,
          firmado TINYINT(1) NOT NULL DEFAULT 0,
          institucion_id INT UNSIGNED NOT NULL DEFAULT 1,
          invitado_id INT UNSIGNED NULL,
          enviado_por VARCHAR(150) NOT NULL,
          enviado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          actualizado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          KEY idx_inv_consent_fecha (enviado_en),
          KEY idx_inv_consent_invitado (invitado_id)
        ) ENGINE=InnoDB
        """
    )


def crear_invitacion_consentimiento(
    *,
    nombre_menor: str,
    correo_acudiente: str,
    enviado_por: str,
    institucion_id: Optional[int] = None,
    invitado_id: Optional[int] = None,
) -> str:
    inst_id = institucion_id or institucion_id_desde_entorno("institucion_educativa")
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO invitaciones_consentimiento (
              nombre_menor_cifrado, correo_acudiente_cifrado, firmado,
              institucion_id, invitado_id, enviado_por
            ) VALUES (%s, %s, 0, %s, %s, %s)
            """,
            (
                encrypt_text((nombre_menor or "Menor").strip()),
                encrypt_text(correo_acudiente.strip()),
                inst_id,
                invitado_id,
                (enviado_por or "psicólogo")[:150],
            ),
        )
        iid = int(cur.lastrowid)
    return str(iid)


def listar_invitaciones_consentimiento() -> list[dict]:
    """Solo invitaciones que la psicóloga ha enviado (aparecen en el panel izquierdo)."""
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, nombre_menor_cifrado, correo_acudiente_cifrado,
                   firmado, enviado_en, enviado_por, invitado_id
            FROM invitaciones_consentimiento
            ORDER BY enviado_en DESC, id DESC
            """
        )
        rows = cur.fetchall()

    items: list[dict] = []
    for row in rows:
        nombre = decrypt_text(row.get("nombre_menor_cifrado") or "") or "Menor"
        correo = decrypt_text(row.get("correo_acudiente_cifrado") or "")
        firmado = bool(row.get("firmado"))
        items.append(
            {
                "id": str(row["id"]),
                "nombre_menor": nombre,
                "correo_acudiente": correo,
                "firmado": firmado,
                "enviado_en": _dt_iso(row["enviado_en"]),
                "enviado_por": row.get("enviado_por") or "",
                "invitado_id": str(row["invitado_id"]) if row.get("invitado_id") else None,
                "estado_id": "firmado" if firmado else "espera",
                "estado_etiqueta": "Firmado" if firmado else "En espera de firma",
            }
        )
    return items


def buscar_invitacion_consentimiento(inv_id: str) -> Optional[dict]:
    try:
        iid = int(inv_id)
    except (TypeError, ValueError):
        return None
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, nombre_menor_cifrado, correo_acudiente_cifrado,
                   firmado, enviado_en, enviado_por, invitado_id
            FROM invitaciones_consentimiento WHERE id = %s LIMIT 1
            """,
            (iid,),
        )
        row = cur.fetchone()
    if not row:
        return None
    firmado = bool(row.get("firmado"))
    return {
        "id": str(row["id"]),
        "nombre_menor": decrypt_text(row.get("nombre_menor_cifrado") or "") or "Menor",
        "correo_acudiente": decrypt_text(row.get("correo_acudiente_cifrado") or ""),
        "firmado": firmado,
        "enviado_en": _dt_iso(row["enviado_en"]),
        "enviado_por": row.get("enviado_por") or "",
        "invitado_id": str(row["invitado_id"]) if row.get("invitado_id") else None,
        "estado_id": "firmado" if firmado else "espera",
        "estado_etiqueta": "Firmado" if firmado else "En espera de firma",
    }


def actualizar_firmado_invitacion(inv_id: str, *, firmado: bool) -> None:
    try:
        iid = int(inv_id)
    except (TypeError, ValueError):
        return
    with _store_lock:
        with _connection() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE invitaciones_consentimiento SET firmado = %s WHERE id = %s",
                (1 if firmado else 0, iid),
            )


def buscar_invitado_por_id(invitado_id: str) -> Optional[dict]:
    try:
        iid = int(invitado_id)
    except (TypeError, ValueError):
        return None
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, codigo_publico, institucion_id, nombre_completo_cifrado,
                   entorno, edad, consentimiento_padre_recibido,
                   consentimiento_padre_actualizado_en
            FROM invitados WHERE id = %s LIMIT 1
            """,
            (iid,),
        )
        row = cur.fetchone()
    if not row:
        return None
    nombre = decrypt_text(row.get("nombre_completo_cifrado") or "")
    first, last = _split_nombre_completo(nombre)
    return {
        "id": str(row["id"]),
        "codigo_publico": row.get("codigo_publico"),
        "institucion_id": int(row["institucion_id"]),
        "first_name": first,
        "last_name": last,
        "nombre_completo": nombre,
        "entorno": row["entorno"],
        "edad": int(row["edad"]),
        "consentimiento_padre_recibido": bool(row.get("consentimiento_padre_recibido")),
        "consentimiento_padre_actualizado_en": _dt_iso(row.get("consentimiento_padre_actualizado_en"))
        if row.get("consentimiento_padre_actualizado_en")
        else None,
    }


def listar_registros_seguimiento(limite: int = 300) -> list[dict]:
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            _SQL_REGISTRO_JOIN + " ORDER BY r.creado_en DESC LIMIT %s",
            (limite,),
        )
        rows = cur.fetchall()
    return [_parse_registro_join(r) for r in rows]


def buscar_registro(rid: str) -> Optional[dict]:
    try:
        rid_int = int(rid)
    except (TypeError, ValueError):
        return None
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            _SQL_REGISTRO_JOIN + " WHERE r.id = %s LIMIT 1",
            (rid_int,),
        )
        row = cur.fetchone()
    return _parse_registro_join(row) if row else None


def actualizar_registro(rid: str, **campos: Any) -> None:
    try:
        rid_int = int(rid)
    except (TypeError, ValueError):
        return
    sets: list[str] = []
    vals: list[Any] = []
    mapping = {
        "seguimiento_automatico_pausado": "seguimiento_automatico_pausado",
        "cita_agendada": "cita_agendada",
        "cita_agendada_en": "cita_agendada_en",
        "solicitud_cita_voluntaria": "solicitud_cita_voluntaria",
        "envios_automaticos_hoy": "envios_automaticos_json",
    }
    for key, col in mapping.items():
        if key not in campos:
            continue
        val = campos[key]
        if col == "envios_automaticos_json":
            val = json.dumps(val)
        sets.append(f"{col} = %s")
        vals.append(val)
    if not sets:
        return
    vals.append(rid_int)
    with _store_lock:
        with _connection() as conn, conn.cursor() as cur:
            cur.execute(
                f"UPDATE registros_seguimiento SET {', '.join(sets)} WHERE id = %s",
                tuple(vals),
            )


def registrar_mensaje_seguimiento(
    *,
    registro_id: str,
    texto: str,
    asunto: str,
    email: str,
    automatico: bool,
    enviado_por: str,
    envio_ok: bool,
    detalle_envio: str,
    slot: Optional[str] = None,
) -> dict:
    try:
        rid_int = int(registro_id)
    except (TypeError, ValueError):
        rid_int = 0
    with _store_lock:
        with _connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO mensajes_seguimiento (
                  registro_seguimiento_id, texto, asunto, email_destino_cifrado,
                  automatico, slot, enviado_por, envio_ok, detalle_envio
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    rid_int,
                    texto,
                    asunto,
                    encrypt_text(email) if email else None,
                    1 if automatico else 0,
                    slot,
                    enviado_por,
                    1 if envio_ok else 0,
                    (detalle_envio or "")[:500],
                ),
            )
            mid = int(cur.lastrowid)
    return {
        "id": str(mid),
        "fecha": datetime.now().replace(microsecond=0).isoformat(sep=" "),
        "registro_id": registro_id,
        "texto": texto,
        "asunto": asunto,
        "email": email,
        "automatico": automatico,
        "slot": slot,
        "enviado_por": enviado_por,
        "envio_ok": envio_ok,
        "detalle_envio": detalle_envio,
    }


def mensajes_para_invitado(registro_id: str) -> list[dict]:
    try:
        rid_int = int(registro_id)
    except (TypeError, ValueError):
        return []
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT * FROM mensajes_seguimiento
            WHERE registro_seguimiento_id = %s
            ORDER BY creado_en DESC
            """,
            (rid_int,),
        )
        rows = cur.fetchall()
    out: list[dict] = []
    for row in rows:
        email = decrypt_text(row.get("email_destino_cifrado") or "")
        out.append(
            {
                "id": str(row["id"]),
                "fecha": _dt_iso(row["creado_en"]),
                "registro_id": registro_id,
                "texto": row["texto"],
                "asunto": row["asunto"],
                "email": email,
                "automatico": bool(row["automatico"]),
                "slot": row.get("slot"),
                "enviado_por": row["enviado_por"],
                "envio_ok": bool(row["envio_ok"]),
                "detalle_envio": row.get("detalle_envio") or "",
            }
        )
    return out


def listar_mensajes_seguimiento(limite: int = 300) -> list[dict]:
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT * FROM mensajes_seguimiento
            ORDER BY creado_en DESC
            LIMIT %s
            """,
            (limite,),
        )
        rows = cur.fetchall()
    out: list[dict] = []
    for row in rows:
        email = decrypt_text(row.get("email_destino_cifrado") or "")
        out.append(
            {
                "id": str(row["id"]),
                "fecha": _dt_iso(row["creado_en"]),
                "registro_id": str(row["registro_seguimiento_id"]),
                "texto": row["texto"],
                "asunto": row["asunto"],
                "email": email,
                "automatico": bool(row["automatico"]),
                "slot": row.get("slot"),
                "enviado_por": row["enviado_por"],
                "envio_ok": bool(row["envio_ok"]),
                "detalle_envio": row.get("detalle_envio") or "",
            }
        )
    return out


def notificaciones_vistas(usuario_id: int) -> set[str]:
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT notificacion_id FROM notificaciones_vistas WHERE usuario_id = %s",
            (usuario_id,),
        )
        return {r["notificacion_id"] for r in cur.fetchall()}


def marcar_notificacion_vista(usuario_id: int, notif_id: str) -> None:
    with _store_lock:
        with _connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT IGNORE INTO notificaciones_vistas (usuario_id, notificacion_id)
                VALUES (%s, %s)
                """,
                (usuario_id, notif_id),
            )


def registrar_cita_seguimiento(
    *,
    registro_id: str,
    fecha_hora: datetime,
    modalidad: str,
    notas: str,
    creado_por: str,
) -> dict:
    try:
        rid_int = int(registro_id)
    except (TypeError, ValueError):
        rid_int = 0
    modalidad = modalidad if modalidad in ("presencial", "virtual") else "presencial"
    with _store_lock:
        with _connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO citas_seguimiento (
                  registro_seguimiento_id, fecha_hora, modalidad, notas, creado_por
                ) VALUES (%s, %s, %s, %s, %s)
                """,
                (rid_int, fecha_hora, modalidad, (notas or "")[:500] or None, creado_por),
            )
            cid = int(cur.lastrowid)
            cur.execute(
                """
                UPDATE registros_seguimiento
                SET cita_agendada = 1, cita_agendada_en = %s
                WHERE id = %s
                """,
                (fecha_hora, rid_int),
            )
    etiqueta = "Presencial" if modalidad == "presencial" else "Virtual"
    return {
        "id": str(cid),
        "registro_id": registro_id,
        "fecha_hora": _dt_iso(fecha_hora),
        "modalidad": modalidad,
        "modalidad_etiqueta": etiqueta,
        "notas": notas,
        "creado_por": creado_por,
    }


def listar_citas_registro(registro_id: str) -> list[dict]:
    try:
        rid_int = int(registro_id)
    except (TypeError, ValueError):
        return []
    with _connection() as conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT * FROM citas_seguimiento
            WHERE registro_seguimiento_id = %s
            ORDER BY fecha_hora DESC
            """,
            (rid_int,),
        )
        rows = cur.fetchall()
    out: list[dict] = []
    for row in rows:
        mod = row.get("modalidad") or "presencial"
        out.append(
            {
                "id": str(row["id"]),
                "registro_id": registro_id,
                "fecha_hora": _dt_iso(row["fecha_hora"]),
                "modalidad": mod,
                "modalidad_etiqueta": "Presencial" if mod == "presencial" else "Virtual",
                "notas": row.get("notas") or "",
                "creado_por": row.get("creado_por") or "",
                "creado_en": _dt_iso(row.get("creado_en")),
            }
        )
    return out


def marcar_todas_notificaciones_vistas(usuario_id: int, notif_ids: list[str]) -> None:
    if not notif_ids:
        return
    with _store_lock:
        with _connection() as conn, conn.cursor() as cur:
            cur.executemany(
                """
                INSERT IGNORE INTO notificaciones_vistas (usuario_id, notificacion_id)
                VALUES (%s, %s)
                """,
                [(usuario_id, nid) for nid in notif_ids],
            )
