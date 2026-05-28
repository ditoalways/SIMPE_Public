"""Generación de informes PDF para seguimiento de invitados."""

from __future__ import annotations

import io
from typing import Any, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "SimpeTitle",
            parent=base["Heading1"],
            fontSize=18,
            textColor=colors.HexColor("#1e3a5f"),
            spaceAfter=12,
        ),
        "subtitle": ParagraphStyle(
            "SimpeSubtitle",
            parent=base["Heading2"],
            fontSize=13,
            textColor=colors.HexColor("#334155"),
            spaceBefore=14,
            spaceAfter=8,
        ),
        "body": ParagraphStyle(
            "SimpeBody",
            parent=base["Normal"],
            fontSize=10,
            leading=14,
            textColor=colors.HexColor("#1e293b"),
        ),
        "muted": ParagraphStyle(
            "SimpeMuted",
            parent=base["Normal"],
            fontSize=9,
            textColor=colors.HexColor("#64748b"),
        ),
    }


def generar_pdf_informe_invitado(
    *,
    preview: dict,
    evaluacion: Optional[dict],
    informe: Optional[dict],
    registro: Optional[dict],
    citas: list[dict],
) -> bytes:
    """PDF con datos del invitado, resultado de evaluación y citas programadas."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )
    st = _styles()
    story: list[Any] = []

    nombre = f"{preview.get('first_name', '')} {preview.get('last_name', '')}".strip() or "Invitado"
    story.append(Paragraph("SIMPE — Informe de seguimiento", st["title"]))
    story.append(Paragraph(f"<b>Invitado:</b> {nombre}", st["body"]))
    story.append(Spacer(1, 8))

    datos = [
        ["Documento", preview.get("document", "—")],
        ["Edad", f"{preview.get('age', '—')} años"],
        ["Género", preview.get("gender", "—")],
        ["Correo", preview.get("email", "—")],
        ["Teléfono", preview.get("phone", "—")],
        ["Barrio", preview.get("neighborhood", "—")],
    ]
    if preview.get("birth_date"):
        datos.append(["Fecha de nacimiento", preview["birth_date"]])
    if preview.get("category") == "institucion_educativa":
        datos.extend(
            [
                ["Institución", preview.get("institution", "—")],
                ["Grado", preview.get("grade", "—")],
            ]
        )
    else:
        datos.extend(
            [
                ["Empresa", preview.get("company", "—")],
                ["Cargo", preview.get("position", "—")],
                ["Área", preview.get("area", "—")],
            ]
        )
    if registro:
        datos.append(["Registro de seguimiento", registro.get("fecha", "—")])

    t = Table(datos, colWidths=[2.2 * inch, 4.3 * inch])
    t.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1e293b")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(Paragraph("Datos personales", st["subtitle"]))
    story.append(t)

    if evaluacion:
        story.append(Paragraph("Resultado de la evaluación", st["subtitle"]))
        story.append(
            Paragraph(
                f"<b>Nivel global:</b> {evaluacion.get('nivel', '—')} · "
                f"<b>Total:</b> {evaluacion.get('total', '—')} / 100 · "
                f"<b>Ambiente:</b> {evaluacion.get('ambiente_etiqueta', '—')}",
                st["body"],
            )
        )
        story.append(
            Paragraph(
                f"<b>Seguimiento sugerido:</b> "
                f"{'Sí' if evaluacion.get('requiere_seguimiento') else 'No'}",
                st["body"],
            )
        )
        if informe:
            story.append(
                Paragraph(informe.get("interpretacion_global", ""), st["muted"])
            )
            items = (evaluacion.get("analisis") or {}).get("items") or []
            if items:
                filas = [["N°", "Ítem", "Respuesta", "Valor"]]
                for it in items[:25]:
                    filas.append(
                        [
                            str(it.get("id", "")),
                            (it.get("texto") or "")[:80],
                            str(it.get("respuesta_raw", "")),
                            str(it.get("puntuacion_direccional", "")),
                        ]
                    )
                ti = Table(filas, colWidths=[0.4 * inch, 3.4 * inch, 1.2 * inch, 0.7 * inch])
                ti.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                            ("FONTSIZE", (0, 0), (-1, -1), 8),
                            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ]
                    )
                )
                story.append(Spacer(1, 8))
                story.append(Paragraph("Respuestas al cuestionario", st["body"]))
                story.append(ti)

    if citas:
        story.append(Paragraph("Citas programadas", st["subtitle"]))
        filas_c = [["Fecha y hora", "Modalidad", "Notas", "Registrada por"]]
        for c in citas:
            filas_c.append(
                [
                    c.get("fecha_hora", "—"),
                    c.get("modalidad_etiqueta", c.get("modalidad", "—")),
                    (c.get("notas") or "—")[:60],
                    c.get("creado_por", "—"),
                ]
            )
        tc = Table(filas_c, colWidths=[1.5 * inch, 1.1 * inch, 2.2 * inch, 1.7 * inch])
        tc.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                ]
            )
        )
        story.append(tc)

    story.append(Spacer(1, 16))
    story.append(
        Paragraph(
            "Documento generado por SIMPE. Uso exclusivo del equipo de bienestar institucional. "
            "Información confidencial.",
            st["muted"],
        )
    )

    doc.build(story)
    return buffer.getvalue()
