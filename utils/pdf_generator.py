"""Génération locale du PDF A4 'Avis de conformité' avec ReportLab."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any

from reportlab.lib.colors import Color
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas

from .compliance import (
    extract_verdict_entry,
    format_french_date,
    normalize_compliance_sections,
    sanitize_pdf_text,
)

PAGE_WIDTH = 595.28  # A4 en points
PAGE_HEIGHT = 841.89
MARGIN_X = 56.0
MARGIN_TOP = 64.0
MARGIN_BOTTOM = 58.0
CONTENT_WIDTH = PAGE_WIDTH - MARGIN_X * 2

FONT_REGULAR = "Helvetica"
FONT_BOLD = "Helvetica-Bold"

COLOR_INK = Color(0.094, 0.094, 0.106)      # #18181b
COLOR_MUTED = Color(0.443, 0.443, 0.478)    # #71717a
COLOR_BORDER = Color(0.894, 0.894, 0.906)   # #e4e4e7
COLOR_SURFACE = Color(0.976, 0.976, 0.980)  # #f9f9fa
COLOR_VIOLET = Color(0.298, 0.114, 0.584)   # #4c1d95


class _PaginatedCanvas(canvas.Canvas):
    """Canvas ReportLab numérotant 'page / total' en pied de chaque page."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for idx, state in enumerate(self._saved_page_states):
            self.__dict__.update(state)
            self._draw_footer(idx + 1, total_pages)
            super().showPage()
        super().save()

    def _draw_footer(self, page_num: int, total_pages: int) -> None:
        page_label = f"{page_num} / {total_pages}"
        label_width = stringWidth(page_label, FONT_REGULAR, 8.5)
        self.setFont(FONT_REGULAR, 8.5)
        self.setFillColor(COLOR_MUTED)
        self.drawString(PAGE_WIDTH - MARGIN_X - label_width, 28.0, page_label)
        self.drawString(MARGIN_X, 28.0, sanitize_pdf_text("Avis de conformité"))


