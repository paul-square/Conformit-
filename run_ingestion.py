import argparse
import logging
from pathlib import Path

from src.ingestion.pipeline import run_ingestion_pipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Brique 1 : Ingestion Docling et consolidation de pièces justificatives."
    )
    parser.add_argument(
        "files",
        type=Path,
        nargs="+",
        help="Liste des chemins de fichiers à ingérer.",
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

    result = run_ingestion_pipeline(
        files=args.files,
        dossier_id=args.dossier_id,
        output_dir=args.output_dir,
        enable_ocr=True,
        accurate_tables=not args.fast_tables,
    )
    manifest = result.manifest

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
    print(f"  Texte consolidé : {result.consolidated_path}")
    print(f"  Manifeste audit : {result.manifest_path}")


if __name__ == "__main__":
    main()