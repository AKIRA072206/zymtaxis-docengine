"""Versioned document template definitions used by the seed and tests.

Each template is a JSON-compatible DSL.  Adding a new version creates a new
row; existing documents keep pointing at their original template row and their
rendered snapshot remains untouched.
"""
from __future__ import annotations


PHASES = [
    "Fase 1: Descubrimiento, requerimientos y diseño (UI/UX)",
    "Fase 2: Arquitectura de datos y desarrollo backend",
    "Fase 3: Desarrollo frontend e integración móvil / web",
    "Fase 4: Control de calidad (QA), pruebas y revisión con el cliente",
    "Fase 5: Despliegue, capacitación y entrega final",
]

CLAUSES = [
    "El inicio del proyecto está sujeto a la elección y aprobación explícita de la cotización y al anticipo acordado.",
    "Las sesiones de seguimiento podrán ser presenciales o remotas, según se acuerde entre las partes.",
    "La continuidad de cada fase estará condicionada a la revisión y aprobación previa de los avances.",
    "El soporte por causas ajenas al software desarrollado se facturará por separado según gravedad y complejidad.",
    "Nuevos módulos o requerimientos posteriores a la entrega requieren diagnóstico técnico y cotización independiente.",
]


def _schema(code: str) -> dict:
    common = {
        "fields": [
            "issuer", "business", "deployment", "items", "amounts",
            "counterparty", "payment", "notes",
        ],
        "sections": ["header", "details", "items", "total", "footer"],
        "currency": "USD|VES",
        "fiscal": False,
    }
    if code == "methodology":
        common.update({
            "fields": ["issuer", "business", "phases", "clauses", "notes"],
            "sections": ["header", "phases", "clauses", "footer"],
            "default_phases": PHASES,
            "default_clauses": CLAUSES,
        })
    elif code == "payout":
        common["sections"] = ["header", "counterparty", "items", "total", "footer"]
    elif code == "certificate":
        common["sections"] = ["header", "business", "services", "footer"]
    elif code == "quote":
        common["sections"] = ["header", "business", "items", "total", "terms", "footer"]
    return common


def template_definitions() -> list[dict]:
    return [
        {"code": code, "version": 1, "schema_json": _schema(code), "is_active": True}
        for code in ("receipt", "certificate", "quote", "methodology", "payout")
    ]
