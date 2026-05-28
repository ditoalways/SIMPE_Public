"""Mensajes automáticos de seguimiento por correo según ambiente y horario."""

from __future__ import annotations

import html
import random
from datetime import date, datetime
from typing import Any, Callable, Optional

from simpe_email import enviar_correo_simpe

FRASES_MOTIVACIONALES = [
    "Cada día es una nueva oportunidad para avanzar con calma y confianza.",
    "Tu esfuerzo de hoy construye el bienestar de mañana.",
    "Confía en tu proceso: los pequeños pasos también cuentan.",
    "Eres capaz de enfrentar lo que venga con actitud positiva.",
    "Respira profundo y empieza el día con la mejor energía que puedas.",
    "Tu bienestar importa; date permiso de hacer las cosas a tu ritmo.",
]

HORARIOS_AMBIENTE: dict[str, list[dict[str, Any]]] = {
    "empresa": [
        {"slot": "manana", "hora": 8, "minuto": 0},
        {"slot": "tarde", "hora": 17, "minuto": 0},
    ],
    "institucion_educativa": [
        {"slot": "manana", "hora": 8, "minuto": 0},
        {"slot": "mediodia", "hora": 12, "minuto": 0},
    ],
}


def fecha_nacimiento_desde_edad(edad: int, ref: Optional[date] = None) -> str:
    ref = ref or date.today()
    return date(ref.year - int(edad), 7, 1).isoformat()


def _nombre_corto(preview: dict) -> str:
    return (preview.get("first_name") or "").strip() or "Hola"


def construir_mensaje_automatico(category: str, slot: str, preview: dict) -> tuple[str, str]:
    nombre = _nombre_corto(preview)
    frase = random.choice(FRASES_MOTIVACIONALES)

    if category == "empresa":
        if slot == "manana":
            asunto = "Buenos días — SIMPE"
            cuerpo = (
                f"Buenos días, {nombre}.\n\n"
                f"{frase}\n\n"
                "Te deseamos un excelente inicio de jornada. "
                "Recuerda que cuidar tu bienestar emocional también es parte de un buen día de trabajo."
            )
        else:
            asunto = "Buen cierre de jornada — SIMPE"
            cuerpo = (
                f"Hola, {nombre}.\n\n"
                "Tu jornada laboral está por terminar. "
                "Antes de salir, tómate un momento para reconocer algo positivo del día, "
                "por pequeño que sea: siempre hay un buen lado que vale la pena mirar.\n\n"
                "Descansa y recarga energías. Estamos acompañándote en tu proceso de bienestar."
            )
    else:
        if slot == "manana":
            asunto = "Buenos días — SIMPE"
            cuerpo = (
                f"Buenos días, {nombre}.\n\n"
                f"{frase}\n\n"
                "Que tengas un día de estudio tranquilo y productivo."
            )
        else:
            asunto = "Ánimo en tu día de estudio — SIMPE"
            cuerpo = (
                f"Hola, {nombre}.\n\n"
                "Es medio día: un buen momento para estirarte, hidratarte y retomar tus estudios con calma. "
                "Cada avance suma, aunque hoy solo puedas dar un paso pequeño.\n\n"
                "Sigue adelante; tu esfuerzo tiene valor."
            )
    return asunto, cuerpo


def _clave_envio(registro_id: str, slot: str) -> str:
    return f"{registro_id}:{slot}:{date.today().isoformat()}"


def _ya_enviado_hoy(registro: dict, slot: str) -> bool:
    clave = _clave_envio(registro["id"], slot)
    return clave in (registro.get("envios_automaticos_hoy") or [])


def _marcar_enviado(registro: dict, slot: str) -> None:
    envios = list(registro.get("envios_automaticos_hoy") or [])
    clave = _clave_envio(registro["id"], slot)
    if clave not in envios:
        envios.append(clave)
    registro["envios_automaticos_hoy"] = envios
    registro["ultimo_envio_automatico"] = datetime.now().replace(microsecond=0).isoformat()


def _en_ventana(hora_obj: int, minuto_obj: int, hora: int, minuto: int, margen_min: int = 8) -> bool:
    actual = hora_obj * 60 + minuto_obj
    objetivo = hora * 60 + minuto
    return objetivo <= actual < objetivo + margen_min


def registro_apto_automatico(registro: dict, evaluacion: Optional[dict]) -> bool:
    preview = registro.get("preview") or {}
    if not preview.get("email"):
        return False
    if registro.get("seguimiento_automatico_pausado"):
        return False
    if evaluacion and not evaluacion.get("requiere_seguimiento"):
        return False
    return True


def procesar_envios_automaticos(
    registros: list[dict],
    buscar_evaluacion: Callable[[str], Optional[dict]],
    registrar_mensaje: Callable[..., None],
) -> int:
    """Envía correos automáticos pendientes según hora y ambiente. Devuelve cantidad enviada."""
    ahora = datetime.now()
    enviados = 0
    hoy = date.today().isoformat()

    for registro in registros:
        preview = registro.get("preview") or {}
        category = preview.get("category", "")
        evaluacion = None
        if registro.get("evaluacion_id"):
            evaluacion = buscar_evaluacion(registro["evaluacion_id"])
        if not registro_apto_automatico(registro, evaluacion):
            continue

        if registro.get("envios_automaticos_fecha") != hoy:
            registro["envios_automaticos_hoy"] = []
            registro["envios_automaticos_fecha"] = hoy

        for horario in HORARIOS_AMBIENTE.get(category, []):
            slot = horario["slot"]
            if _ya_enviado_hoy(registro, slot):
                continue
            if not _en_ventana(ahora.hour, ahora.minute, horario["hora"], horario["minuto"]):
                continue

            asunto, cuerpo = construir_mensaje_automatico(category, slot, preview)
            lineas = [ln for ln in cuerpo.splitlines() if ln.strip()]
            html_cuerpo = "".join(
                f"<p style='margin:0 0 12px;'>{html.escape(ln)}</p>" for ln in lineas
            )
            ok, detalle = enviar_correo_simpe(
                preview["email"],
                asunto,
                titulo=asunto.replace(" — SIMPE", ""),
                contenido_html=html_cuerpo,
            )
            registrar_mensaje(
                registro_id=registro["id"],
                texto=cuerpo,
                asunto=asunto,
                email=preview["email"],
                automatico=True,
                slot=slot,
                enviado_por="sistema",
                envio_ok=ok,
                detalle_envio=detalle,
            )
            _marcar_enviado(registro, slot)
            enviados += 1
    return enviados
