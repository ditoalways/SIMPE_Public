"""Envío de correos SIMPE (SMTP configurable por variables de entorno)."""

from __future__ import annotations

import html
import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)

SIMPE_BRAND_BLUE = "#2563eb"
SIMPE_BRAND_DARK = "#0f172a"


def _smtp_configurado() -> bool:
    return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM"))


def plantilla_html_simpe(*, titulo: str, contenido_html: str, pie: str | None = None) -> str:
    """Plantilla HTML con identidad visual SIMPE."""
    pie_html = pie or (
        "Sistema de Monitoreo Psicosocial y de Bienestar Emocional (SIMPE)<br>"
        "Este mensaje fue generado automáticamente por la plataforma institucional."
    )
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(titulo)}</title>
</head>
<body style="margin:0;padding:0;background:#f0f4f8;font-family:'Segoe UI',Inter,sans-serif;color:#1e293b;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f0f4f8;padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" style="max-width:600px;width:100%;">
          <tr>
            <td style="background:linear-gradient(135deg,{SIMPE_BRAND_BLUE} 0%,#1d4ed8 100%);border-radius:16px 16px 0 0;padding:28px 32px;text-align:center;">
              <div style="font-size:28px;font-weight:800;color:#fff;letter-spacing:2px;">SIMPE</div>
              <div style="font-size:13px;color:rgba(255,255,255,0.9);margin-top:8px;line-height:1.5;">
                Sistema de Monitoreo Psicosocial y de Bienestar Emocional
              </div>
            </td>
          </tr>
          <tr>
            <td style="background:#ffffff;padding:32px;border-left:1px solid #e2e8f0;border-right:1px solid #e2e8f0;">
              <h1 style="margin:0 0 20px;font-size:20px;color:{SIMPE_BRAND_DARK};">{html.escape(titulo)}</h1>
              <div style="font-size:15px;line-height:1.75;color:#334155;">
                {contenido_html}
              </div>
            </td>
          </tr>
          <tr>
            <td style="background:#f8fafc;border-radius:0 0 16px 16px;padding:20px 32px;border:1px solid #e2e8f0;border-top:none;font-size:12px;color:#64748b;line-height:1.6;text-align:center;">
              {pie_html}
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def texto_plano_desde_html(contenido_html: str) -> str:
    """Versión texto plano aproximada para clientes sin HTML."""
    import re

    t = re.sub(r"<br\s*/?>", "\n", contenido_html, flags=re.I)
    t = re.sub(r"</p>", "\n\n", t, flags=re.I)
    t = re.sub(r"<[^>]+>", "", t)
    return html.unescape(t).strip()


def enviar_correo(
    destinatario: str,
    asunto: str,
    cuerpo: str,
    *,
    cuerpo_html: str | None = None,
) -> tuple[bool, str]:
    """Envía correo en texto plano y, opcionalmente, multipart HTML."""
    destinatario = (destinatario or "").strip()
    if not destinatario:
        return False, "Sin correo electrónico del destinatario."

    if not _smtp_configurado():
        logger.info(
            "SIMPE correo (modo desarrollo, SMTP no configurado) → %s | %s\n%s",
            destinatario,
            asunto,
            cuerpo_html or cuerpo,
        )
        return True, "Registrado en log (configure SMTP_HOST y SMTP_FROM para envío real)."

    host = os.getenv("SMTP_HOST", "")
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER", "")
    password = os.getenv("SMTP_PASSWORD", "")
    use_tls = os.getenv("SMTP_USE_TLS", "true").lower() in ("1", "true", "yes")
    remitente = os.getenv("SMTP_FROM", "")

    msg = MIMEMultipart("alternative")
    msg["From"] = remitente
    msg["To"] = destinatario
    msg["Subject"] = asunto
    msg.attach(MIMEText(cuerpo, "plain", "utf-8"))
    if cuerpo_html:
        msg.attach(MIMEText(cuerpo_html, "html", "utf-8"))

    try:
        with smtplib.SMTP(host, port, timeout=30) as server:
            if use_tls:
                server.starttls()
            if user and password:
                server.login(user, password)
            server.sendmail(remitente, [destinatario], msg.as_string())
        return True, "Correo enviado correctamente."
    except Exception as exc:
        logger.exception("Error enviando correo a %s", destinatario)
        return False, f"No se pudo enviar el correo: {exc}"


