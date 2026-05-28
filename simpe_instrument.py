"""
Instrumento SIMPE: 20 ítems Likert 1–5, dos formularios (Estudiantes / Empleados).
Textos alineados con Formulario Estudiantes.docx y Formulario Empleados.docx.
Cálculo interno: mayor suma direccional = mayor bienestar (ítems 2,4,5,7,10,15 inversos: 6 − respuesta).
Los textos mostrados al invitado no llevan marcadores especiales.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

LIKERT_LABELS = (
    (1, "Totalmente en desacuerdo"),
    (2, "En desacuerdo"),
    (3, "Ni de acuerdo ni en desacuerdo"),
    (4, "De acuerdo"),
    (5, "Totalmente de acuerdo"),
)

# Cinco bloques de análisis (cuatro ítems cada uno), coherente con la secuencia del instrumento.
DIMENSION_META: dict[str, dict[str, str]] = {
    "regulacion_emocional": {
        "nombre": "Regulación emocional",
        "descripcion": "Estabilidad afectiva, estado de ánimo y tranquilidad percibida.",
    },
    "estres_recuperacion": {
        "nombre": "Estrés, carga y recuperación",
        "descripcion": "Sobrecarga, presión, manejo del estrés y tiempo de descanso.",
    },
    "motivacion_funcionamiento": {
        "nombre": "Motivación y funcionamiento",
        "descripcion": "Motivación, inicio de tareas, interés y esfuerzo hacia metas.",
    },
    "apoyo_relacion_clima": {
        "nombre": "Apoyo, relación y clima",
        "descripcion": "Apoyo social, comunicación, aislamiento percibido y participación o clima laboral.",
    },
    "bienestar_equilibrio_afrontamiento": {
        "nombre": "Bienestar, equilibrio y afrontamiento",
        "descripcion": "Satisfacción, equilibrio vida-trabajo/estudios, salud mental percibida y retos.",
    },
}


@dataclass(frozen=True)
class SimpeItem:
    id: int
    texto: str
    dimension: str
    inverso: bool


INV = True
DIR = False

ITEMS_INSTITUCION_EDUCATIVA: tuple[SimpeItem, ...] = (
    SimpeItem(1, "Me he sentido emocionalmente estable durante los últimos días.", "regulacion_emocional", DIR),
    SimpeItem(
        2,
        "He experimentado sentimientos de tristeza o desánimo.",
        "regulacion_emocional",
        INV,
    ),
    SimpeItem(3, "Me siento tranquilo(a) en mi vida diaria.", "regulacion_emocional", DIR),
    SimpeItem(4, "He tenido cambios de ánimo frecuentes.", "regulacion_emocional", INV),
    SimpeItem(
        5,
        "Me he sentido sobrecargado(a) por mis responsabilidades.",
        "estres_recuperacion",
        INV,
    ),
    SimpeItem(
        6,
        "He podido manejar adecuadamente las situaciones estresantes.",
        "estres_recuperacion",
        DIR,
    ),
    SimpeItem(
        7,
        "Siento presión constante por cumplir con mis obligaciones.",
        "estres_recuperacion",
        INV,
    ),
    SimpeItem(
        8,
        "He tenido tiempo suficiente para descansar y recuperarme.",
        "estres_recuperacion",
        DIR,
    ),
    SimpeItem(
        9,
        "Me siento motivado(a) para cumplir con mis actividades diarias.",
        "motivacion_funcionamiento",
        DIR,
    ),
    SimpeItem(10, "Me cuesta iniciar mis tareas.", "motivacion_funcionamiento", INV),
    SimpeItem(
        11,
        "Siento interés por mis estudios o trabajo.",
        "motivacion_funcionamiento",
        DIR,
    ),
    SimpeItem(
        12,
        "Me esfuerzo por alcanzar mis metas personales o profesionales.",
        "motivacion_funcionamiento",
        DIR,
    ),
    SimpeItem(
        13,
        "Me siento apoyado(a) por las personas que me rodean.",
        "apoyo_relacion_clima",
        DIR,
    ),
    SimpeItem(
        14,
        "Me resulta fácil comunicarme con los demás.",
        "apoyo_relacion_clima",
        DIR,
    ),
    SimpeItem(
        15,
        "Me he sentido aislado(a) o solo(a).",
        "apoyo_relacion_clima",
        INV,
    ),
    SimpeItem(
        16,
        "Participo activamente en mi entorno (académico o laboral).",
        "apoyo_relacion_clima",
        DIR,
    ),
    SimpeItem(
        17,
        "Estoy satisfecho(a) con mi calidad de vida actual.",
        "bienestar_equilibrio_afrontamiento",
        DIR,
    ),
    SimpeItem(
        18,
        "Siento que tengo un buen equilibrio entre mis responsabilidades y mi vida personal.",
        "bienestar_equilibrio_afrontamiento",
        DIR,
    ),
    SimpeItem(
        19,
        "Considero que mi salud mental es buena.",
        "bienestar_equilibrio_afrontamiento",
        DIR,
    ),
    SimpeItem(
        20,
        "Me siento capaz de afrontar los retos que se me presentan.",
        "bienestar_equilibrio_afrontamiento",
        DIR,
    ),
)

ITEMS_EMPRESA: tuple[SimpeItem, ...] = (
    SimpeItem(1, "Me he sentido emocionalmente estable en mi trabajo.", "regulacion_emocional", DIR),
    SimpeItem(
        2,
        "He experimentado ansiedad o preocupación durante mi jornada laboral.",
        "regulacion_emocional",
        INV,
    ),
    SimpeItem(3, "Me siento tranquilo(a) al realizar mis funciones.", "regulacion_emocional", DIR),
    SimpeItem(
        4,
        "He tenido cambios de ánimo relacionados con el trabajo.",
        "regulacion_emocional",
        INV,
    ),
    SimpeItem(
        5,
        "Me he sentido sobrecargado(a) por mis responsabilidades laborales.",
        "estres_recuperacion",
        INV,
    ),
    SimpeItem(
        6,
        "He podido manejar adecuadamente las situaciones de presión en el trabajo.",
        "estres_recuperacion",
        DIR,
    ),
    SimpeItem(
        7,
        "Siento estrés constante debido a mis funciones.",
        "estres_recuperacion",
        INV,
    ),
    SimpeItem(
        8,
        "Tengo tiempo suficiente para descansar fuera del trabajo.",
        "estres_recuperacion",
        DIR,
    ),
    SimpeItem(
        9,
        "Me siento motivado(a) para cumplir con mis tareas.",
        "motivacion_funcionamiento",
        DIR,
    ),
    SimpeItem(
        10,
        "Me cuesta iniciar mis actividades laborales.",
        "motivacion_funcionamiento",
        INV,
    ),
    SimpeItem(11, "Siento interés por mi trabajo.", "motivacion_funcionamiento", DIR),
    SimpeItem(
        12,
        "Me esfuerzo por cumplir los objetivos de mi cargo.",
        "motivacion_funcionamiento",
        DIR,
    ),
    SimpeItem(
        13,
        "Me siento apoyado(a) por mis compañeros de trabajo.",
        "apoyo_relacion_clima",
        DIR,
    ),
    SimpeItem(
        14,
        "Tengo buena comunicación con mi equipo o jefe.",
        "apoyo_relacion_clima",
        DIR,
    ),
    SimpeItem(
        15,
        "Me he sentido aislado(a) en el entorno laboral.",
        "apoyo_relacion_clima",
        INV,
    ),
    SimpeItem(
        16,
        "Existe un ambiente laboral respetuoso en mi lugar de trabajo.",
        "apoyo_relacion_clima",
        DIR,
    ),
    SimpeItem(
        17,
        "Estoy satisfecho(a) con mi trabajo actual.",
        "bienestar_equilibrio_afrontamiento",
        DIR,
    ),
    SimpeItem(
        18,
        "Siento equilibrio entre mi vida personal y laboral.",
        "bienestar_equilibrio_afrontamiento",
        DIR,
    ),
    SimpeItem(
        19,
        "Considero que mi salud mental es adecuada actualmente.",
        "bienestar_equilibrio_afrontamiento",
        DIR,
    ),
    SimpeItem(
        20,
        "Me siento capaz de afrontar los retos laborales.",
        "bienestar_equilibrio_afrontamiento",
        DIR,
    ),
)


def items_for_category(category: str) -> tuple[SimpeItem, ...]:
    if category == "institucion_educativa":
        return ITEMS_INSTITUCION_EDUCATIVA
    if category == "empresa":
        return ITEMS_EMPRESA
    raise ValueError("Categoria invalida")


def adjusted_score(raw: int, inverso: bool) -> int:
    if inverso:
        return 6 - raw
    return raw


def interpret_global_total(total: int) -> dict[str, Any]:
    """Interpretación global según suma direccional 20–100."""
    if total >= 80:
        return {
            "rango": "80 - 100",
            "nivel": "Bienestar óptimo",
            "interpretacion": "Niveles muy favorables en las dimensiones evaluadas.",
            "nivel_id": "optimo",
        }
    if total >= 60:
        return {
            "rango": "60 - 79",
            "nivel": "Bienestar moderado",
            "interpretacion": "Estado general positivo; algunas áreas pueden fortalecerse.",
            "nivel_id": "moderado",
        }
    if total >= 40:
        return {
            "rango": "40 - 59",
            "nivel": "Bienestar en transición",
            "interpretacion": "Factores de riesgo leves; se recomienda seguimiento.",
            "nivel_id": "transicion",
        }
    if total >= 20:
        return {
            "rango": "20 - 39",
            "nivel": "Riesgo psicosocial",
            "interpretacion": "Varias dimensiones afectadas; se sugiere intervención oportuna.",
            "nivel_id": "riesgo",
        }
    return {
        "rango": "Menos de 20",
        "nivel": "Alerta crítica",
        "interpretacion": "Situación emocional crítica; requiere atención profesional inmediata.",
        "nivel_id": "critico",
    }


def analyze_responses(category: str, raw_by_item_id: dict[int, int]) -> dict[str, Any]:
    items = items_for_category(category)
    if len(raw_by_item_id) != 20:
        raise ValueError("Se requieren las 20 respuestas.")

    by_item: list[dict[str, Any]] = []
    dimension_sums: dict[str, list[int]] = {d: [] for d in DIMENSION_META}

    total = 0
    for item in items:
        raw = raw_by_item_id[item.id]
        if raw not in (1, 2, 3, 4, 5):
            raise ValueError("Respuesta invalida.")
        adj = adjusted_score(raw, item.inverso)
        total += adj
        dimension_sums[item.dimension].append(adj)
        by_item.append(
            {
                "id": item.id,
                "texto": item.texto,
                "dimension": item.dimension,
                "inverso": item.inverso,
                "respuesta_raw": raw,
                "puntuacion_direccional": adj,
            }
        )

    dimension_breakdown: dict[str, dict[str, Any]] = {}
    for dim, scores in dimension_sums.items():
        if not scores:
            continue
        s = sum(scores)
        n = len(scores)
        promedio = round(s / n, 2)
        dimension_breakdown[dim] = {
            "suma": s,
            "items": n,
            "promedio_direccional": promedio,
            "meta": DIMENSION_META[dim],
        }

    global_info = interpret_global_total(total)

    return {
        "total_direccional": total,
        "min_posible": 20,
        "max_posible": 100,
        "global": global_info,
        "dimensiones": dimension_breakdown,
        "items": by_item,
    }


UMBRAL_SIN_DATOS_EXTENDIDOS = 60

ITEMS_INVERSOS = (2, 4, 5, 7, 10, 15)


def etiqueta_bloque(promedio_direccional: float) -> str:
    """Lectura cualitativa del promedio direccional de un bloque (1.0–5.0)."""
    p = promedio_direccional
    if p >= 4.25:
        return "Muy favorable"
    if p >= 3.5:
        return "Favorable"
    if p >= 2.75:
        return "Moderado"
    if p >= 2.0:
        return "Bajo"
    return "Muy bajo"


def informe_tecnico(analysis: dict[str, Any]) -> dict[str, Any]:
    """Resumen para uso administrativo (no mostrar tal cual al invitado si se busca simplicidad)."""
    bloques = []
    for key in DIMENSION_META:
        dim = analysis["dimensiones"].get(key)
        if not dim:
            continue
        prom = dim["promedio_direccional"]
        bloques.append(
            {
                "clave": key,
                "nombre": dim["meta"]["nombre"],
                "descripcion": dim["meta"]["descripcion"],
                "promedio_direccional": prom,
                "etiqueta": etiqueta_bloque(prom),
                "suma_bloque": dim["suma"],
                "num_items": dim["items"],
            }
        )
    return {
        "total_direccional": analysis["total_direccional"],
        "rango_referencia_global": analysis["global"]["rango"],
        "nivel_global": analysis["global"]["nivel"],
        "nivel_id": analysis["global"]["nivel_id"],
        "interpretacion_global": analysis["global"]["interpretacion"],
        "bloques": bloques,
        "items_inversos": ITEMS_INVERSOS,
        "nota_mecanismo": (
            "Cada respuesta es 1–5. Los ítems "
            + ", ".join(str(i) for i in ITEMS_INVERSOS)
            + " miden malestar o carga; se transforman con (6 − valor) para que la suma total "
            "represente mayor bienestar. Rango posible: 20–100."
        ),
    }
