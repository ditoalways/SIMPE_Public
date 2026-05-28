
import io
import json
import os
import re
import random
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any, Optional
 
from dotenv import load_dotenv
from flask import Flask, abort, flash, g, redirect, render_template, request, send_file, session, url_for
 
from google_trends import fetch_interest_weekly
import html as html_module

from simpe_email import (
    cuerpo_consentimiento_padre_html,
    enviar_correo,
    enviar_correo_simpe,
    texto_plano_desde_html,
)
from simpe_instrument import (
    LIKERT_LABELS,
    UMBRAL_SIN_DATOS_EXTENDIDOS,
    analyze_responses,
    informe_tecnico,
    items_for_category,
)
from simpe_seguimiento import fecha_nacimiento_desde_edad, procesar_envios_automaticos
import simpe_store as store
from simpe_pdf import generar_pdf_informe_invitado
 
load_dotenv()
 
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "simpe-dev-key")
 
try:
    store.verificar_conexion()
except Exception as exc:
    raise RuntimeError(
    ) from exc
 
NIVELES_ALERTA_MALESTAR = frozenset({"riesgo", "critico"})
 
_RE_SOLO_DIGITOS = re.compile(r"^\d{5,15}$")
_RE_TELEFONO_DIGITOS = re.compile(r"^\d{7,15}$")
 
 
def _es_documento_valido(documento: str) -> bool:
    return bool(_RE_SOLO_DIGITOS.match((documento or "").strip()))
 
 
def _es_telefono_valido(telefono: str) -> bool:
    return bool(_RE_TELEFONO_DIGITOS.match((telefono or "").strip()))
 

def _edad_desde_fecha_nacimiento(fecha_iso: str, *, ref: date | None = None) -> int:
    raw = (fecha_iso or "").strip()
    if not raw:
        raise ValueError("Fecha de nacimiento vacía.")
    try:
        nacido = datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValueError("Fecha de nacimiento inválida.") from exc
    hoy = ref or date.today()
    edad = hoy.year - nacido.year - ((hoy.month, hoy.day) < (nacido.month, nacido.day))
    return int(edad)

AVISO_ACOMPANAMIENTO_INVITADO = (
    "Sabemos que en este momento puedes estar atravesando dificultades emocionales o de bienestar. "
    "Queremos que sepas que nuestra intención es acompañarte con respeto y confidencialidad, "
    "sin juzgarte, y que la institución puede orientarte hacia recursos de apoyo cuando lo necesites."
)

MENSAJE_GRACIAS_REGISTRO_SEGUIMIENTO = (
    "Gracias por completar tu registro. Mantente pendiente de tu correo electrónico: "
    "allí te enviaremos la confirmación y los detalles para coordinar tu cita de acompañamiento "
    "psicológico, así como los mensajes de seguimiento de bienestar de parte del equipo SIMPE."
)
 
HORARIOS_SEGUIMIENTO_TEXTO = {
    "empresa": "Buenos días (8:00) con frase motivacional y cierre de jornada (17:00).",
    "institucion_educativa": "Buenos días (8:00) y mensaje al mediodía (12:00) para el estudio.",
}

ENLACES_AYUDA_COMUNES = [
    {
        "titulo": "Línea 106 — Salud mental y crisis",
        "descripcion": "Atención gratuita 24 horas en Colombia: orientación en salud mental, apoyo emocional y prevención.",
        "url": "tel:106",
        "etiqueta": "Llamar al 106",
    },
    {
        "titulo": "Ministerio de Salud — Salud mental",
        "descripcion": "Información oficial, rutas de atención y recursos de apoyo.",
        "url": "https://www.minsalud.gov.co/salud/Paginas/salud-mental.aspx",
        "etiqueta": "Ver recursos",
        "externo": True,
    },
]

ENLACES_AYUDA_POR_AMBIENTE: dict[str, list[dict]] = {
    "institucion_educativa": [
        {
            "titulo": "Bienestar estudiantil de tu institución",
            "descripcion": "Coordina orientación escolar, psicología educativa o convivencia en tu colegio o universidad.",
            "url": None,
            "etiqueta": "Acércate a orientación / bienestar",
        },
    ],
    "empresa": [
        {
            "titulo": "Salud ocupacional y bienestar laboral",
            "descripcion": "Consulta el programa de salud ocupacional, EAP o recursos de bienestar de tu empresa.",
            "url": None,
            "etiqueta": "Contacta salud ocupacional",
        },
    ],
}
 
FRASES_GRACIAS_INVITADO = [
    "Gracias por tomarte el tiempo de completar esta evaluación. Reconocer cómo te sientes y dedicar unos minutos a tu bienestar emocional es un paso importante hacia una vida más saludable y equilibrada.",
    "Recuerda que cuidar tu salud mental es tan importante como cuidar tu salud física. Escuchar tus emociones y atenderlas a tiempo puede marcar una gran diferencia en tu bienestar.",
    "Cada persona enfrenta retos diferentes, pero nunca estás solo(a) en tu proceso. Siempre existen oportunidades para mejorar, crecer y encontrar apoyo cuando lo necesites.",
    "Hoy has dado un paso valiente al reflexionar sobre tu bienestar emocional. Reconocer tus emociones es el inicio para construir una mejor versión de ti mismo(a).",
    "Tu bienestar emocional merece atención, tiempo y cuidado. Nunca subestimes el valor de detenerte un momento para escucharte y priorizar tu tranquilidad.",
    "Gracias por confiar en este proceso. Esperamos que este espacio te haya permitido reflexionar sobre tu estado emocional y recordar que siempre es válido buscar ayuda cuando sea necesario.",
]
 
DATOS_CURIOSOS_BIENESTAR = [
    {
        "titulo": "Estimulación cognitiva",
        "texto": (
            "Científicos de la Universidad de Oxford demostraron que resolver un rompecabezas "
            "geométrico o de patrones visuales durante solo 3 minutos bloquea la consolidación de "
            "pensamientos intrusivos, reduciendo los niveles de ansiedad y estrés percibido en hasta un 30%."
        ),
    },
    {
        "titulo": "Neuroendocrinología y postura",
        "texto": (
            "Investigaciones de la Universidad de Harvard indican que mantener una postura erguida "
            "o realizar estiramientos corporales durante 2 minutos reduce los niveles de cortisol "
            "(la hormona del estrés) en un 25% y deprime la respuesta fisiológica al estrés, "
            "estimulando el enfoque mental."
        ),
    },
    {
        "titulo": "Psicología positiva y dopamina",
        "texto": (
            "Estudios de resonancia magnética funcional (fMRI) de la Universidad de Indiana revelan "
            "que el acto consciente de recordar o registrar tres elementos de gratitud en el día activa "
            "la corteza prefrontal medial, incrementando los niveles de dopamina y actuando como un "
            "factor protector del estado de ánimo."
        ),
    },
    {
        "titulo": "Ergonomía visual y salud ocupacional",
        "texto": (
            "De acuerdo con la Academia Americana de Oftalmología, aplicar la regla 20-20-20 "
            "(mirar un objeto a 6 metros de distancia durante 20 segundos por cada 20 minutos de "
            "exposición a pantallas) relaja el músculo ciliar del ojo, previniendo el síndrome de "
            "fatiga informática y el agotamiento mental derivado."
        ),
    },
    {
        "titulo": "Teoría de la restauración de la atención",
        "texto": (
            "Un estudio de la Universidad de Melbourne evidenció que desviar la mirada hacia un "
            "entorno natural o una planta durante micro-pausas de 40 segundos restaura los recursos "
            "atencionales del cerebro, incrementando los niveles de concentración y disminuyendo el "
            "margen de error en tareas posteriores en un 15%."
        ),
    },
    {
        "titulo": "Fisiología de la respiración y sistema nervioso",
        "texto": (
            "Investigaciones de la Universidad de Stanford demuestran que realizar dos inhalaciones "
            "rápidas por la nariz seguidas de una exhalación prolongada por la boca (suspiro cíclico) "
            "activa de inmediato el sistema nervioso parasimpático, reduciendo la frecuencia cardíaca "
            "y reequilibrando el sistema autonómico en menos de 30 segundos."
        ),
    },
    {
        "titulo": "Neurobiología del procesamiento auditivo",
        "texto": (
            "Estudios del Mindlab International señalan que escuchar estímulos sonoros de ondas alfa "
            "o sonidos ambientales de baja frecuencia (como el ruido rosa o la naturaleza) reduce el "
            "ritmo cardíaco y disminuye la presión arterial, optimizando la capacidad del cerebro para "
            "procesar información compleja sin saturación cognitiva."
        ),
    },
    {
        "titulo": "Cronobiología e hidratación cerebral",
        "texto": (
            "De acuerdo con la Escuela de Medicina de la Universidad de Connecticut, una deshidratación "
            "leve de apenas el 1.5% (que ocurre comúnmente durante jornadas prolongadas de estudio o "
            "trabajo de escritorio) altera la función ejecutiva del cerebro, afectando negativamente el "
            "tiempo de reacción, la memoria de trabajo y la estabilidad del estado de ánimo."
        ),
    },
]
 
 
def etiqueta_ambiente(categoria: str) -> str:
    if categoria == "institucion_educativa":
        return "Educación"
    if categoria == "empresa":
        return "Empresa"
    return categoria
 
 
def registrar_evaluacion(
    analysis: dict,
    requiere_seguimiento: bool,
    *,
    acepto_tratamiento_respuestas: bool,
    respuestas_raw: dict[int, int],
) -> str:
    return store.registrar_evaluacion(
        analysis,
        requiere_seguimiento,
        acepto_tratamiento_respuestas=acepto_tratamiento_respuestas,
        respuestas_raw=respuestas_raw,
    )
 
 
