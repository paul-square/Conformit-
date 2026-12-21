from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class ParseStatus(str, Enum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    SKIPPED = "skipped"


class ParsedDocument(BaseModel):
    filepath: str
    sha256: str
    status: ParseStatus
    parser_used: str
    markdown_content: str = ""
    error_message: Optional[str] = None


class DocumentAuditEntry(BaseModel):
    """Miroir de ParsedDocument sans markdown_content, pour manifest.json."""
    filepath: str
    sha256: str
    status: ParseStatus
    parser_used: str
    error_message: Optional[str] = None


class ConsolidationManifest(BaseModel):
    dossier_id: str
    created_at_utc: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    input_dir: str
    total_files_found: int
    succeeded: int
    partial: int
    failed: int
    skipped: int
    estimated_tokens: int
    context_limit_warning: bool = False
    documents: list[DocumentAuditEntry] = Field(default_factory=list)