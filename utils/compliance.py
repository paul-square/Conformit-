"""Validation JSON, formatage français et normalisation des sections de l'avis de conformité."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterable


@dataclass
class ComplianceField:
    key: str
    label: str
    value: str


@dataclass
class ComplianceSection:
    id: str
    title: str
    fields: list[ComplianceField] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    list_items: list[str] = field(default_factory=list)


@dataclass
class JsonValidationResult:
    ok: bool
    data: dict[str, Any] | None = None
    error: str | None = None


FRENCH_LABEL_WORDS: dict[str, str] = {
    "reference": "référence",
    "synthese": "synthèse",
    "entite": "entité",
    "pieces": "pièces",
    "controlees": "contrôlées",
    "controlee": "contrôlée",
    "controle": "contrôle",
    "controles": "contrôles",
    "decision": "décision",
    "conformite": "conformité",
    "resultat": "résultat",
    "resume": "résumé",
    "numero": "numéro",
    "delivrance": "délivrance",
    "validite": "validité",
    "echeance": "échéance",
    "reglementaire": "réglementaire",
    "verifie": "vérifié",
    "verifiee": "vérifiée",
    "commentaires": "commentaires",
    "reserves": "réserves",
    "reserve": "réserve",
    "siren": "SIREN",
    "siret": "SIRET",
    "tva": "TVA",
    "iban": "IBAN",
    "bic": "BIC",
    "urssaf": "URSSAF",
    "kbis": "Kbis",
    "rc": "RC",
    "id": "ID",
    "pdf": "PDF",
}

VERDICT_KEYS = {
    "statut",
    "status",
    "avis",
    "verdict",
    "decision",
    "décision",
    "conformite",
    "conformité",
    "resultat",
    "résultat",
}

MOIS_FR = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]

LONG_TEXT_THRESHOLD = 110


def format_file_size(num_bytes: int | float) -> str:
    if not isinstance(num_bytes, (int, float)) or not math.isfinite(num_bytes) or num_bytes <= 0:
        return "0 o"
    if num_bytes < 1024:
        return f"{int(math.floor(num_bytes + 0.5))} o"
    if num_bytes < 1024 * 1024:
        kb = num_bytes / 1024
        if kb < 10:
            return f"{kb:.1f}".replace(".", ",") + " Ko"
        return f"{int(math.floor(kb + 0.5))} Ko"
    mb = num_bytes / (1024 * 1024)
    return f"{mb:.1f}".replace(".", ",") + " Mo"


def format_french_date(dt: datetime) -> str:
    return f"{dt.day:02d} {MOIS_FR[dt.month - 1]} {dt.year}"


def humanize_field_label(raw_key: str) -> str:
    normalized = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", raw_key)
    normalized = re.sub(r"[_-]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    if not normalized:
        return "Champ"

    mapped_words: list[str] = []
    for index, word in enumerate(normalized.split(" ")):
        lower = word.lower()
        mapped = FRENCH_LABEL_WORDS.get(lower)
        if mapped:
            if mapped == mapped.upper() and len(mapped) >= 2:
                mapped_words.append(mapped)
            elif index == 0:
                mapped_words.append(mapped[0].upper() + mapped[1:])
            else:
                mapped_words.append(mapped)
        else:
            if index == 0:
                mapped_words.append(word[0].upper() + word[1:])
            else:
                mapped_words.append(word)

    return " ".join(mapped_words)


def _reject_json_constant(constant: str) -> Any:
    raise ValueError(f"Constante JSON non prise en charge : {constant}")


def validate_and_parse_json(raw: str) -> JsonValidationResult:
    trimmed = (raw or "").strip()
    if not trimmed:
        return JsonValidationResult(
            ok=False,
            error="Veuillez saisir un contenu JSON avant de valider.",
        )

    try:
        parsed = json.loads(trimmed, parse_constant=_reject_json_constant)
    except Exception as exc:
        return JsonValidationResult(ok=False, error=f"JSON invalide : {exc}")

    if not isinstance(parsed, dict):
        return JsonValidationResult(
            ok=False,
            error="Le JSON doit être un objet (délimité par { et }).",
        )

    if len(parsed) == 0:
        return JsonValidationResult(
            ok=False,
            error="Le JSON ne peut pas être vide.",
        )

    return JsonValidationResult(ok=True, data=parsed)


def format_json_pretty(raw: str) -> tuple[bool, str]:
    result = validate_and_parse_json(raw)
    if not result.ok or result.data is None:
        return False, result.error or "JSON invalide."
    return True, json.dumps(result.data, indent=2, ensure_ascii=False)


def _format_primitive_value(value: Any) -> str:
    if value is None:
        return "Non renseigné"
    if isinstance(value, bool):
        return "Oui" if value else "Non"
    if isinstance(value, (int, float)):
        return str(value) if math.isfinite(value) else "Non renseigné"
    text = str(value).strip()
    return text if text else "Non renseigné"


def _flatten_object_entries(obj: dict[str, Any], prefix: str = "") -> list[ComplianceField]:
    fields: list[ComplianceField] = []
    for key, value in obj.items():
        label = (
            f"{prefix} — {humanize_field_label(key)}"
            if prefix
            else humanize_field_label(key)
        )
        if isinstance(value, dict):
            fields.extend(_flatten_object_entries(value, label))
        elif isinstance(value, list):
            parts: list[str] = []
            for item in value:
                if isinstance(item, dict):
                    parts.append(
                        " · ".join(
                            f"{humanize_field_label(k)} : {_format_primitive_value(v)}"
                            for k, v in item.items()
                        )
                    )
                else:
                    parts.append(_format_primitive_value(item))
            text = " ; ".join(parts)
            fields.append(
                ComplianceField(key=label, label=label, value=text or "Aucun élément")
            )
        else:
            fields.append(
                ComplianceField(key=label, label=label, value=_format_primitive_value(value))
            )
    return fields


def normalize_compliance_sections(
    data: dict[str, Any],
    omit_top_level_keys: Iterable[str] | None = None,
) -> list[ComplianceSection]:
    omit_set = {k.strip().lower() for k in (omit_top_level_keys or [])}
    general_fields: list[ComplianceField] = []
    general_paragraphs: list[tuple[str, str]] = []
    nested_sections: list[ComplianceSection] = []

    for key, value in data.items():
        if key.strip().lower() in omit_set:
            continue
        label = humanize_field_label(key)

        if isinstance(value, dict):
            fields = _flatten_object_entries(value)
            nested_sections.append(
                ComplianceSection(
                    id=f"section-{key}",
                    title=label,
                    fields=fields,
                )
            )
        elif isinstance(value, list):
            list_items: list[str] = []
            for item in value:
                if isinstance(item, dict):
                    list_items.append(
                        " · ".join(
                            f"{humanize_field_label(k)} : {_format_primitive_value(v)}"
                            for k, v in item.items()
                        )
                    )
                else:
                    list_items.append(_format_primitive_value(item))
            nested_sections.append(
                ComplianceSection(
                    id=f"section-{key}",
                    title=label,
                    list_items=list_items if list_items else ["Aucun élément"],
                )
            )
        else:
            text = _format_primitive_value(value)
            if len(text) >= LONG_TEXT_THRESHOLD or "\n" in text:
                general_paragraphs.append((label, text))
            else:
                general_fields.append(ComplianceField(key=key, label=label, value=text))

    sections: list[ComplianceSection] = []

    if general_fields:
        sections.append(
            ComplianceSection(
                id="section-informations-generales",
                title="Informations générales",
                fields=general_fields,
            )
        )

    for title, text in general_paragraphs:
        slug = re.sub(r"\s+", "-", title.lower())
        sections.append(
            ComplianceSection(
                id=f"section-para-{slug}",
                title=title,
                paragraphs=[text],
            )
        )

    sections.extend(nested_sections)
    return sections


def extract_verdict_entry(data: dict[str, Any]) -> tuple[str, str] | None:
    for key, value in data.items():
        normalized_key = key.strip().lower()
        if normalized_key in VERDICT_KEYS:
            if isinstance(value, bool):
                text = "Conforme" if value else "Non conforme"
            elif isinstance(value, str):
                text = value.strip()
            else:
                continue

            if text and len(text) <= 60:
                return key, text
    return None


def extract_verdict_from_data(data: dict[str, Any]) -> str | None:
    entry = extract_verdict_entry(data)
    return entry[1] if entry else None


def sanitize_pdf_text(value: str) -> str:
    """Normalise le texte pour l'encodage WinAnsi des polices PDF standard (Helvetica)."""
    replaced = (
        value.replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\t", "  ")
    )
    replaced = re.sub(r"[\u00A0\u202F\u2009]", " ", replaced)
    replaced = re.sub(r"[\u2018\u2019\u201A\u2032]", "'", replaced)
    replaced = re.sub(r'[\u201C\u201D\u201E\u2033]', '"', replaced)
    replaced = re.sub(r"[\u2013\u2014\u2212]", "-", replaced)
    replaced = (
        replaced.replace("\u2026", "...")
        .replace("\u2022", "-")
        .replace("\u0153", "oe")
        .replace("\u0152", "OE")
        .replace("\u20AC", "EUR")
        .replace("\u2192", "->")
    )
    replaced = re.sub(r"\u2713|\u2714", "OK", replaced)
    replaced = re.sub(r"\u2717|\u2718", "KO", replaced)

    out_chars: list[str] = []
    for ch in replaced:
        code = ord(ch)
        if code == 10 or (32 <= code <= 126) or (160 <= code <= 255):
            out_chars.append(ch)
    return "".join(out_chars)
