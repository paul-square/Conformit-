import argparse
import logging
from pathlib import Path

from src.ingestion.consolidator import TextConsolidator
from src.ingestion.docling_parser import ComplianceDoclingParser

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Brique 1 : Ingestion Docling et consolidation de dossier conformité."
    )
    parser.add_argument(
        "input_dir",
        type=Path,
        help="Dossier des pièces justificatives.",
    )
    parser.add_argument(
        "--dossier-id",
        "-d",
        type=str,
        required=True,
        help="Identifiant du dossier fourni par l'utilisateur (ex: DOS-2026-001).",
    )
    parser.add_argument("--output-dir", type=Path, default=Path("data/intermediate"))
    parser.add_argument("--fast-tables", action="store_true")
    args = parser.parse_args()

    doc_parser = ComplianceDoclingParser(
        enable_ocr=True,
        accurate_tables=not args.fast_tables,
    )
    consolidator = TextConsolidator(max_context_tokens=100_000)

    parsed_docs = doc_parser.parse_directory(args.input_dir)
    consolidated_path, manifest_path, manifest = consolidator.consolidate(
        dossier_id=args.dossier_id,
        input_dir=args.input_dir,
        documents=parsed_docs,
        output_dir=args.output_dir,
    )

    print(f"\nTerminé pour '{manifest.dossier_id}'")
    print(
        f"  Pièces ({manifest.total_files_found}) : {manifest.succeeded} OK | "
        f"{manifest.partial} partielles | {manifest.failed} erreurs | "
        f"{manifest.skipped} ignorées"
    )
    print(
        f"  Tokens estimés  : {manifest.estimated_tokens:,}"
        + (" [ALERTE SEUIL]" if manifest.context_limit_warning else "")
    )
    print(f"  Texte consolidé : {consolidated_path}")
    print(f"  Manifeste audit : {manifest_path}")


if __name__ == "__main__":
    main()