def registrar_seguimiento(preview: dict, *, evaluacion_id: Optional[str] = None) -> str:
    return store.crear_invitado_y_seguimiento(preview, evaluacion_id)
 
 
def buscar_evaluacion(eid: str) -> Optional[dict]:
    return store.buscar_evaluacion(eid)
 
 
def buscar_registro(rid: str) -> Optional[dict]:
    return store.buscar_registro(rid)
 
 
def mensajes_para_invitado(registro_id: str) -> list[dict]:
    return store.mensajes_para_invitado(registro_id)
 
 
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
) -> None:
    store.registrar_mensaje_seguimiento(
        registro_id=registro_id,
        texto=texto,
        asunto=asunto,
        email=email,
        automatico=automatico,
        enviado_por=enviado_por,
        envio_ok=envio_ok,
        detalle_envio=detalle_envio,
        slot=slot,
    )
 
 
def _registrar_mensaje_callback(**kwargs: Any) -> None:
    registrar_mensaje_seguimiento(**kwargs)
 
 
def _buscar_evaluacion_en_memoria(eid: str) -> Optional[dict]:
    return store.buscar_evaluacion(eid)
 
 
def _mensaje_a_html(cuerpo: str) -> str:
    lineas = (cuerpo or "").strip().splitlines()
    if not lineas:
        return "<p></p>"
    return "".join(
        f'<p style="margin:0 0 12px;">{html_module.escape(ln)}</p>' for ln in lineas if ln.strip()
    ) or f'<p style="margin:0 0 12px;">{html_module.escape(cuerpo)}</p>'


def enviar_mensaje_manual_psicologo(registro: dict, asunto: str, cuerpo: str, enviado_por: str) -> tuple[bool, str]:
    preview = registro.get("preview") or {}
    email = (preview.get("email") or "").strip()
    if not email:
        return False, "El invitado no tiene correo registrado."
    contenido_html = _mensaje_a_html(cuerpo)
    ok, detalle = enviar_correo_simpe(
        email,
        asunto,
        titulo=asunto,
        contenido_html=contenido_html,
    )
    registrar_mensaje_seguimiento(
        registro_id=registro["id"],
        texto=cuerpo,
        asunto=asunto,
        email=email,
        automatico=False,
        enviado_por=enviado_por,
        envio_ok=ok,
        detalle_envio=detalle,
    )
    return ok, detalle


def enviar_manual_publicado(
    registros: list[dict],
    *,
    titulo: str,
    contenido: str,
    enviado_por: str,
) -> tuple[int, int, list[str]]:
    """Publica un manual a varios invitados. Retorna (éxitos, fallos, detalles)."""
    titulo = (titulo or "Manual de bienestar — SIMPE").strip()
    contenido_html = _mensaje_a_html(contenido)
    if contenido.strip().startswith("<"):
        contenido_html = contenido
    exitos = 0
    fallos = 0
    detalles: list[str] = []
    for registro in registros:
        preview = registro.get("preview") or {}
        email = (preview.get("email") or "").strip()
        nombre = _nombre_invitado_preview(preview)
        if not email:
            fallos += 1
            detalles.append(f"{nombre}: sin correo registrado.")
            continue
        cuerpo_personalizado = (
            f'<p style="margin:0 0 16px;">Hola, <strong>{html_module.escape(nombre)}</strong>.</p>'
            f"{contenido_html}"
        )
        ok, detalle = enviar_correo_simpe(
            email,
            titulo,
            titulo=titulo,
            contenido_html=cuerpo_personalizado,
        )
        registrar_mensaje_seguimiento(
            registro_id=registro["id"],
            texto=contenido if not contenido.strip().startswith("<") else texto_plano_desde_html(contenido),
            asunto=titulo,
            email=email,
            automatico=False,
            enviado_por=f"manual:{enviado_por}",
            envio_ok=ok,
            detalle_envio=detalle,
        )
        if ok:
            exitos += 1
        else:
            fallos += 1
            detalles.append(f"{nombre}: {detalle}")
    return exitos, fallos, detalles


def _normalizar_modalidad_cita(valor: str) -> str:
    v = (valor or "").strip().lower()
    return "virtual" if v in ("virtual", "en línea", "en linea", "online") else "presencial"


def _formatear_fecha_hora_cita(fecha_hora: datetime) -> str:
    meses = (
        "enero", "febrero", "marzo", "abril", "mayo", "junio",
        "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
    )
    return (
        f"{fecha_hora.day} de {meses[fecha_hora.month - 1]} de {fecha_hora.year}, "
        f"{fecha_hora.strftime('%H:%M')}"
    )


def enviar_confirmacion_cita(
    registro: dict,
    *,
    fecha_hora: datetime,
    modalidad_etiqueta: str,
    notas: str,
    enviado_por: str,
) -> tuple[bool, str]:
    preview = registro.get("preview") or {}
    email = (preview.get("email") or "").strip()
    if not email:
        return False, "Cita guardada. El invitado no tiene correo registrado para enviar la confirmación."
    nombre = _nombre_invitado_preview(preview)
    fecha_txt = _formatear_fecha_hora_cita(fecha_hora)
    asunto = "Confirmación de cita psicológica — SIMPE"
    cuerpo = (
        f"Hola, {nombre}.\n\n"
        "Te confirmamos que tu cita de acompañamiento psicológico ha sido programada:\n\n"
        f"• Fecha y hora: {fecha_txt}\n"
        f"• Modalidad: {modalidad_etiqueta}\n"
    )
    if notas:
        cuerpo += f"• Observaciones: {notas}\n"
    cuerpo += (
        "\nSi necesitas reprogramar o tienes alguna duda, responde a este correo "
        "o contacta al equipo de bienestar de tu institución.\n\n"
        "Equipo SIMPE"
    )
    ok, detalle = enviar_correo_simpe(
        email,
        asunto,
        titulo="Confirmación de cita",
        contenido_html=_mensaje_a_html(cuerpo),
    )
    registrar_mensaje_seguimiento(
        registro_id=registro["id"],
        texto=cuerpo,
        asunto=asunto,
        email=email,
        automatico=False,
        enviado_por=enviado_por,
        envio_ok=ok,
        detalle_envio=detalle,
    )
    return ok, detalle


def _guardar_cita_desde_formulario(
    registro: dict,
    *,
    cita_fecha: str,
    cita_hora: str,
    cita_modalidad: str,
    cita_notas: str,
    creado_por: str,
) -> tuple[Optional[dict], Optional[str]]:
    if not cita_fecha or not cita_hora:
        return None, "Indica fecha y hora de la cita."
    try:
        fecha_hora = datetime.strptime(f"{cita_fecha} {cita_hora}", "%Y-%m-%d %H:%M")
    except ValueError:
        return None, "Fecha u hora de la cita no válidas."
    modalidad = _normalizar_modalidad_cita(cita_modalidad)
    cita = store.registrar_cita_seguimiento(
        registro_id=registro["id"],
        fecha_hora=fecha_hora,
        modalidad=modalidad,
        notas=cita_notas,
        creado_por=creado_por,
    )
    ok_mail, detalle_mail = enviar_confirmacion_cita(
        registro,
        fecha_hora=fecha_hora,
        modalidad_etiqueta=cita["modalidad_etiqueta"],
        notas=cita_notas,
        enviado_por=creado_por,
    )
    if ok_mail:
        detalle = "Cita agendada y confirmación enviada por correo."
    elif "no tiene correo" in detalle_mail.lower():
        detalle = detalle_mail
    else:
        detalle = f"Cita agendada. No se pudo enviar el correo: {detalle_mail}"
    return cita, detalle
 
 
def registros_con_seguimiento_activo(regs: list[dict], evals: list[dict]) -> list[dict]:
    eval_por_id = {e["id"]: e for e in evals}
    aptos: list[dict] = []
    for r in regs:
        ev = eval_por_id.get(r.get("evaluacion_id", ""))
        if ev and ev.get("requiere_seguimiento") and (r.get("preview") or {}).get("email"):
            aptos.append(r)
    return aptos
 
 
def _admin_user_id() -> int:
    try:
        return int((session.get("admin_session") or {}).get("user_id", 0))
    except (TypeError, ValueError):
        return 0
 
 
def _admin_identificador() -> str:
    return (session.get("admin_session") or {}).get("identifier", "").strip() or "_anon"
 
 
def _notificaciones_vistas_de_admin() -> set[str]:
    uid = _admin_user_id()
    if not uid:
        return set()
    return store.notificaciones_vistas(uid)
 
 
def marcar_notificacion_vista(notif_id: str) -> None:
    uid = _admin_user_id()
    if uid:
        store.marcar_notificacion_vista(uid, notif_id)
 
 
def marcar_todas_notificaciones_vistas(notif_ids: list[str]) -> None:
    uid = _admin_user_id()
    if uid:
        store.marcar_todas_notificaciones_vistas(uid, notif_ids)
 
 
def _nombre_invitado_preview(preview: dict) -> str:
    return f"{preview.get('first_name', '')} {preview.get('last_name', '')}".strip() or "Invitado"
 
 
def _modulo_slug_desde_ambiente(ambiente: str) -> str:
    if ambiente == "institucion_educativa":
        return "educacion"
    if ambiente == "empresa":
        return "empresa"
    return "general"
 
 
