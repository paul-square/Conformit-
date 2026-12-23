"""Logique backend locale d'extraction et de consolidation Docling."""

from __future__ import annotations

import re
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from src.ingestion.consolidator import validate_dossier_id
from src.ingestion.docling_parser import ComplianceDoclingParser
from src.ingestion.pipeline import IngestionResult, run_ingestion_pipeline

DEFAULT_OUTPUT_DIR = Path("data/intermediate")

_PARSER_LOCK = threading.Lock()
_CACHED_PARSER: ComplianceDoclingParser | None = None


@dataclass
class DepositedFile:
    """Fichier déposé par l'utilisateur dans l'interface."""

    id: str
    name: str
    mime_type: str
    size: int
    raw_bytes: bytes


def _get_shared_parser() -> ComplianceDoclingParser:
    global _CACHED_PARSER
    if _CACHED_PARSER is None:
        _CACHED_PARSER = ComplianceDoclingParser(
            artifacts_path="docling_models",
            enable_ocr=True,
            accurate_tables=True,
        )
    return _CACHED_PARSER


def resolve_dossier_id(dossier_id: str | None = None) -> str:
    """Valide le numéro de dossier fourni ou en génère un par défaut s'il est vide."""
    if dossier_id and dossier_id.strip():
        return validate_dossier_id(dossier_id)
    generated = f"DOS-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    return validate_dossier_id(generated)


def _unique_display_name(raw_name: str, used_names: set[str], index: int) -> str:
    normalized = raw_name.replace("\\", "/")
    base_name = Path(normalized).name.strip() or f"piece_{index}"
    if base_name not in used_names:
        used_names.add(base_name)
        return base_name

    stem = Path(base_name).stem
    suffix = Path(base_name).suffix
    counter = 2
    while True:
        candidate = f"{stem} ({counter}){suffix}"
        if candidate not in used_names:
            used_names.add(candidate)
            return candidate
        counter += 1


def _sanitize_disk_filename(raw_name: str, index: int) -> str:
    normalized = raw_name.replace("\\", "/")
    base_name = Path(normalized).name
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base_name).strip(" .")
    return cleaned or f"piece_{index}"


def extract_dossier_local(
    files: list[DepositedFile],
    dossier_id: str | None = None,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
) -> IngestionResult:
    """Exécute le parsing Docling et la consolidation sur les pièces déposées."""
    if not files:
        raise ValueError("Veuillez déposer au moins un fichier avant de lancer l'extraction.")

    # Validation immédiate avant tout chargement/traitement OCR
    clean_dossier_id = resolve_dossier_id(dossier_id)

    with tempfile.TemporaryDirectory(prefix="conformite_ingest_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        temp_paths: list[Path] = []
        display_names: dict[Path, str] = {}
        used_display_names: set[str] = set()

        for idx, item in enumerate(files, start=1):
            display_name = _unique_display_name(item.name, used_display_names, idx)
            disk_name = _sanitize_disk_filename(item.name, idx)

            slot_dir = tmp_root / f"{idx:03d}"
            slot_dir.mkdir(parents=True, exist_ok=True)

            file_path = slot_dir / disk_name
            file_path.write_bytes(item.raw_bytes)

            resolved_path = file_path.resolve()
            temp_paths.append(resolved_path)
            display_names[resolved_path] = display_name

        with _PARSER_LOCK:
            parser = _get_shared_parser()
            return run_ingestion_pipeline(
                files=temp_paths,
                dossier_id=clean_dossier_id,
                output_dir=output_dir,
                parser=parser,
                display_names=display_names,
            )


def extract_text_local(
    files: list[DepositedFile],
    dossier_id: str | None = None,
) -> str:
    """Fonction d'extraction renvoyant directement le texte consolidé."""
    return extract_dossier_local(files=files, dossier_id=dossier_id).consolidated_text