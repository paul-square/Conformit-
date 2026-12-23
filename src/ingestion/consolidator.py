import logging
import re
from pathlib import Path

from src.ingestion.models import (
    ConsolidationManifest,
    DocumentAuditEntry,
    ParsedDocument,
    ParseStatus,
)

logger = logging.getLogger(__name__)

DOSSIER_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def validate_dossier_id(dossier_id: str) -> str:
    cleaned = dossier_id.strip()
    if not cleaned or ".." in cleaned or not DOSSIER_ID_PATTERN.match(cleaned):
        raise ValueError(
            f"Identifiant de dossier invalide : '{dossier_id}'. "
            "Caractères autorisés : lettres, chiffres, '-', '_' et '.' (sans '..')."
        )
    return cleaned


# Alias rétrocompatible
_validate_dossier_id = validate_dossier_id


class TextConsolidator:
    def __init__(self, max_context_tokens: int = 100_000) -> None:
        self.max_context_tokens = max_context_tokens

    def consolidate(
        self,
        dossier_id: str,
        documents: list[ParsedDocument],
        output_dir: Path,
    ) -> tuple[Path, Path, ConsolidationManifest]:
        dossier_id = validate_dossier_id(dossier_id)
        dossier_out = output_dir / dossier_id
        dossier_out.mkdir(parents=True, exist_ok=True)

        sorted_docs = sorted(documents, key=lambda d: d.filepath)

        manifest = ConsolidationManifest(
            dossier_id=dossier_id,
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
        return "\n".join(
            [
                "---",
                f'dossier_id: "{safe_dossier_id}"',
                f'created_at_utc: "{manifest.created_at_utc.isoformat()}"',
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
                f"- **Bilan des pièces** : {manifest.total_files_found} fournie(s) "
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
            safe_path = doc.filepath.replace("|", r"\|")
            sha_display = f"`{doc.sha256}`" if doc.sha256 else "-"
            err = (
                doc.error_message.replace("|", r"\|").replace("\r\n", " ").replace("\n", " ")
                if doc.error_message
                else "-"
            )
            lines.append(
                f"| {idx} | `{safe_path}` | {doc.status.value} | "
                f"{doc.parser_used} | {sha_display} | {err} |"
            )
        return "\n".join(lines)

    @staticmethod
    def _format_document_block(index: int, doc: ParsedDocument) -> str:
        short_sha = doc.sha256[:12] if doc.sha256 else "none"
        header = (
            f"=== DEBUT PIECE | piece: {index} | fichier: {doc.filepath} | "
            f"statut: {doc.status.value} | parser: {doc.parser_used} | "
            f"sha256: {short_sha} ==="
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