def construir_notificaciones_admin(
    regs: list[dict],
    evals: list[dict],
) -> list[dict]:
    """Bandeja: nuevos invitados, alertas de malestar y sugerencias de cita."""
    eval_por_id = {e["id"]: e for e in evals}
    reg_por_eval = {r.get("evaluacion_id"): r for r in regs if r.get("evaluacion_id")}
    vistas = _notificaciones_vistas_de_admin()
    items: list[dict] = []
    vistos_tipos: set[str] = set()
 
    for r in regs:
        p = r.get("preview") or {}
        nombre = _nombre_invitado_preview(p)
        nid = f"nuevo-{r['id']}"
        items.append(
            {
                "id": nid,
                "tipo": "nuevo_invitado",
                "fecha": r.get("fecha", ""),
                "titulo": "Nuevo invitado registrado",
                "detalle": f"{nombre} · {r.get('ambiente_etiqueta', '')}",
                "url": url_for("admin_invitado_detalle", rid=r["id"], origen="general"),
                "leida": nid in vistas,
            }
        )
 
    eval_ids_con_registro = {r.get("evaluacion_id") for r in regs if r.get("evaluacion_id")}
 
    for e in evals:
        nivel_id = e.get("nivel_id", "")
        if (
            not e.get("requiere_seguimiento")
            and nivel_id not in NIVELES_ALERTA_MALESTAR
            and e["id"] not in eval_ids_con_registro
        ):
            slug = _modulo_slug_desde_ambiente(e.get("ambiente", ""))
            nid = f"apto-{e['id']}"
            items.append(
                {
                    "id": nid,
                    "tipo": "evaluacion_apto",
                    "fecha": e.get("fecha", ""),
                    "titulo": "Evaluación sin riesgo detectado",
                    "detalle": (
                        f"Invitado (edad {e.get('edad')}) · {e.get('nivel', '')} · "
                        f"Total {e.get('total', '')}/100"
                    ),
                    "url": url_for("admin_modulo", slug=slug) + f"#eval-{e['id']}",
                    "leida": nid in vistas,
                }
            )
 
    for e in evals:
        nivel_id = e.get("nivel_id", "")
        if nivel_id not in NIVELES_ALERTA_MALESTAR and not e.get("requiere_seguimiento"):
            continue
        reg = reg_por_eval.get(e["id"])
        if reg:
            p = reg.get("preview") or {}
            nombre = _nombre_invitado_preview(p)
            url = url_for("admin_invitado_detalle", rid=reg["id"], origen="general")
            nid = f"alerta-{reg['id']}"
        else:
            nombre = f"Invitado (edad {e.get('edad')})"
            url = url_for("admin_invitado_detalle", eid=e["id"], origen="general")
            nid = f"alerta-eval-{e['id']}"
        if nid in vistos_tipos:
            continue
        vistos_tipos.add(nid)
        detalle = f"{nombre} · {e.get('nivel', '')}"
        caso = (e.get("caso_psicologico") or "").strip()
        if caso:
            resumen = caso if len(caso) <= 120 else caso[:117] + "…"
            detalle = f"{detalle} · Caso: {resumen}"
        items.append(
            {
                "id": nid,
                "tipo": "alerta_malestar",
                "fecha": e.get("fecha", ""),
                "titulo": "Alerta: invitado en estado de atención",
                "detalle": detalle,
                "url": url,
                "leida": nid in vistas,
            }
        )
 
    for r in regs:
        if r.get("cita_agendada"):
            continue
        ev = eval_por_id.get(r.get("evaluacion_id", ""))
        solicitud_voluntaria = r.get("solicitud_cita_voluntaria")
        if not solicitud_voluntaria and (not ev or not ev.get("requiere_seguimiento")):
            continue
        p = r.get("preview") or {}
        nombre = _nombre_invitado_preview(p)
        nid = f"cita-{r['id']}"
        if solicitud_voluntaria:
            titulo = "Solicitud de cita psicológica"
            detalle = f"{nombre} solicitó agendar una cita"
        else:
            titulo = "Sugerencia: agendar cita"
            detalle = f"Programar cita con {nombre}"
        items.append(
            {
                "id": nid,
                "tipo": "agendar_cita",
                "fecha": r.get("fecha", ""),
                "titulo": titulo,
                "detalle": detalle,
                "url": url_for("admin_invitado_detalle", rid=r["id"], origen="general"),
                "leida": nid in vistas,
            }
        )
 
    items.sort(key=lambda x: x.get("fecha", ""), reverse=True)
    items.sort(key=lambda x: x.get("leida", False))
    return items[:80]
 
 
def contar_notificaciones_no_leidas(notificaciones: list[dict]) -> int:
    return sum(1 for n in notificaciones if not n.get("leida"))
 
 
def listar_correos_con_invitado() -> list[dict]:
    mensajes = store.listar_mensajes_seguimiento()
    reg_map = {r["id"]: r for r in store.listar_registros_seguimiento()}
    filas: list[dict] = []
    for m in mensajes:
        reg = reg_map.get(m.get("registro_id", ""))
        preview = (reg or {}).get("preview") or {}
        filas.append(
            {
                **m,
                "invitado_nombre": _nombre_invitado_preview(preview),
                "invitado_email": preview.get("email") or m.get("email", ""),
                "registro_id": m.get("registro_id"),
            }
        )
    return filas
 
 
def _tick_seguimiento_automatico() -> None:
    regs = store.listar_registros_seguimiento()
    procesar_envios_automaticos(
        regs,
        _buscar_evaluacion_en_memoria,
        _registrar_mensaje_callback,
    )
    for reg in regs:
        store.actualizar_registro(
            reg["id"],
            envios_automaticos_hoy=reg.get("envios_automaticos_hoy") or [],
        )
 
 
def iniciar_planificador_seguimiento() -> None:
    def _loop() -> None:
        while True:
            try:
                _tick_seguimiento_automatico()
            except Exception:
                pass
            time.sleep(60)
 
    hilo = threading.Thread(target=_loop, daemon=True, name="simpe-seguimiento")
    hilo.start()
 
 
def _preparar_despedida_invitado(*, con_aviso_acompanamiento: bool) -> dict:
    return {
        "mensaje": random.choice(FRASES_GRACIAS_INVITADO),
        "datos_curiosos": random.sample(DATOS_CURIOSOS_BIENESTAR, k=2),
        "aviso_acompanamiento": AVISO_ACOMPANAMIENTO_INVITADO if con_aviso_acompanamiento else None,
    }
 
 
def enlaces_ayuda_para_categoria(category: str) -> list[dict]:
    enlaces = list(ENLACES_AYUDA_COMUNES)
    enlaces.extend(ENLACES_AYUDA_POR_AMBIENTE.get(category, []))
    url_inst = (os.getenv("SIMPE_URL_BIENESTAR_INSTITUCIONAL") or "").strip()
    if url_inst:
        enlaces.insert(
            0,
            {
                "titulo": "Bienestar de tu institución",
                "descripcion": "Canal directo de tu colegio, universidad o empresa para apoyo psicosocial.",
                "url": url_inst,
                "etiqueta": "Ir al canal institucional",
                "externo": True,
            },
        )
    return enlaces


def _limpiar_sesion_invitado(*, conservar_eval_id: bool = False) -> None:
    session.pop("simpe_pre", None)
    session.pop("simpe_result", None)
    session.pop("simpe_pending_extended", None)
    if not conservar_eval_id:
        session.pop("simpe_eval_id", None)
    session.pop("guest_preview", None)
    session.pop("thanks_anon_message", None)
    session.pop("thanks_anon_datos", None)
    session.pop("thanks_show_aviso", None)
    session.pop("thanks_voluntario", None)
    session.pop("thanks_registro_completo", None)
    session.pop("thanks_category", None)
 
 
def calculate_age_from_birth_date(birth_date):
    today = date.today()
    return today.year - birth_date.year - ((today.month, today.day) < (birth_date.month, birth_date.day))
 
 
def filtrar_evaluaciones_por_modulo(evals: list[dict], slug: str) -> list[dict]:
    if slug == "general":
        return evals
    if slug == "educacion":
        return [e for e in evals if e.get("ambiente") == "institucion_educativa"]
    if slug == "empresa":
        return [e for e in evals if e.get("ambiente") == "empresa"]
    return []
 
 
def filtrar_registros_por_modulo(regs: list[dict], slug: str) -> list[dict]:
    if slug == "general":
        return regs
    cat = "institucion_educativa" if slug == "educacion" else "empresa"
    return [r for r in regs if r.get("preview", {}).get("category") == cat]
 
 
def _nivel_id_a_bienestar_cuatro(nivel_id: str) -> str:
    """Agrupa los cinco niveles técnicos en cuatro categorías para el gráfico del panel."""
    if nivel_id == "optimo":
        return "bienestar_alto"
    if nivel_id == "moderado":
        return "bienestar_moderado"
    if nivel_id == "transicion":
        return "riesgo_leve"
    return "riesgo_alto"
 
 
def _bucket_edad_empresa(edad: int) -> Optional[str]:
    if 18 <= edad <= 25:
        return "18-25"
    if 26 <= edad <= 35:
        return "26-35"
    if 36 <= edad <= 45:
        return "36-45"
    if 46 <= edad <= 60:
        return "46-60"
    return None
 
 
DASHBOARD_SEMANAS = 12
TRENDS_KEYWORD_EDUCACION = "estrés escolar"
TRENDS_KEYWORD_EMPRESA = "burnout laboral"
 
 
def _ultimas_semanas_labels(semanas: int) -> list[str]:
    today = date.today()
    labels: list[str] = []
    for i in range(semanas - 1, -1, -1):
        d = today - timedelta(days=i * 7)
        iso = d.isocalendar()
        labels.append(f"{iso.year}-W{iso.week:02d}")
    return labels
 
 
def _parse_eval_fecha(fecha_str: str) -> Optional[datetime]:
    if not fecha_str:
        return None
    try:
        return datetime.fromisoformat(fecha_str)
    except ValueError:
        return None
 
 
def _iso_week_label(dt: datetime) -> str:
    iso = dt.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"
 
 