def enviar_correo_simpe(
    destinatario: str,
    asunto: str,
    *,
    titulo: str,
    contenido_html: str,
    pie: str | None = None,
) -> tuple[bool, str]:
    """Envía correo con plantilla HTML SIMPE y texto plano alternativo."""
    html_full = plantilla_html_simpe(titulo=titulo, contenido_html=contenido_html, pie=pie)
    texto = texto_plano_desde_html(contenido_html)
    return enviar_correo(destinatario, asunto, texto, cuerpo_html=html_full)


def cuerpo_consentimiento_padre_tutor(nombre_menor: str) -> tuple[str, str]:
    """Retorna (asunto, cuerpo texto plano) del consentimiento informado."""
    menor = (nombre_menor or "________________").strip()
    asunto = "Solicitud de Consentimiento Informado - Sistema SIMPE"
    cuerpo = f"""CONSENTIMIENTO INFORMADO PARA PARTICIPACIÓN EN EL SISTEMA DE MONITOREO PSICOSOCIAL Y DE BIENESTAR EMOCIONAL SIMPE

Yo, ______, identificado(a) con documento de identidad N°__________, en calidad de padre o madre del menor {menor}, autorizo de manera libre y voluntaria su participación en el Sistema de Monitoreo Psicosocial y de Bienestar Emocional SIMPE.

Se me ha informado que SIMPE es una plataforma web orientada al monitoreo preventivo del bienestar emocional en entornos educativos, cuyo propósito es recopilar información relacionada con aspectos emocionales, sociales y psicosociales mediante un formulario digital estructurado con escalas tipo Likert. Asimismo, comprendo que el sistema no realiza diagnósticos clínicos ni reemplaza el acompañamiento profesional psicológico, sino que funciona como una herramienta de apoyo preventivo y detección temprana.

Entiendo que durante el proceso se solicitará información básica de contexto y respuestas relacionadas con el estado emocional del menor, las cuales serán almacenadas de manera confidencial y protegidas conforme a la Ley 1581 de 2012 sobre protección de datos personales. La información recopilada será utilizada para fines preventivos, estadísticos, e institucionales relacionados con el bienestar emocional.

También comprendo que, en caso de identificarse posibles factores de riesgo emocional, el sistema podrá generar procesos de seguimiento preventivo y acompañamiento profesional mediante comunicación electrónica o presencial, dentro de la institución educativa.

Declaro que he recibido información suficiente sobre el funcionamiento general del sistema, sus objetivos y el tratamiento de la información suministrada, y autorizo la participación del menor bajo las condiciones anteriormente descritas.

Firma del padre/Madre:___
Nombre Completo:_____
N° de Documento de Identidad:_____
Fecha:______

INSTRUCCIÓN DE ENVÍO: Una vez firmado este documento, por favor envíelo de regreso escaneado o en fotografía a cualquiera de las siguientes direcciones de correo electrónico institucional: sriosb21@campusuninunez.edu.co, mvergarab21@campusuninunez.edu.co o ltrujillor21@campusuninunez.edu.co."""
    return asunto, cuerpo


def cuerpo_consentimiento_padre_html(nombre_menor: str) -> tuple[str, str, str]:
    """Retorna (asunto, html interno, texto plano)."""
    asunto, texto = cuerpo_consentimiento_padre_tutor(nombre_menor)
    parrafos = [p.strip() for p in texto.split("\n\n") if p.strip()]
    html_interno = "".join(
        f'<p style="margin:0 0 16px;">{html.escape(p).replace(chr(10), "<br>")}</p>'
        for p in parrafos
    )
    return asunto, html_interno, texto
