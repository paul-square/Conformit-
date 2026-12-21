import logging
from pathlib import Path

from src.ingestion.models import (
    ConsolidationManifest,
    DocumentAuditEntry,
    ParsedDocument,
    ParseStatus,
)

import re

DOSSIER_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def _validate_dossier_id(dossier_id: str) -> str:
    cleaned = dossier_id.strip()
    if not cleaned or ".." in cleaned or not DOSSIER_ID_PATTERN.match(cleaned):
        raise ValueError(
            f"Identifiant de dossier invalide : '{dossier_id}'. "
            "Caractères autorisés : lettres, chiffres, '-', '_' et '.' (sans '..')."
        )
    return cleaned

logger = logging.getLogger(__name__)


class TextConsolidator:
    def __init__(self, max_context_tokens: int = 100_000) -> None:
        self.max_context_tokens = max_context_tokens

    def consolidate(
        self,
        dossier_id: str,
        input_dir: Path,
        documents: list[ParsedDocument],
        output_dir: Path,
    ) -> tuple[Path, Path, ConsolidationManifest]:
        dossier_id = _validate_dossier_id(dossier_id)
        dossier_out = output_dir / dossier_id
        dossier_out.mkdir(parents=True, exist_ok=True)

        sorted_docs = sorted(documents, key=lambda d: d.filepath)

        manifest = ConsolidationManifest(
            dossier_id=dossier_id,
            input_dir=str(input_dir.resolve()),
            total_files_found=len(sorted_docs),
            succeeded=sum(d.status == ParseStatus.SUCCESS for d in sorted_docs),
            partial=sum(d.status == ParseStatus.PARTIAL for d in sorted_docs),
            failed=sum(d.status == ParseStatus.FAILED for d in sorted_docs),
            skipped=sum(d.status == ParseStatus.SKIPPED for d in sorted_docs),
            estimated_tokens=0,
            context_limit_warning=False,
            documents=[
                DocumentAuditEntry(**d.model_dump(exclude={"markdown_content"}))
                for d in sorted_docs
            ],
        )

        # Premier assemblage pour calculer le volume exact de tokens,
        # puis injection des valeurs définitives dans le frontmatter du Markdown.
        draft_md = self._render_markdown(manifest, sorted_docs)
        estimated_tokens = self._estimate_tokens(draft_md)
        context_warning = estimated_tokens > self.max_context_tokens

        manifest.estimated_tokens = estimated_tokens
        manifest.context_limit_warning = context_warning

        if context_warning:
            logger.warning(
                "Dossier %s : %d tokens estimés (seuil configuré : %d). "
                "Envisager une extraction par lots.",
                dossier_id,
                estimated_tokens,
                self.max_context_tokens,
            )

        consolidated_text = self._render_markdown(manifest, sorted_docs)

        consolidated_path = dossier_out / "consolidated.md"
        manifest_path = dossier_out / "manifest.json"

        consolidated_path.write_text(consolidated_text, encoding="utf-8")
        manifest_path.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")

        return consolidated_path, manifest_path, manifest

    def _render_markdown(
        self,
        manifest: ConsolidationManifest,
        docs: list[ParsedDocument],
    ) -> str:
        blocks = [
            self._build_manifest_frontmatter(manifest),
            self._build_inventory_header(manifest, docs),
        ]
        blocks.extend(
            self._format_document_block(idx, doc)
            for idx, doc in enumerate(docs, start=1)
        )
        return "\n\n".join(blocks).strip() + "\n"

    @staticmethod
    def _build_manifest_frontmatter(manifest: ConsolidationManifest) -> str:
        safe_dossier_id = manifest.dossier_id.replace('"', '\\"')
        safe_input_dir = manifest.input_dir.replace("\\", "\\\\").replace('"', '\\"')
        return "\n".join(
            [
                "---",
                f'dossier_id: "{safe_dossier_id}"',
                f'created_at_utc: "{manifest.created_at_utc.isoformat()}"',
                f'input_dir: "{safe_input_dir}"',
                f"total_files_found: {manifest.total_files_found}",
                f"succeeded: {manifest.succeeded}",
                f"partial: {manifest.partial}",
                f"failed: {manifest.failed}",
                f"skipped: {manifest.skipped}",
                f"estimated_tokens: {manifest.estimated_tokens}",
                f"context_limit_warning: {str(manifest.context_limit_warning).lower()}",
                "---",
            ]
        )

    @staticmethod
    def _build_inventory_header(
        manifest: ConsolidationManifest,
        docs: list[ParsedDocument],
    ) -> str:
        lines = [
            f"# INVENTAIRE DU DOSSIER DE CONFORMITE : {manifest.dossier_id}",
            "",
            (
                f"- **Généré le (UTC)** : {manifest.created_at_utc.isoformat()}\n"
                f"- **Répertoire source** : `{manifest.input_dir}`\n"
                f"- **Bilan des pièces** : {manifest.total_files_found} trouvée(s) "
                f"({manifest.succeeded} OK, {manifest.partial} partielle(s), "
                f"{manifest.failed} en échec, {manifest.skipped} ignorée(s))\n"
                f"- **Volume estimé** : {manifest.estimated_tokens:,} tokens "
                f"({'ALERTE : seuil dépassé' if manifest.context_limit_warning else 'dans la limite'})"
            ),
            "",
            "| # | Fichier | Statut | Parser | SHA-256 | Remarque / Erreur |",
            "|---|---|---|---|---|---|",
        ]
        for idx, doc in enumerate(docs, start=1):
            err = (
                doc.error_message.replace("|", r"\|").replace("\r\n", " ").replace("\n", " ")
                if doc.error_message
                else "-"
            )
            lines.append(
                f"| {idx} | {doc.filepath} | {doc.status.value} | "
                f"{doc.parser_used} | `{doc.sha256}` | {err} |"
            )
        return "\n".join(lines)

    @staticmethod
    def _format_document_block(index: int, doc: ParsedDocument) -> str:
        header = (
            f"=== DEBUT PIECE | piece: {index} | fichier: {doc.filepath} | "
            f"statut: {doc.status.value} | parser: {doc.parser_used} | "
            f"sha256: {doc.sha256[:12]} ==="
        )
        lines = [header]

        if doc.status in (ParseStatus.SUCCESS, ParseStatus.PARTIAL) and doc.markdown_content:
            if doc.error_message:
                lines.append(f"> NOTE PARSING : {doc.error_message}")
            lines.append(doc.markdown_content)
        elif doc.error_message:
            lines.append(f"[CONTENU INDISPONIBLE — {doc.error_message}]")
        else:
            lines.append("[CONTENU VIDE]")

        lines.append(f"=== FIN PIECE | fichier: {doc.filepath} ===")
        return "\n".join(lines)

    @staticmethod
    def _estimate_tokens(text: str) -> int:
        try:
            import tiktoken

            return len(tiktoken.get_encoding("cl100k_base").encode(text))
        except Exception:
            return max(1, int(len(text) / 3.5))