def _indice_malestar_interno(analisis: dict) -> Optional[float]:
    """0 = bienestar alto, 100 = malestar alto (estrés/ánimo bajo en encuesta)."""
    dims = analisis.get("dimensiones") or {}
    puntajes: list[float] = []
    for clave in ("estres_recuperacion", "regulacion_emocional"):
        bloque = dims.get(clave)
        if not bloque:
            continue
        prom = float(bloque.get("promedio_direccional", 3))
        puntajes.append((5.0 - prom) * 25.0)
    if puntajes:
        return round(sum(puntajes) / len(puntajes), 1)
    total = analisis.get("total_direccional")
    if total is not None:
        return round(100.0 - float(total), 1)
    return None
 
 
def _serie_interna_semanal(evals: list[dict], ambiente: str, semanas: int) -> dict[str, Any]:
    labels = _ultimas_semanas_labels(semanas)
    acum: dict[str, list[float]] = {lbl: [] for lbl in labels}
    for ev in evals:
        if ev.get("ambiente") != ambiente:
            continue
        dt = _parse_eval_fecha(ev.get("fecha", ""))
        if not dt:
            continue
        semana = _iso_week_label(dt)
        if semana not in acum:
            continue
        val = _indice_malestar_interno(ev.get("analisis") or {})
        if val is not None:
            acum[semana].append(val)
    data: list[Optional[float]] = []
    for lbl in labels:
        vals = acum[lbl]
        data.append(round(sum(vals) / len(vals), 1) if vals else None)
    return {"labels": labels, "data": data}
 
 
def _linea_comparativa_interna_trends(
    interna: dict[str, Any],
    trends: dict[str, Any],
    *,
    etiqueta_interna: str,
) -> dict[str, Any]:
    keyword = trends.get("keyword", "")
    return {
        "labels": interna["labels"],
        "datasets": [
            {
                "label": etiqueta_interna,
                "data": interna["data"],
                "borderColor": "#1f6feb",
                "backgroundColor": "rgba(31, 111, 235, 0.12)",
                "tension": 0.3,
                "fill": True,
            },
            {
                "label": f"Búsqueda: «{keyword}»",
                "data": trends.get("data", []),
                "borderColor": "#ea580c",
                "backgroundColor": "rgba(234, 88, 12, 0.08)",
                "tension": 0.3,
                "fill": False,
                "borderDash": [6, 4],
            },
        ],
        "trends_available": trends.get("available", False),
        "trends_message": trends.get("message", ""),
    }
 
 
def _series_edad_vs_riesgo(evals: list[dict], ambiente: str, modo: str) -> dict[str, Any]:
    orden = ("bienestar_alto", "bienestar_moderado", "riesgo_leve", "riesgo_alto")
    nombres = {
        "bienestar_alto": "Bienestar alto",
        "bienestar_moderado": "Bienestar moderado",
        "riesgo_leve": "Riesgo leve",
        "riesgo_alto": "Riesgo alto",
    }
    colores = {
        "bienestar_alto": "#22c55e",
        "bienestar_moderado": "#84cc16",
        "riesgo_leve": "#f59e0b",
        "riesgo_alto": "#ef4444",
    }
    if modo == "edu":
        grupos = ["14 años", "15 años", "16 años", "17 años"]
 
        def grupo_edad(edad: object) -> Optional[str]:
            try:
                ai = int(edad)
            except (TypeError, ValueError):
                return None
            if 14 <= ai <= 17:
                return f"{ai} años"
            return None
    else:
        grupos = ["18-30 años", "40-60 años"]
 
        def grupo_edad(edad: object) -> Optional[str]:
            try:
                ai = int(edad)
            except (TypeError, ValueError):
                return None
            if 18 <= ai <= 30:
                return "18-30 años"
            if 40 <= ai <= 60:
                return "40-60 años"
            return None
 
    conteos: dict[str, Counter] = {g: Counter() for g in grupos}
    for ev in evals:
        if ev.get("ambiente") != ambiente:
            continue
        g = grupo_edad(ev.get("edad"))
        if g not in conteos:
            continue
        cat = _nivel_id_a_bienestar_cuatro(ev.get("nivel_id", ""))
        conteos[g][cat] += 1
 
    datasets = [
        {
            "label": nombres[cat],
            "data": [conteos[g].get(cat, 0) for g in grupos],
            "backgroundColor": colores[cat],
        }
        for cat in orden
    ]
    return {"labels": grupos, "datasets": datasets}
 
 
def datos_graficos_dashboard(evals: list[dict]) -> dict:
    """Series para Chart.js a partir de evaluaciones en memoria."""
    edu = sum(1 for e in evals if e.get("ambiente") == "institucion_educativa")
    emp = sum(1 for e in evals if e.get("ambiente") == "empresa")
 
    orden_bienestar = ("bienestar_alto", "bienestar_moderado", "riesgo_leve", "riesgo_alto")
    etiquetas_bienestar = {
        "bienestar_alto": "Bienestar alto",
        "bienestar_moderado": "Bienestar moderado",
        "riesgo_leve": "Riesgo leve",
        "riesgo_alto": "Riesgo alto",
    }
    conteo_b = Counter(_nivel_id_a_bienestar_cuatro(e.get("nivel_id", "")) for e in evals)
 
    edades_edu = [e.get("edad") for e in evals if e.get("ambiente") == "institucion_educativa"]
    conteo_edu = Counter()
    otras_edu = 0
    for a in edades_edu:
        if a is None:
            continue
        try:
            ai = int(a)
        except (TypeError, ValueError):
            continue
        if 14 <= ai <= 17:
            conteo_edu[str(ai)] += 1
        else:
            otras_edu += 1
 
    labels_edu = ["14 años", "15 años", "16 años", "17 años"]
    data_edu = [conteo_edu.get(str(y), 0) for y in (14, 15, 16, 17)]
    if otras_edu:
        labels_edu = labels_edu + ["Otras edades"]
        data_edu = data_edu + [otras_edu]
 
    labels_emp_ord = ["18-25", "26-35", "36-45", "46-60"]
    conteo_emp = Counter()
    otras_emp = 0
    for e in evals:
        if e.get("ambiente") != "empresa":
            continue
        a = e.get("edad")
        if a is None:
            continue
        try:
            ai = int(a)
        except (TypeError, ValueError):
            continue
        b = _bucket_edad_empresa(ai)
        if b:
            conteo_emp[b] += 1
        else:
            otras_emp += 1
    data_emp = [conteo_emp.get(lbl, 0) for lbl in labels_emp_ord]
    if otras_emp:
        labels_emp_ord = labels_emp_ord + ["Otras edades"]
        data_emp = data_emp + [otras_emp]
 
    semanas = DASHBOARD_SEMANAS
    interna_edu = _serie_interna_semanal(evals, "institucion_educativa", semanas)
    interna_emp = _serie_interna_semanal(evals, "empresa", semanas)
    with ThreadPoolExecutor(max_workers=2) as pool:
        fut_edu = pool.submit(fetch_interest_weekly, TRENDS_KEYWORD_EDUCACION, weeks=semanas)
        fut_emp = pool.submit(fetch_interest_weekly, TRENDS_KEYWORD_EMPRESA, weeks=semanas)
        trends_edu = fut_edu.result()
        trends_emp = fut_emp.result()
 
    return {
        "line_compare_edu": _linea_comparativa_interna_trends(
            interna_edu,
            trends_edu,
            etiqueta_interna="Malestar interno (encuestas SIMPE, 14–17 años)",
        ),
        "line_compare_emp": _linea_comparativa_interna_trends(
            interna_emp,
            trends_emp,
            etiqueta_interna="Malestar interno (encuestas SIMPE, 18–60 años)",
        ),
        "bar_edad_riesgo_edu": _series_edad_vs_riesgo(evals, "institucion_educativa", "edu"),
        "bar_edad_riesgo_emp": _series_edad_vs_riesgo(evals, "empresa", "emp"),
        "pie_entorno": {
            "labels": ["Institución educativa", "Ambiente empresarial"],
            "data": [edu, emp],
        },
        "bar_bienestar": {
            "labels": [etiquetas_bienestar[k] for k in orden_bienestar],
            "data": [conteo_b.get(k, 0) for k in orden_bienestar],
        },
        "bar_edad_edu": {"labels": labels_edu, "data": data_edu},
        "bar_edad_emp": {"labels": labels_emp_ord, "data": data_emp},
    }
 
 
MODULO_META = {
    "general": {
        "titulo": "Información general",
        "descripcion": "Todas las evaluaciones y registros.",
    },
    "educacion": {
        "titulo": "Institución educativa",
        "descripcion": "Ambiente educativo.",
    },
    "empresa": {
        "titulo": "Ambiente empresarial",
        "descripcion": "Ambiente laboral.",
    },
}
 
 
@app.route("/")
def home():
    return render_template("index.html")
 
 
@app.route("/invitado/informacion-legal")
def guest_informacion_legal():
    return render_template("guest/informacion_legal.html")
 
 