def wrap_text(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
    safe = sanitize_pdf_text(text)
    raw_paragraphs = safe.split("\n")
    lines: list[str] = []

    for para in raw_paragraphs:
        trimmed = para.strip()
        if not trimmed:
            lines.append("")
            continue

        words = trimmed.split()
        current_line = ""

        for word in words:
            candidate = f"{current_line} {word}" if current_line else word
            if stringWidth(candidate, font_name, font_size) <= max_width:
                current_line = candidate
            else:
                if current_line:
                    lines.append(current_line)
                    current_line = ""
                if stringWidth(word, font_name, font_size) > max_width:
                    chunk = ""
                    for ch in word:
                        if stringWidth(chunk + ch, font_name, font_size) <= max_width:
                            chunk += ch
                        else:
                            if chunk:
                                lines.append(chunk)
                            chunk = ch
                    current_line = chunk
                else:
                    current_line = word

        if current_line:
            lines.append(current_line)

    return lines if lines else [""]


def generate_compliance_pdf_bytes(
    data: dict[str, Any],
    source_files: list[str] | None = None,
    generated_at: datetime | None = None,
) -> bytes:
    buffer = io.BytesIO()
    c = _PaginatedCanvas(buffer, pagesize=(PAGE_WIDTH, PAGE_HEIGHT))
    c.setTitle(sanitize_pdf_text("Avis de conformité"))
    c.setSubject(sanitize_pdf_text("Synthèse de conformité générée automatiquement"))

    timestamp = generated_at or datetime.now(timezone.utc)
    formatted_date = sanitize_pdf_text(format_french_date(timestamp))

    verdict_entry = extract_verdict_entry(data)
    verdict = verdict_entry[1] if verdict_entry else None
    sections = normalize_compliance_sections(
        data,
        omit_top_level_keys=[verdict_entry[0]] if verdict_entry else None,
    )

    y = 0.0
    has_active_page = False

    def create_page(is_first: bool) -> None:
        nonlocal y, has_active_page
        if has_active_page:
            c.showPage()
        has_active_page = True
        if is_first:
            c.setFillColor(COLOR_VIOLET)
            c.rect(0, PAGE_HEIGHT - 4.0, PAGE_WIDTH, 4.0, stroke=0, fill=1)
            y = PAGE_HEIGHT - MARGIN_TOP
        else:
            y = PAGE_HEIGHT - MARGIN_TOP + 10.0

    def ensure_space(needed_height: float) -> None:
        if y - needed_height < MARGIN_BOTTOM:
            create_page(False)

    def draw_horizontal_rule(
        spacing_top: float = 0.0,
        spacing_bottom: float = 14.0,
        thickness: float = 0.75,
    ) -> None:
        nonlocal y
        y -= spacing_top
        c.setStrokeColor(COLOR_BORDER)
        c.setLineWidth(thickness)
        c.line(MARGIN_X, y, PAGE_WIDTH - MARGIN_X, y)
        y -= spacing_bottom

    create_page(True)

    c.setFont(FONT_BOLD, 24.0)
    c.setFillColor(COLOR_INK)
    c.drawString(MARGIN_X, y - 22.0, sanitize_pdf_text("Avis de conformité"))

    date_width = stringWidth(formatted_date, FONT_REGULAR, 9.5)
    c.setFont(FONT_REGULAR, 9.5)
    c.setFillColor(COLOR_MUTED)
    c.drawString(PAGE_WIDTH - MARGIN_X - date_width, y - 18.0, formatted_date)

    y -= 36.0

    if verdict:
        safe_verdict = sanitize_pdf_text(f"Conclusion : {verdict}")
        verdict_lines = wrap_text(safe_verdict, FONT_BOLD, 10.5, CONTENT_WIDTH - 24.0)
        box_height = len(verdict_lines) * 15.0 + 18.0

        c.setFillColor(COLOR_SURFACE)
        c.setStrokeColor(COLOR_BORDER)
        c.setLineWidth(0.75)
        c.rect(MARGIN_X, y - box_height, CONTENT_WIDTH, box_height, stroke=1, fill=1)

        c.setFont(FONT_BOLD, 10.5)
        c.setFillColor(COLOR_VIOLET)
        vy = y - 19.0
        for line in verdict_lines:
            c.drawString(MARGIN_X + 12.0, vy, line)
            vy -= 15.0
        y -= box_height + 18.0
    else:
        draw_horizontal_rule(4.0, 20.0)

    label_col_width = 178.0
    value_col_x = MARGIN_X + label_col_width + 16.0
    value_col_width = CONTENT_WIDTH - label_col_width - 16.0

    for section in sections:
        safe_title = sanitize_pdf_text(section.title)
        ensure_space(48.0)

        c.setFont(FONT_BOLD, 11.5)
        c.setFillColor(COLOR_VIOLET)
        c.drawString(MARGIN_X, y - 12.0, safe_title)
        y -= 20.0

        draw_horizontal_rule(0.0, 14.0, thickness=0.6)

        for fld in section.fields:
            label_lines = wrap_text(fld.label, FONT_REGULAR, 9.25, label_col_width)
            value_lines = wrap_text(fld.value, FONT_REGULAR, 9.5, value_col_width)
            row_lines = max(len(label_lines), len(value_lines))
            row_height = row_lines * 13.5 + 8.0

            ensure_space(row_height + 4.0)

            c.setFont(FONT_REGULAR, 9.25)
            c.setFillColor(COLOR_MUTED)
            ly = y - 9.0
            for l_line in label_lines:
                c.drawString(MARGIN_X, ly, l_line)
                ly -= 13.5

            c.setFont(FONT_REGULAR, 9.5)
            c.setFillColor(COLOR_INK)
            vy = y - 9.0
            for v_line in value_lines:
                c.drawString(value_col_x, vy, v_line)
                vy -= 13.5

            y -= row_height

        for para in section.paragraphs:
            lines = wrap_text(para, FONT_REGULAR, 9.75, CONTENT_WIDTH)
            for line in lines:
                if not line:
                    y -= 7.0
                    continue
                ensure_space(16.0)
                c.setFont(FONT_REGULAR, 9.75)
                c.setFillColor(COLOR_INK)
                c.drawString(MARGIN_X, y - 9.0, line)
                y -= 14.0
            y -= 6.0

        for item in section.list_items:
            lines = wrap_text(item, FONT_REGULAR, 9.5, CONTENT_WIDTH - 14.0)
            item_height = len(lines) * 13.5 + 5.0
            ensure_space(item_height)

            c.setFont(FONT_BOLD, 9.5)
            c.setFillColor(COLOR_VIOLET)
            c.drawString(MARGIN_X + 2.0, y - 9.0, "-")

            c.setFont(FONT_REGULAR, 9.5)
            c.setFillColor(COLOR_INK)
            iy = y - 9.0
            for line in lines:
                c.drawString(MARGIN_X + 14.0, iy, line)
                iy -= 13.5
            y -= item_height

        y -= 16.0

    clean_files = [f.strip() for f in (source_files or []) if f and f.strip()]
    if clean_files:
        ensure_space(44.0)
        c.setFont(FONT_BOLD, 11.5)
        c.setFillColor(COLOR_VIOLET)
        c.drawString(MARGIN_X, y - 12.0, sanitize_pdf_text("Pièces analysées"))
        y -= 20.0
        draw_horizontal_rule(0.0, 14.0, thickness=0.6)

        for file_name in clean_files:
            lines = wrap_text(file_name, FONT_REGULAR, 9.25, CONTENT_WIDTH - 14.0)
            ensure_space(len(lines) * 13.0 + 4.0)

            c.setFont(FONT_REGULAR, 9.25)
            c.setFillColor(COLOR_MUTED)
            c.drawString(MARGIN_X + 2.0, y - 9.0, "-")
            fy = y - 9.0
            for line in lines:
                c.drawString(MARGIN_X + 14.0, fy, line)
                fy -= 13.0
            y -= len(lines) * 13.0 + 3.0

    c.showPage()
    c.save()
    return buffer.getvalue()
