from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from src.ingestion.consolidator import TextConsolidator, validate_dossier_id
from src.ingestion.docling_parser import ComplianceDoclingParser
from src.ingestion.models import ConsolidationManifest


@dataclass
class IngestionResult:
    dossier_id: str
    consolidated_text: str
    consolidated_path: Path
    manifest_path: Path
    manifest: ConsolidationManifest


def run_ingestion_pipeline(
    files: Iterable[Path | str],
    dossier_id: str,
    output_dir: Path = Path("data/intermediate"),
    parser: ComplianceDoclingParser | None = None,
    enable_ocr: bool = True,
    accurate_tables: bool = True,
    max_context_tokens: int = 100_000,
    display_names: dict[Path, str] | None = None,
) -> IngestionResult:
    clean_dossier_id = validate_dossier_id(dossier_id)
    file_list = list(files)
    if not file_list:
        raise ValueError("La liste de fichiers fournie est vide.")

    active_parser = parser or ComplianceDoclingParser(
        artifacts_path="docling_models",
        enable_ocr=enable_ocr,
        accurate_tables=accurate_tables,
    )
    consolidator = TextConsolidator(max_context_tokens=max_context_tokens)

    parsed_docs = active_parser.parse_files(
        file_list,
        display_names=display_names,
    )
    consolidated_path, manifest_path, manifest = consolidator.consolidate(
        dossier_id=clean_dossier_id,
        documents=parsed_docs,
        output_dir=output_dir,
    )

    prompt_content = Path("prompt/avis_conformite.md").read_text(encoding="utf-8")

    consolidated_text = prompt_content + consolidated_path.read_text(encoding="utf-8")

    return IngestionResult(
        dossier_id=clean_dossier_id,
        consolidated_text=consolidated_text,
        consolidated_path=consolidated_path,
        manifest_path=manifest_path,
        manifest=manifest,
    )