@app.route("/invitado/previo", methods=["GET", "POST"])
def guest_pre():
    """Ambiente y edad antes del formulario SIMPE."""
    if request.method == "POST":
        if request.form.get("acepto_terminos_previo") != "1":
            flash("Debes aceptar los términos y el tratamiento de datos para continuar.", "danger")
            return redirect(url_for("guest_pre"))
        age_raw = request.form.get("age", "").strip()
        category = request.form.get("category", "").strip()
 
        try:
            age_value = int(age_raw)
        except ValueError:
            flash("Indica una edad valida.", "danger")
            return redirect(url_for("guest_pre"))
 
        if category not in {"institucion_educativa", "empresa"}:
            flash("Selecciona un ambiente valido.", "danger")
            return redirect(url_for("guest_pre"))
 
        if category == "institucion_educativa":
            if not (14 <= age_value <= 17):
                flash("En institución educativa la edad debe estar entre 14 y 17 años.", "danger")
                return redirect(url_for("guest_pre"))
        elif category == "empresa":
            if not (18 <= age_value <= 60):
                flash("En ambiente empresarial la edad debe estar entre 18 y 60 años.", "danger")
                return redirect(url_for("guest_pre"))
 
        session["simpe_pre"] = {"age": age_value, "category": category}
        session.pop("simpe_result", None)
        session.pop("simpe_pending_extended", None)
        store.registrar_consentimiento(
            tipo="previo_evaluacion",
            institucion_id=store.institucion_id_desde_entorno(category),
            ip_origen=request.remote_addr,
            user_agent=request.headers.get("User-Agent"),
        )
        return redirect(url_for("guest_form"))
 
    return render_template("guest/previo.html")
 
 
@app.route("/invitado/formulario", methods=["GET", "POST"])
def guest_form():
    pre = session.get("simpe_pre")
    if not pre:
        flash("Primero indica tu ambiente y edad.", "warning")
        return redirect(url_for("guest_pre"))
 
    category = pre["category"]
    items = items_for_category(category)
 
    if request.method == "POST":
        if request.form.get("acepto_tratamiento_cuestionario") != "1":
            flash("Debes aceptar el tratamiento de datos de esta evaluación para enviar el cuestionario.", "danger")
            return redirect(url_for("guest_form"))
        raw_by_id = {}
        for item in items:
            key = f"item_{item.id}"
            val = request.form.get(key, "").strip()
            try:
                raw_by_id[item.id] = int(val)
            except ValueError:
                flash("Responde todos los ítems con una opción válida.", "danger")
                return redirect(url_for("guest_form"))
 
        try:
            analysis = analyze_responses(category, raw_by_id)
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("guest_form"))

        caso_psicologico = request.form.get("caso_psicologico", "").strip()
        if caso_psicologico:
            analysis["caso_psicologico"] = caso_psicologico[:4000]

        analysis["edad"] = pre["age"]
        analysis["categoria"] = category
        total = analysis["total_direccional"]
        needs_extended = total < UMBRAL_SIN_DATOS_EXTENDIDOS
        eid = registrar_evaluacion(
            analysis,
            needs_extended,
            acepto_tratamiento_respuestas=True,
            respuestas_raw=raw_by_id,
        )
        store.vincular_consentimiento_evaluacion(
            int(eid),
            "cuestionario",
            store.institucion_id_desde_entorno(category),
        )
        session["simpe_eval_id"] = eid
        if needs_extended:
            session["simpe_result"] = analysis
            session["simpe_pending_extended"] = True
            flash(
                "Para poder ofrecerte seguimiento institucional, completa el registro con tus datos de contacto.",
                "warning",
            )
            return redirect(url_for("guest_register"))
        session.pop("simpe_result", None)
        session.pop("simpe_pending_extended", None)
        despedida = _preparar_despedida_invitado(con_aviso_acompanamiento=False)
        session["thanks_anon_message"] = despedida["mensaje"]
        session["thanks_anon_datos"] = despedida["datos_curiosos"]
        session["thanks_show_aviso"] = False
        session["thanks_voluntario"] = True
        session["thanks_category"] = category
        return redirect(url_for("guest_thanks_anon"))
 
    return render_template(
        "guest/formulario.html",
        items=items,
        likert=LIKERT_LABELS,
        category=category,
    )
 
 
@app.route("/invitado/resultado")
def guest_resultado():
    """Los invitados no ven resultados detallados; solo redirección útil si quedó sesión interrumpida."""
    if session.get("simpe_pending_extended"):
        return redirect(url_for("guest_register"))
    flash("En modo invitado no se muestran los resultados numéricos de la evaluación.", "info")
    return redirect(url_for("guest_pre"))
 
 
@app.route("/invitado/finalizado-anonimo")
def guest_thanks_anon():
    mensaje = session.pop("thanks_anon_message", None)
    datos_curiosos = session.pop("thanks_anon_datos", None)
    show_aviso = session.pop("thanks_show_aviso", False)
    voluntario = session.pop("thanks_voluntario", False)
    registro_completo = session.pop("thanks_registro_completo", False)
    category = session.pop("thanks_category", "institucion_educativa")
    if not mensaje:
        flash("No hay una página de agradecimiento para mostrar.", "warning")
        return redirect(url_for("guest_pre"))
    eval_id = session.get("simpe_eval_id")
    mostrar_ayuda = voluntario or registro_completo
    _limpiar_sesion_invitado(conservar_eval_id=bool(voluntario and eval_id))
    return render_template(
        "guest/thanks_anon.html",
        mensaje=mensaje,
        datos_curiosos=(datos_curiosos or []) if voluntario else [],
        aviso_acompanamiento=AVISO_ACOMPANAMIENTO_INVITADO if show_aviso else None,
        mostrar_recursos_ayuda=mostrar_ayuda,
        registro_completo=registro_completo,
        enlaces_ayuda=enlaces_ayuda_para_categoria(category) if mostrar_ayuda else [],
        puede_solicitar_cita=bool(voluntario and eval_id),
        evaluacion_id=str(eval_id) if eval_id else "",
    )


@app.route("/invitado/recomendaciones", methods=["POST"])
def guest_recomendaciones():
    texto = (request.form.get("recomendacion", "") or "").strip()
    evaluacion_id = (request.form.get("evaluacion_id", "") or "").strip()
    if not texto:
        flash("Escribe una recomendación antes de enviar.", "warning")
        return redirect(request.referrer or url_for("home"))
    store.registrar_recomendacion_producto(
        texto=texto[:4000],
        evaluacion_id=evaluacion_id or None,
        ip_origen=request.remote_addr,
        user_agent=request.headers.get("User-Agent"),
    )
    flash("¡Gracias! Tu recomendación fue registrada.", "success")
    return redirect(url_for("home"))


@app.route("/invitado/solicitar-cita", methods=["GET", "POST"])
def guest_solicitar_cita():
    eval_id = session.get("simpe_eval_id")
    if not eval_id:
        flash("Para solicitar una cita, primero completa la evaluación.", "warning")
        return redirect(url_for("guest_pre"))

    evaluacion = buscar_evaluacion(eval_id)
    if not evaluacion:
        flash("No encontramos tu evaluación. Vuelve a iniciar el proceso.", "warning")
        return redirect(url_for("guest_pre"))

    category = evaluacion.get("ambiente", "institucion_educativa")
    pre = session.get("simpe_pre") or {}
    default_age = pre.get("age") or evaluacion.get("edad")

    if request.method == "POST":
        if request.form.get("acepto_contacto_cita") != "1":
            flash("Debes autorizar el contacto para gestionar tu solicitud de cita.", "danger")
            return redirect(url_for("guest_solicitar_cita"))

        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        mensaje = request.form.get("mensaje", "").strip()
        modalidad = _normalizar_modalidad_cita(request.form.get("modalidad_preferida", "presencial"))

        if not first_name or not last_name:
            flash("Indica tu nombre completo.", "danger")
            return redirect(url_for("guest_solicitar_cita"))
        if not email or "@" not in email:
            flash("Indica un correo electrónico válido.", "danger")
            return redirect(url_for("guest_solicitar_cita"))
        if not _es_telefono_valido(phone):
            flash("Indica un teléfono válido (solo números, 7 a 15 dígitos).", "danger")
            return redirect(url_for("guest_solicitar_cita"))

        birth_date_in = (request.form.get("birth_date", "") or "").strip()
        if birth_date_in:
            try:
                age_value = _edad_desde_fecha_nacimiento(birth_date_in)
            except ValueError:
                age_value = int(evaluacion.get("edad") or 18)
        else:
            try:
                age_value = int(request.form.get("age", default_age) or default_age)
            except (TypeError, ValueError):
                age_value = int(evaluacion.get("edad") or 18)

        preview = {
            "first_name": first_name,
            "last_name": last_name,
            "document": "",
            "birth_date": birth_date_in or fecha_nacimiento_desde_edad(age_value),
            "email": email,
            "gender": request.form.get("gender", "").strip(),
            "age": age_value,
            "phone": phone,
            "neighborhood": request.form.get("neighborhood", "").strip(),
            "category": category,
            "institution": request.form.get("institution", "").strip(),
            "grade": request.form.get("grade", "").strip(),
            "company": request.form.get("company", "").strip(),
            "position": request.form.get("position", "").strip(),
            "area": request.form.get("area", "").strip(),
        }
        registro_id = registrar_seguimiento(preview, evaluacion_id=eval_id)
        notas = (
            f"Solicitud voluntaria de cita. Modalidad preferida: "
            f"{'Virtual' if modalidad == 'virtual' else 'Presencial'}."
        )
        if mensaje:
            notas += f" Mensaje: {mensaje[:400]}"
        store.actualizar_registro(
            registro_id,
            solicitud_cita_voluntaria=True,
            seguimiento_automatico_pausado=True,
        )

        asunto = "Recibimos tu solicitud de cita — SIMPE"
        cuerpo = (
            f"Hola, {first_name}.\n\n"
            "Hemos recibido tu solicitud para agendar una cita de acompañamiento psicológico. "
            "Un profesional del equipo de bienestar se pondrá en contacto contigo pronto "
            f"al correo {email} o al teléfono que indicaste.\n\n"
            f"Modalidad preferida: {'Virtual' if modalidad == 'virtual' else 'Presencial'}.\n"
        )
        if mensaje:
            cuerpo += f"\nTu mensaje: {mensaje}\n"
        cuerpo += "\nSi la situación es urgente, también puedes llamar a la línea 106 (Colombia).\n\nEquipo SIMPE"
        ok, detalle = enviar_correo(email, asunto, cuerpo)
        registrar_mensaje_seguimiento(
            registro_id=registro_id,
            texto=cuerpo,
            asunto=asunto,
            email=email,
            automatico=False,
            enviado_por="sistema-solicitud-cita",
            envio_ok=ok,
            detalle_envio=detalle,
        )

        _limpiar_sesion_invitado()
        session["thanks_anon_message"] = (
            "Tu solicitud de cita fue registrada. Mantente pendiente de tu correo electrónico: "
            "allí recibirás la confirmación y un profesional te contactará para coordinar fecha y hora."
        )
        session["thanks_anon_datos"] = []
        session["thanks_show_aviso"] = False
        session["thanks_voluntario"] = True
        session["thanks_category"] = category
        flash(
            "Solicitud enviada correctamente." if ok else f"Solicitud guardada. Aviso por correo: {detalle}",
            "success" if ok else "warning",
        )
        return redirect(url_for("guest_thanks_anon"))

    return render_template(
        "guest/solicitar_cita.html",
        evaluacion=evaluacion,
        category=category,
        default_age=default_age,
        enlaces_ayuda=enlaces_ayuda_para_categoria(category),
    )
 
 
