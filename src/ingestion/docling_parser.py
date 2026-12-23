import csv
import hashlib
import logging
import os
from pathlib import Path
from typing import Iterable

import openpyxl
from docling.datamodel.base_models import ConversionStatus, InputFormat
from docling.datamodel.pipeline_options import (
    PdfPipelineOptions,
    RapidOcrOptions,
    TableFormerMode,
)
from docling.document_converter import (
    DocumentConverter,
    ImageFormatOption,
    PdfFormatOption,
)

from src.ingestion.models import ParsedDocument, ParseStatus

logger = logging.getLogger(__name__)

PDF_EXTENSIONS = {".pdf"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
OFFICE_EXTENSIONS = {".docx", ".pptx", ".html", ".htm"}
EXCEL_EXTENSIONS = {".xlsx"}
CSV_EXTENSIONS = {".csv"}

SUPPORTED_EXTENSIONS = (
    PDF_EXTENSIONS
    | IMAGE_EXTENSIONS
    | OFFICE_EXTENSIONS
    | EXCEL_EXTENSIONS
    | CSV_EXTENSIONS
)

os.environ.setdefault("HF_HUB_OFFLINE", "1")

class ComplianceDoclingParser:
    def __init__(
        self,
        artifacts_path: Path | str | None = None,
        enable_ocr: bool = True,
        accurate_tables: bool = True,
        max_file_size_mb: int = 50,
        max_num_pages: int = 200,
        excel_fallback_mb: float = 1.0,
        excel_max_rows_per_sheet: int = 150,
    ) -> None:
        self.max_file_size_bytes = max_file_size_mb * 1024 * 1024
        self.max_num_pages = max_num_pages
        self.excel_fallback_bytes = int(excel_fallback_mb * 1024 * 1024)
        self.excel_max_rows_per_sheet = excel_max_rows_per_sheet

        raw_artifacts = artifacts_path or os.getenv("DOCLING_ARTIFACTS_PATH")
        self.artifacts_path: Path | None = (
            Path(raw_artifacts).expanduser().resolve() if raw_artifacts else None
        )
        if self.artifacts_path is not None and not self.artifacts_path.is_dir():
            raise FileNotFoundError(
                f"Dossier de modèles Docling introuvable : {self.artifacts_path}"
            )

        self._converter = self._build_converter(
            enable_ocr=enable_ocr,
            accurate_tables=accurate_tables,
            artifacts_path=self.artifacts_path,
        )

    @staticmethod
    def _build_converter(
        enable_ocr: bool,
        accurate_tables: bool,
        artifacts_path: Path | None = None,
    ) -> DocumentConverter:
        pdf_options = PdfPipelineOptions(
            artifacts_path=artifacts_path,
            do_ocr=enable_ocr,
            do_table_structure=True,
            enable_remote_services=False,
            ocr_options=RapidOcrOptions(backend="onnxruntime"),
        )
        pdf_options.table_structure_options.mode = (
            TableFormerMode.ACCURATE if accurate_tables else TableFormerMode.FAST
        )

        return DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=pdf_options),
                InputFormat.IMAGE: ImageFormatOption(pipeline_options=pdf_options),
            }
        )

    def parse_files(
        self,
        file_paths: Iterable[Path | str],
        display_names: dict[Path, str] | None = None,
    ) -> list[ParsedDocument]:
        """Parse an explicit list of files, deduplicating identical resolved paths."""
        seen: set[Path] = set()
        unique_paths: list[Path] = []

        resolved_display_map = (
            {Path(k).expanduser().resolve(): v for k, v in display_names.items()}
            if display_names
            else {}
        )

        for raw_path in file_paths:
            resolved = Path(raw_path).expanduser().resolve()
            if resolved not in seen:
                seen.add(resolved)
                unique_paths.append(resolved)

        if not unique_paths:
            raise ValueError("La liste de fichiers fournie est vide.")

        return [
            self.parse_file(path, display_name=resolved_display_map.get(path))
            for path in unique_paths
        ]

    def parse_file(
        self,
        file_path: Path | str,
        display_name: str | None = None,
    ) -> ParsedDocument:
        resolved = Path(file_path).expanduser().resolve()
        filepath_str = display_name if display_name else str(resolved)

        logger.info("Traitement de : %s", filepath_str)

        if not resolved.exists():
            return ParsedDocument(
                filepath=filepath_str,
                sha256="",
                status=ParseStatus.FAILED,
                parser_used="none",
                error_message="Fichier introuvable.",
            )

        if not resolved.is_file():
            return ParsedDocument(
                filepath=filepath_str,
                sha256="",
                status=ParseStatus.SKIPPED,
                parser_used="none",
                error_message="Le chemin fourni n'est pas un fichier.",
            )

        ext = resolved.suffix.lower()
        size_bytes = resolved.stat().st_size
        sha256 = self._compute_sha256(resolved)

        if ext not in SUPPORTED_EXTENSIONS:
            return ParsedDocument(
                filepath=filepath_str,
                sha256=sha256,
                status=ParseStatus.SKIPPED,
                parser_used="none",
                error_message=f"Extension non prise en charge : {ext or '(aucune)'}",
            )

        if size_bytes > self.max_file_size_bytes:
            return ParsedDocument(
                filepath=filepath_str,
                sha256=sha256,
                status=ParseStatus.SKIPPED,
                parser_used="none",
                error_message=(
                    f"Fichier trop volumineux ({size_bytes / (1024 * 1024):.1f} Mo "
                    f"> limite {self.max_file_size_bytes / (1024 * 1024):.0f} Mo)"
                ),
            )

        if ext in CSV_EXTENSIONS:
            return self._parse_csv(resolved, filepath_str, sha256)

        if ext in EXCEL_EXTENSIONS and size_bytes > self.excel_fallback_bytes:
            return self._parse_xlsx_openpyxl(resolved, filepath_str, sha256)

        doc = self._parse_with_docling(resolved, filepath_str, sha256)

        if ext in EXCEL_EXTENSIONS and doc.status == ParseStatus.FAILED:
            logger.warning("Échec Docling sur %s, bascule openpyxl.", filepath_str)
            return self._parse_xlsx_openpyxl(resolved, filepath_str, sha256)

        return doc

    def _parse_with_docling(
        self,
        file_path: Path,
        filepath_str: str,
        sha256: str,
    ) -> ParsedDocument:
        try:
            result = self._converter.convert(
                file_path,
                raises_on_error=False,
                max_num_pages=self.max_num_pages,
                max_file_size=self.max_file_size_bytes,
            )
            errors = list(
                dict.fromkeys(
                    getattr(err, "error_message", str(err))
                    for err in (result.errors or [])
                )
            )
            err_text = "; ".join(errors) if errors else None

            if result.status == ConversionStatus.SUCCESS:
                return ParsedDocument(
                    filepath=filepath_str,
                    sha256=sha256,
                    status=ParseStatus.SUCCESS,
                    parser_used="docling",
                    markdown_content=result.document.export_to_markdown().strip(),
                )

            if result.status == ConversionStatus.PARTIAL_SUCCESS:
                return ParsedDocument(
                    filepath=filepath_str,
                    sha256=sha256,
                    status=ParseStatus.PARTIAL,
                    parser_used="docling",
                    markdown_content=result.document.export_to_markdown().strip(),
                    error_message=err_text or "Conversion partielle.",
                )

            return ParsedDocument(
                filepath=filepath_str,
                sha256=sha256,
                status=ParseStatus.FAILED,
                parser_used="docling",
                error_message=err_text or f"Statut Docling : {result.status}",
            )

        except Exception as exc:
            logger.exception("Exception imprévue lors du parsing de %s", filepath_str)
            return ParsedDocument(
                filepath=filepath_str,
                sha256=sha256,
                status=ParseStatus.FAILED,
                parser_used="docling",
                error_message=f"{type(exc).__name__}: {exc}",
            )

    def _parse_xlsx_openpyxl(
        self,
        file_path: Path,
        filepath_str: str,
        sha256: str,
    ) -> ParsedDocument:
        sections: list[str] = []
        truncated_sheets: list[str] = []
        wb = None
        try:
            wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                rows: list[list[str]] = []
                truncated = False

                for row in ws.iter_rows(values_only=True):
                    if all(cell is None or str(cell).strip() == "" for cell in row):
                        continue
                    if len(rows) >= self.excel_max_rows_per_sheet:
                        truncated = True
                        break
                    rows.append([self._clean_cell(c) for c in row])

                if not rows:
                    continue

                sections.append(f"### Onglet : {sheet_name}\n\n{self._rows_to_markdown(rows)}")
                if truncated:
                    truncated_sheets.append(sheet_name)
                    sections.append(
                        f"*[NOTE : Onglet '{sheet_name}' tronqué à {self.excel_max_rows_per_sheet} lignes.]*"
                    )

            return ParsedDocument(
                filepath=filepath_str,
                sha256=sha256,
                status=ParseStatus.PARTIAL if truncated_sheets else ParseStatus.SUCCESS,
                parser_used="openpyxl_fallback",
                markdown_content="\n\n".join(sections),
                error_message=(
                    f"Onglets tronqués à {self.excel_max_rows_per_sheet} lignes : {', '.join(truncated_sheets)}"
                    if truncated_sheets
                    else None
                ),
            )
        except Exception as exc:
            return ParsedDocument(
                filepath=filepath_str,
                sha256=sha256,
                status=ParseStatus.FAILED,
                parser_used="openpyxl_fallback",
                error_message=f"{type(exc).__name__}: {exc}",
            )
        finally:
            if wb is not None:
                wb.close()

    def _parse_csv(
        self,
        file_path: Path,
        filepath_str: str,
        sha256: str,
    ) -> ParsedDocument:
        raw_text = None
        for encoding in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                raw_text = file_path.read_text(encoding=encoding)
                break
            except UnicodeDecodeError:
                continue

        if raw_text is None:
            return ParsedDocument(
                filepath=filepath_str,
                sha256=sha256,
                status=ParseStatus.FAILED,
                parser_used="csv_reader",
                error_message="Impossible de décoder l'encodage du fichier CSV.",
            )

        try:
            try:
                dialect = csv.Sniffer().sniff(raw_text[:4096], delimiters=";,|\t")
            except csv.Error:
                dialect = csv.excel

            rows: list[list[str]] = []
            truncated = False
            for row in csv.reader(raw_text.splitlines(), dialect):
                if not any(cell.strip() for cell in row):
                    continue
                if len(rows) >= self.excel_max_rows_per_sheet:
                    truncated = True
                    break
                rows.append([self._clean_cell(c) for c in row])

            md = self._rows_to_markdown(rows) if rows else "*[CSV vide]*"
            if truncated:
                md += f"\n\n*[NOTE : CSV tronqué à {self.excel_max_rows_per_sheet} lignes.]*"

            return ParsedDocument(
                filepath=filepath_str,
                sha256=sha256,
                status=ParseStatus.PARTIAL if truncated else ParseStatus.SUCCESS,
                parser_used="csv_reader",
                markdown_content=md,
                error_message=(
                    f"CSV tronqué à {self.excel_max_rows_per_sheet} lignes."
                    if truncated
                    else None
                ),
            )
        except Exception as exc:
            return ParsedDocument(
                filepath=filepath_str,
                sha256=sha256,
                status=ParseStatus.FAILED,
                parser_used="csv_reader",
                error_message=f"{type(exc).__name__}: {exc}",
            )

    @staticmethod
    def _clean_cell(value: object) -> str:
        if value is None:
            return ""
        return str(value).replace("|", r"\|").replace("\r\n", " ").replace("\n", " ").strip()

    @staticmethod
    def _rows_to_markdown(rows: list[list[str]]) -> str:
        max_cols = max(len(r) for r in rows)
        normalized = [r + [""] * (max_cols - len(r)) for r in rows]
        header = "| " + " | ".join(normalized[0]) + " |"
        separator = "| " + " | ".join(["---"] * max_cols) + " |"
        body = ["| " + " | ".join(r) + " |" for r in normalized[1:]]
        return "\n".join([header, separator, *body])

    @staticmethod
    def _compute_sha256(file_path: Path) -> str:
        h = hashlib.sha256()
        with file_path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()