@app.route("/invitado/registro", methods=["GET", "POST"])
def guest_register():
    if not session.get("simpe_pending_extended"):
        flash("El registro detallado solo se solicita cuando el resultado sugiere seguimiento.", "info")
        return redirect(url_for("guest_pre"))
 
    if request.method == "POST":
        first_name = request.form.get("first_name", "").strip()
        last_name = request.form.get("last_name", "").strip()
        document = request.form.get("document", "").strip()
        email = request.form.get("email", "").strip()
        gender = request.form.get("gender", "").strip()
        phone = request.form.get("phone", "").strip()
        neighborhood = request.form.get("neighborhood", "").strip()
        category = request.form.get("category", "").strip()
        institution = request.form.get("institution", "").strip()
        grade = request.form.get("grade", "").strip()
        company = request.form.get("company", "").strip()
        position = request.form.get("position", "").strip()
        area = request.form.get("area", "").strip()
 
        if request.form.get("acepto_terminos_registro") != "1" or request.form.get("acepto_tratamiento_datos_registro") != "1":
            flash("Debes aceptar los términos y el tratamiento de datos personales para continuar.", "danger")
            return redirect(url_for("guest_register"))
 
        pre = session.get("simpe_pre") or {}
        birth_date = (request.form.get("birth_date", "") or "").strip()
        if birth_date:
            try:
                age_value = _edad_desde_fecha_nacimiento(birth_date)
            except ValueError:
                flash("Indica una fecha de nacimiento válida.", "danger")
                return redirect(url_for("guest_register"))
        else:
            age_raw = request.form.get("age", "").strip()
            if not age_raw:
                age_raw = str(pre.get("age") or "")
            try:
                age_value = int(age_raw)
            except (TypeError, ValueError):
                flash("Indica una edad válida.", "danger")
                return redirect(url_for("guest_register"))
 
        if not email or "@" not in email:
            flash("Indica un correo electrónico válido.", "danger")
            return redirect(url_for("guest_register"))
 
        if not _es_documento_valido(document):
            flash("El documento de identidad debe contener solo números (5 a 15 dígitos).", "danger")
            return redirect(url_for("guest_register"))
 
        if not _es_telefono_valido(phone):
            flash("El teléfono debe contener solo números (7 a 15 dígitos).", "danger")
            return redirect(url_for("guest_register"))
 
        if not birth_date:
            birth_date = fecha_nacimiento_desde_edad(age_value)
 
        category = category or pre.get("category", "")
        if category not in {"institucion_educativa", "empresa"}:
            flash("Selecciona un ambiente valido.", "danger")
            return redirect(url_for("guest_register"))
 
        if category == "institucion_educativa" and not all([institution, grade]):
            flash("Debes completar institucion y grado.", "danger")
            return redirect(url_for("guest_register"))
 
        if category == "empresa" and not all([company, position, area]):
            flash("Debes completar empresa, cargo y area.", "danger")
            return redirect(url_for("guest_register"))
 
        preview = {
            "first_name": first_name,
            "last_name": last_name,
            "document": document,
            "birth_date": birth_date,
            "email": email,
            "gender": gender,
            "age": age_value,
            "phone": phone,
            "neighborhood": neighborhood,
            "category": category,
            "institution": institution,
            "grade": grade,
            "company": company,
            "position": position,
            "area": area,
            "consentimiento_registro": {
                "terminos_condiciones": True,
                "tratamiento_datos_personales": True,
                "registrado_en": datetime.now().replace(microsecond=0).isoformat(),
            },
        }
        eval_id = session.get("simpe_eval_id")
        session["guest_preview"] = preview
        registro_id = registrar_seguimiento(preview, evaluacion_id=eval_id)

        asunto_registro = "Registro recibido — SIMPE"
        cuerpo_registro = (
            f"Hola, {first_name}.\n\n"
            f"{MENSAJE_GRACIAS_REGISTRO_SEGUIMIENTO}\n\n"
            "Si necesitas apoyo urgente antes de tu cita, puedes llamar a la línea 106 en Colombia.\n\n"
            "Equipo SIMPE"
        )
        ok_mail, detalle_mail = enviar_correo(email, asunto_registro, cuerpo_registro)
        registrar_mensaje_seguimiento(
            registro_id=registro_id,
            texto=cuerpo_registro,
            asunto=asunto_registro,
            email=email,
            automatico=False,
            enviado_por="sistema-registro",
            envio_ok=ok_mail,
            detalle_envio=detalle_mail,
        )

        session["thanks_anon_message"] = MENSAJE_GRACIAS_REGISTRO_SEGUIMIENTO
        session["thanks_anon_datos"] = []
        session["thanks_show_aviso"] = True
        session["thanks_registro_completo"] = True
        session["thanks_category"] = category
        session.pop("simpe_pending_extended", None)
        session.pop("simpe_result", None)
        if not ok_mail:
            flash(
                f"Registro guardado. No pudimos enviar el correo de confirmación: {detalle_mail}",
                "warning",
            )
        return redirect(url_for("guest_thanks_anon"))
 
    pre = session.get("simpe_pre") or {}
    resultado = session.get("simpe_result") or {}
    default_category = pre.get("category") or resultado.get("categoria", "")
    default_age = pre.get("age")
    default_birth_date = ""
    if default_age is not None:
        try:
            default_birth_date = fecha_nacimiento_desde_edad(int(default_age))
        except (TypeError, ValueError):
            default_birth_date = ""
    return render_template(
        "guest/register.html",
        default_category=default_category,
        default_age=default_age,
        default_birth_date=default_birth_date,
    )
 
 
@app.route("/invitado/finalizado")
def guest_thanks():
    return redirect(url_for("guest_thanks_anon"))
 
 
@app.before_request
def _cargar_herramientas_admin():
    if not request.path.startswith("/admin") or request.endpoint == "admin_login":
        return
    if "admin_session" not in session:
        return
    evals = store.listar_evaluaciones()
    regs = store.listar_registros_seguimiento()
    notifs = construir_notificaciones_admin(regs, evals)
    g.admin_notificaciones = notifs
    g.admin_notificaciones_no_leidas = contar_notificaciones_no_leidas(notifs)
    g.admin_registros_seguimiento = registros_con_seguimiento_activo(regs, evals)
    g.admin_horarios_seguimiento = HORARIOS_SEGUIMIENTO_TEXTO
 
 
@app.context_processor
def _inyectar_admin_global():
    if "admin_session" not in session:
        return {}
    return {
        "admin_notificaciones": getattr(g, "admin_notificaciones", []),
        "admin_notificaciones_no_leidas": getattr(g, "admin_notificaciones_no_leidas", 0),
        "admin_registros_seguimiento": getattr(g, "admin_registros_seguimiento", []),
        "admin_horarios_seguimiento": getattr(g, "admin_horarios_seguimiento", {}),
    }
 
 
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        password = request.form.get("password", "").strip()
 
        if not identifier or not password:
            flash("Ingresa correo y contrasena.", "danger")
            return redirect(url_for("admin_login"))
 
        usuario = store.autenticar_usuario(identifier, password)
        if not usuario:
            flash("Correo o contrasena incorrectos.", "danger")
            return redirect(url_for("admin_login"))
 
        session["admin_session"] = usuario
        return redirect(url_for("admin_dashboard"))
 
    return render_template("admin/login.html")
 
 
@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_session", None)
    flash("Sesion cerrada.", "info")
    return redirect(url_for("home"))
 
 
@app.route("/admin/dashboard")
def admin_dashboard():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    evals = store.listar_evaluaciones()
    regs = store.listar_registros_seguimiento()
    total_edu = sum(1 for e in evals if e.get("ambiente") == "institucion_educativa")
    total_emp = sum(1 for e in evals if e.get("ambiente") == "empresa")
    regs_edu = sum(1 for r in regs if r.get("preview", {}).get("category") == "institucion_educativa")
    regs_emp = sum(1 for r in regs if r.get("preview", {}).get("category") == "empresa")
    admin_nombre = session.get("admin_session", {}).get("nombre", "").strip() or "Administrador"
    charts = datos_graficos_dashboard(evals)
    return render_template(
        "admin/dashboard_hub.html",
        admin_nombre=admin_nombre,
        total_evaluaciones=len(evals),
        total_registros=len(regs),
        total_edu=total_edu,
        total_emp=total_emp,
        regs_edu=regs_edu,
        regs_emp=regs_emp,
        charts=charts,
    )
 
 
@app.route("/admin/modulo/<slug>")
def admin_modulo(slug):
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    if slug not in MODULO_META:
        abort(404)
    evals_all = store.listar_evaluaciones()
    regs_all = store.listar_registros_seguimiento()
    evals = filtrar_evaluaciones_por_modulo(evals_all, slug)
    regs = filtrar_registros_por_modulo(regs_all, slug)
    conteo_nivel = Counter(e["nivel_id"] for e in evals)
    seguimiento = sum(1 for e in evals if e["requiere_seguimiento"])
    meta = MODULO_META[slug]
    return render_template(
        "admin/modulo.html",
        modulo_slug=slug,
        modulo_activo=slug,
        titulo_modulo=meta["titulo"],
        descripcion_modulo=meta["descripcion"],
        evaluaciones=evals,
        registros=regs,
        conteo_nivel=dict(conteo_nivel) if evals else {},
        total_evaluaciones=len(evals),
        total_registros=len(regs),
        seguimiento_sugerido=seguimiento,
    )
 
 
@app.route("/admin/bandeja")
def admin_bandeja():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    evals = store.listar_evaluaciones()
    regs = store.listar_registros_seguimiento()
    notificaciones = construir_notificaciones_admin(regs, evals)
    no_leidas = contar_notificaciones_no_leidas(notificaciones)
    return render_template(
        "admin/bandeja.html",
        notificaciones=notificaciones,
        no_leidas=no_leidas,
    )
 
 
@app.route("/admin/bandeja/abrir/<notif_id>")
def admin_bandeja_abrir(notif_id):
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    evals = store.listar_evaluaciones()
    regs = store.listar_registros_seguimiento()
    notificaciones = construir_notificaciones_admin(regs, evals)
    destino = next((n for n in notificaciones if n["id"] == notif_id), None)
    marcar_notificacion_vista(notif_id)
    if destino:
        return redirect(destino["url"])
    flash("Notificación no encontrada.", "warning")
    return redirect(url_for("admin_bandeja"))
 
 
@app.route("/admin/bandeja/marcar-todas", methods=["POST"])
def admin_bandeja_marcar_todas():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    evals = store.listar_evaluaciones()
    regs = store.listar_registros_seguimiento()
    notificaciones = construir_notificaciones_admin(regs, evals)
    marcar_todas_notificaciones_vistas([n["id"] for n in notificaciones])
    flash("Todas las notificaciones marcadas como vistas.", "success")
    return redirect(url_for("admin_bandeja"))
 
 
@app.route("/admin/bandeja/agendar/<notif_id>", methods=["GET", "POST"])
def admin_agendar_cita(notif_id):
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
 
    # notif_id tiene formato "cita-{registro_id}"
    registro_id = notif_id.removeprefix("cita-")
    registro = buscar_registro(registro_id)
    if not registro:
        flash("Registro de invitado no encontrado.", "warning")
        return redirect(url_for("admin_bandeja"))
 
    evals = store.listar_evaluaciones()
    regs = store.listar_registros_seguimiento()
    notificaciones = construir_notificaciones_admin(regs, evals)
    notificacion = next((n for n in notificaciones if n["id"] == notif_id), None)
 
    if request.method == "POST":
        creado_por = session.get("admin_session", {}).get("nombre", "Psicólogo")
        _, detalle = _guardar_cita_desde_formulario(
            registro,
            cita_fecha=request.form.get("cita_fecha", "").strip(),
            cita_hora=request.form.get("cita_hora", "").strip(),
            cita_modalidad=request.form.get("cita_modalidad", "presencial"),
            cita_notas=request.form.get("cita_notas", "").strip(),
            creado_por=creado_por,
        )
        if detalle and detalle.startswith(("Indica", "Fecha")):
            flash(detalle, "warning")
            return redirect(url_for("admin_agendar_cita", notif_id=notif_id))
        marcar_notificacion_vista(notif_id)
        flash(f"✅ {detalle}", "success" if detalle and "enviada" in detalle.lower() else "info")
        return redirect(url_for("admin_invitado_detalle", rid=registro_id))
 
    evaluacion = None
    if registro.get("evaluacion_id"):
        evaluacion = buscar_evaluacion(registro["evaluacion_id"])
    return render_template(
        "admin/agendar_cita.html",
        notificacion=notificacion,
        registro=registro,
        preview=registro.get("preview") or {},
        evaluacion=evaluacion,
        notif_id=notif_id,
    )
 
 
@app.route("/admin/correos")
def admin_correos():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    correos = listar_correos_con_invitado()
    regs_activos = registros_con_seguimiento_activo(
        store.listar_registros_seguimiento(),
        store.listar_evaluaciones(),
    )
    return render_template(
        "admin/correos.html",
        correos=correos,
        registros_seguimiento=regs_activos,
        horarios_automaticos=HORARIOS_SEGUIMIENTO_TEXTO,
    )
 
 
@app.route("/admin/invitado")
def admin_invitado_detalle():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    rid = request.args.get("rid", "").strip()
    eid = request.args.get("eid", "").strip()
    registro = buscar_registro(rid) if rid else None
    evaluacion = None
    if registro and registro.get("evaluacion_id"):
        evaluacion = buscar_evaluacion(registro["evaluacion_id"])
    elif eid:
        evaluacion = buscar_evaluacion(eid)
    if not registro and not evaluacion:
        flash("Invitado o evaluación no encontrados.", "warning")
        return redirect(url_for("admin_dashboard"))
    mensajes = mensajes_para_invitado(registro["id"]) if registro else []
    citas = store.listar_citas_registro(registro["id"]) if registro else []
    informe = informe_tecnico(evaluacion["analisis"]) if evaluacion else None
    origen = request.args.get("origen", "general")
    if origen not in MODULO_META:
        origen = "general"
    horario_auto = None
    preview = registro.get("preview") if registro else None
    if preview:
        horario_auto = HORARIOS_SEGUIMIENTO_TEXTO.get(preview.get("category", ""))
    return render_template(
        "admin/invitado_detalle.html",
        registro=registro,
        preview=preview,
        evaluacion=evaluacion,
        informe=informe,
        mensajes_enviados=mensajes,
        citas=citas,
        volver_modulo_slug=origen,
        horario_automatico=horario_auto,
    )
 
 
@app.route("/admin/seguimiento/enviar", methods=["POST"])
def admin_seguimiento_enviar():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    asunto = request.form.get("asunto", "").strip() or "Mensaje de bienestar — SIMPE"
    mensaje_custom = request.form.get("mensaje_custom", "").strip()
    origen = request.form.get("origen", "")
    enviado_por = session.get("admin_session", {}).get("identifier", "psicólogo")

    registro_ids = [x.strip() for x in request.form.getlist("registro_ids") if x.strip()]
    if not registro_ids:
        rid = request.form.get("registro_id", "").strip()
        if rid:
            registro_ids = [rid]
    if request.form.get("enviar_todos") == "1":
        regs_activos = registros_con_seguimiento_activo(
            store.listar_registros_seguimiento(),
            store.listar_evaluaciones(),
        )
        registro_ids = [r["id"] for r in regs_activos]

    if not registro_ids:
        flash("Selecciona al menos un invitado.", "warning")
        return redirect(url_for("admin_correos") if origen == "correos" else url_for("admin_dashboard"))
    if not mensaje_custom:
        flash("Escribe el mensaje a enviar.", "warning")
        if origen == "correos":
            return redirect(url_for("admin_correos"))
        return redirect(url_for("admin_invitado_detalle", rid=registro_ids[0]))

    exitos = 0
    fallos = 0
    for registro_id in registro_ids:
        registro = buscar_registro(registro_id)
        if not registro:
            fallos += 1
            continue
        ok, _ = enviar_mensaje_manual_psicologo(registro, asunto, mensaje_custom, enviado_por)
        if ok:
            exitos += 1
        else:
            fallos += 1

    if len(registro_ids) == 1:
        registro = buscar_registro(registro_ids[0])
        if registro:
            preview = registro.get("preview") or {}
            email = (preview.get("email") or "").strip()
            if not email:
                flash("El invitado no tiene correo registrado.", "danger")
            elif fallos:
                flash("No se pudo enviar el correo.", "danger")
            else:
                flash("Correo enviado correctamente.", "success")
    else:
        flash(
            f"Envío masivo: {exitos} correo(s) enviado(s), {fallos} no enviado(s).",
            "success" if exitos and not fallos else ("warning" if exitos else "danger"),
        )

    if origen == "correos":
        return redirect(url_for("admin_correos"))
    if len(registro_ids) == 1:
        return redirect(url_for("admin_invitado_detalle", rid=registro_ids[0]))
    return redirect(url_for("admin_correos"))


@app.route("/admin/correos/publicar-manual", methods=["POST"])
def admin_correos_publicar_manual():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    titulo = request.form.get("titulo_manual", "").strip() or "Manual de bienestar — SIMPE"
    contenido = request.form.get("contenido_manual", "").strip()
    if not contenido:
        flash("Escribe el contenido del manual.", "warning")
        return redirect(url_for("admin_correos"))

    registro_ids = [x.strip() for x in request.form.getlist("registro_ids_manual") if x.strip()]
    if request.form.get("manual_todos") == "1":
        regs_activos = registros_con_seguimiento_activo(
            store.listar_registros_seguimiento(),
            store.listar_evaluaciones(),
        )
        registro_ids = [r["id"] for r in regs_activos]
    registros = [buscar_registro(rid) for rid in registro_ids]
    registros = [r for r in registros if r]
    if not registros:
        flash("Selecciona al menos un destinatario con registro activo.", "warning")
        return redirect(url_for("admin_correos"))

    enviado_por = session.get("admin_session", {}).get("identifier", "psicólogo")
    exitos, fallos, detalles = enviar_manual_publicado(
        registros,
        titulo=titulo,
        contenido=contenido,
        enviado_por=enviado_por,
    )
    if exitos and not fallos:
        flash(f"Manual publicado y enviado por correo a {exitos} destinatario(s).", "success")
    elif exitos:
        flash(f"Manual enviado a {exitos} destinatario(s); {fallos} fallaron.", "warning")
    else:
        msg = detalles[0] if detalles else "No se pudo enviar el manual."
        flash(msg, "danger")
    return redirect(url_for("admin_correos"))


def _redirect_tras_consentimiento(
    origen: str,
    registro_id: str,
    *,
    invitado_id: str = "",
) -> Any:
    if origen == "consentimiento":
        invitacion_id = invitado_id  # parámetro reutilizado: id de invitación
        if invitacion_id:
            return redirect(url_for("admin_consentimiento", sel=invitacion_id))
        return redirect(url_for("admin_consentimiento"))
    if registro_id:
        slug = origen if origen in MODULO_META else "general"
        return redirect(url_for("admin_invitado_detalle", rid=registro_id, origen=slug))
    slug = origen if origen in MODULO_META else "general"
    return redirect(url_for("admin_modulo", slug=slug))


@app.route("/admin/consentimiento")
def admin_consentimiento():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))

    items = store.listar_invitaciones_consentimiento()
    sel = request.args.get("sel", "").strip()
    seleccionado = next((it for it in items if it["id"] == sel), None)

    prefill_nombre = request.args.get("nombre", "").strip()
    prefill_correo = request.args.get("correo", "").strip()
    prefill_invitado_id = request.args.get("invitado_id", "").strip()

    return render_template(
        "admin/consentimiento.html",
        items=items,
        seleccionado=seleccionado,
        sel_id=sel,
        prefill_nombre=prefill_nombre,
        prefill_correo=prefill_correo,
        prefill_invitado_id=prefill_invitado_id,
    )


@app.route("/admin/consentimiento/estado", methods=["POST"])
def admin_consentimiento_estado():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    invitacion_id = request.form.get("invitacion_id", "").strip()
    recibido = request.form.get("consentimiento_recibido", "0") == "1"
    origen = request.form.get("origen", "general")
    registro_id = request.form.get("registro_id", "").strip()
    if not invitacion_id:
        flash("Invitación no identificada.", "warning")
        return _redirect_tras_consentimiento(origen, registro_id, invitado_id=invitacion_id)
    store.actualizar_firmado_invitacion(invitacion_id, firmado=recibido)
    flash(
        "Marcado como firmado." if recibido else "Marcado como en espera de firma.",
        "success",
    )
    return _redirect_tras_consentimiento(origen, registro_id, invitado_id=invitacion_id)


@app.route("/admin/consentimiento/enviar", methods=["POST"])
def admin_consentimiento_enviar():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    nombre_menor = request.form.get("nombre_menor", "").strip()
    correo_acudiente = request.form.get("correo_acudiente", "").strip()
    origen = request.form.get("origen", "general")
    registro_id = request.form.get("registro_id", "").strip()
    invitado_id_opcional = request.form.get("invitado_id_opcional", "").strip()

    if not nombre_menor:
        flash("Indica el nombre del menor.", "danger")
        return _redirect_tras_consentimiento(origen, registro_id)
    if not correo_acudiente or "@" not in correo_acudiente:
        flash("Indica un correo electrónico válido del acudiente.", "danger")
        return _redirect_tras_consentimiento(origen, registro_id)

    enviado_por = session.get("admin_session", {}).get("identifier", "psicólogo")
    invitado_int: Optional[int] = None
    if invitado_id_opcional:
        try:
            invitado_int = int(invitado_id_opcional)
        except (TypeError, ValueError):
            invitado_int = None

    asunto, html_interno, _ = cuerpo_consentimiento_padre_html(nombre_menor)
    ok, detalle = enviar_correo_simpe(
        correo_acudiente,
        asunto,
        titulo="Consentimiento informado — SIMPE",
        contenido_html=html_interno,
    )

    invitacion_id = store.crear_invitacion_consentimiento(
        nombre_menor=nombre_menor,
        correo_acudiente=correo_acudiente,
        enviado_por=enviado_por,
        invitado_id=invitado_int,
    )

    if ok:
        flash(f"Invitación enviada a {correo_acudiente}. Aparece en la lista de la izquierda.", "success")
    else:
        flash(
            f"Invitación registrada en la lista. Correo: {detalle}",
            "warning",
        )
    return _redirect_tras_consentimiento(origen, registro_id, invitado_id=invitacion_id)


@app.route("/admin/seguimiento/pausar", methods=["POST"])
def admin_seguimiento_pausar():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    registro_id = request.form.get("registro_id", "").strip()
    store.actualizar_registro(registro_id, seguimiento_automatico_pausado=True)
    flash("Mensajes automáticos pausados para este invitado.", "info")
    return redirect(url_for("admin_invitado_detalle", rid=registro_id))
 
 
@app.route("/admin/seguimiento/reanudar", methods=["POST"])
def admin_seguimiento_reanudar():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    registro_id = request.form.get("registro_id", "").strip()
    store.actualizar_registro(registro_id, seguimiento_automatico_pausado=False)
    flash("Mensajes automáticos reanudados.", "success")
    return redirect(url_for("admin_invitado_detalle", rid=registro_id))
 
 
@app.route("/admin/cita/agendar", methods=["GET", "POST"])
def admin_cita_agendar():
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))

    notif_id = (
        request.args.get("notif_id", "").strip()
        or request.form.get("notif_id", "").strip()
    )

    # Si viene desde la bandeja: notif_id = "cita-{registro_id}"
    if notif_id.startswith("cita-"):
        registro_id = notif_id.removeprefix("cita-")
    else:
        registro_id = request.form.get("registro_id", "").strip()

    if not registro_id:
        flash("Registro de invitado no encontrado.", "warning")
        return redirect(url_for("admin_bandeja"))

    registro = buscar_registro(registro_id)
    if not registro:
        flash("Registro de invitado no encontrado.", "warning")
        return redirect(url_for("admin_dashboard"))

    evals = store.listar_evaluaciones()
    regs = store.listar_registros_seguimiento()
    notificaciones = construir_notificaciones_admin(regs, evals)
    notificacion = next((n for n in notificaciones if n["id"] == notif_id), None)

    evaluacion = None
    if registro.get("evaluacion_id"):
        evaluacion = buscar_evaluacion(registro["evaluacion_id"])
    preview = registro.get("preview") or {}

    if request.method == "GET":
        return render_template(
            "admin/agendar_cita.html",
            notificacion=notificacion,
            registro=registro,
            preview=preview,
            evaluacion=evaluacion,
            notif_id=notif_id or f"cita-{registro_id}",
        )

    creado_por = session.get("admin_session", {}).get("nombre", "Psicólogo")
    _, detalle = _guardar_cita_desde_formulario(
        registro,
        cita_fecha=request.form.get("cita_fecha", "").strip(),
        cita_hora=request.form.get("cita_hora", "").strip(),
        cita_modalidad=request.form.get("cita_modalidad", "presencial"),
        cita_notas=request.form.get("cita_notas", "").strip(),
        creado_por=creado_por,
    )
    redirect_nid = notif_id or f"cita-{registro_id}"
    if detalle and detalle.startswith(("Indica", "Fecha")):
        flash(detalle, "warning")
        return redirect(url_for("admin_cita_agendar", notif_id=redirect_nid))

    marcar_notificacion_vista(redirect_nid)
    flash(f"✅ {detalle}", "success" if detalle and "enviada" in detalle.lower() else "info")
    return redirect(url_for("admin_invitado_detalle", rid=registro_id))
 
@app.route("/admin/invitado/<rid>/pdf")
def admin_invitado_pdf(rid):
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    registro = buscar_registro(rid)
    if not registro:
        flash("Registro no encontrado.", "warning")
        return redirect(url_for("admin_dashboard"))
    preview = registro.get("preview") or {}
    evaluacion = None
    informe = None
    if registro.get("evaluacion_id"):
        evaluacion = buscar_evaluacion(registro["evaluacion_id"])
        if evaluacion:
            informe = informe_tecnico(evaluacion["analisis"])
    citas = store.listar_citas_registro(rid)
    pdf_bytes = generar_pdf_informe_invitado(
        preview=preview,
        evaluacion=evaluacion,
        informe=informe,
        registro=registro,
        citas=citas,
    )
    nombre = f"{preview.get('first_name', 'invitado')}_{preview.get('last_name', '')}".strip().replace(" ", "_")
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"SIMPE_informe_{nombre or rid}.pdf",
    )
 
 
@app.route("/admin/evaluacion/<eid>")
def admin_evaluacion_detalle(eid):
    if "admin_session" not in session:
        flash("Debes iniciar sesion como administrador.", "warning")
        return redirect(url_for("admin_login"))
    row = store.buscar_evaluacion(eid)
    if not row:
        flash("Evaluación no encontrada.", "warning")
        return redirect(url_for("admin_dashboard"))
    informe = informe_tecnico(row["analisis"])
    origen = request.args.get("origen", "general")
    if origen not in MODULO_META:
        origen = "general"
    return render_template(
        "admin/evaluacion_detalle.html",
        row=row,
        informe=informe,
        volver_modulo_slug=origen,
    )
 
 
iniciar_planificador_seguimiento()
 
if __name__ == "__main__":
    import argparse
    import os

    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default=os.getenv('HOST', '0.0.0.0'))
    parser.add_argument('--port', type=int, default=int(os.getenv('PORT', 5000)))
    args = parser.parse_args()

    app.run(host=args.host, port=args.port, debug=True)