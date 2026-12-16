from datetime import datetime
from pathlib import Path
import re
from typing import Any

from fpdf import FPDF

_FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"
_NOTO_REG = _FONTS_DIR / "NotoSans-Regular.ttf"
_NOTO_BOLD = _FONTS_DIR / "NotoSans-Bold.ttf"
_DEVA_REG = _FONTS_DIR / "NotoSansDevanagari-Regular.ttf"
_DEVA_BOLD = _FONTS_DIR / "NotoSansDevanagari-Bold.ttf"

# Palette matching the Legal AI Assistant dark-gold theme (adapted for crisp white paper)
_INK = (20, 26, 36)
_MUTED = (95, 107, 124)
_SLATE = (14, 17, 23)
_GOLD = (212, 163, 89)
_CARD_BG = (246, 248, 251)
_CARD_BORDER = (222, 227, 235)
_WARN_BG = (253, 248, 238)
_BULLET_RE = re.compile(r"^(?:[-*+])\s+(.+)$")
_NUMBERED_RE = re.compile(r"^(\d+\.)\s+(.+)$")


def build_markdown_report(
    doc_names: list[str],
    summary: str | None = None,
    analyses: dict[str, str] | None = None,
    chat_history: list[dict[str, str]] | None = None,
) -> str:
    """Compile summary, legal analyses, and Q&A transcript into a Markdown report."""
    lines = [
        "# Legal AI Assistant Report",
        f"- **Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- **Documents:** {', '.join(doc_names) if doc_names else 'N/A'}",
        "",
        "> Disclaimer: This report is AI-generated for informational review only and does not constitute formal legal advice.",
        "",
    ]

    if summary:
        lines.extend(["## Document Summary", summary, ""])

    if analyses:
        titles = {
            "entities": "Key Parties, Dates & Governing Law",
            "risks": "Risks & Red Flags",
            "obligations": "Obligations & Deadlines",
        }
        for key, content in analyses.items():
            if content:
                lines.extend([f"## {titles.get(key, key.title())}", content, ""])

    if chat_history:
        lines.append("## Q&A Transcript")
        for turn in chat_history:
            speaker = "User" if turn.get("role") == "user" else "Assistant"
            lines.extend([f"**{speaker}:**", turn.get("content", ""), ""])

    return "\n".join(lines)


class _LegalReportPDF(FPDF):
    """Styled PDF builder with Unicode + Devanagari shaping and running footer."""

    def __init__(self) -> None:
        super().__init__(format="A4")
        self.set_margins(16, 16, 16)
        self.set_auto_page_break(auto=True, margin=18)
        self.alias_nb_pages()
        self.unicode_ready = self._configure_fonts()
        self.body_font = "NotoSans" if self.unicode_ready else "Helvetica"

    def _configure_fonts(self) -> bool:
        if not (
            _NOTO_REG.exists()
            and _NOTO_BOLD.exists()
            and _DEVA_REG.exists()
            and _DEVA_BOLD.exists()
        ):
            return False
        try:
            import uharfbuzz  # noqa: F401
        except Exception:
            return False

        self.add_font("NotoSans", style="", fname=str(_NOTO_REG))
        self.add_font("NotoSans", style="B", fname=str(_NOTO_BOLD))
        self.add_font("NotoDeva", style="", fname=str(_DEVA_REG))
        self.add_font("NotoDeva", style="B", fname=str(_DEVA_BOLD))
        self.set_text_shaping(True)
        self.set_fallback_fonts(["NotoDeva"])
        return True

    def safe_text(self, text: str) -> str:
        # Strip inline markdown/backticks and unsupported emoji glyphs cleanly
        cleaned = text.replace("`", "")
        if self.unicode_ready:
            return "".join(ch for ch in cleaned if ord(ch) <= 0xFFFF)
        return cleaned.encode("latin-1", "replace").decode("latin-1")

    def write_markdown_line(
        self,
        text: str,
        x: float,
        width: float,
        line_h: float = 5.8,
        use_markdown: bool = True,
    ) -> None:
        safe = self.safe_text(text)
        # Escape "--" so fpdf2 markdown parser does not interpret hyphens as strikethrough
        md_safe = safe.replace("--", "\u2013") if use_markdown else safe
        self.set_x(x)
        try:
            self.multi_cell(
                width,
                line_h,
                md_safe,
                markdown=use_markdown,
                new_x="LMARGIN",
                new_y="NEXT",
            )
        except Exception:
            self.set_x(x)
            self.multi_cell(
                width,
                line_h,
                safe.replace("**", ""),
                markdown=False,
                new_x="LMARGIN",
                new_y="NEXT",
            )

    def draw_banner(self, title: str) -> None:
        banner_h = 26
        self.set_fill_color(*_SLATE)
        self.rect(0, 0, self.w, banner_h, style="F")
        self.set_fill_color(*_GOLD)
        self.rect(0, banner_h, self.w, 1.5, style="F")

        self.set_y(6.5)
        self.set_x(self.l_margin)
        self.set_font(self.body_font, style="B", size=16)
        self.set_text_color(242, 244, 248)
        self.cell(self.epw, 7, self.safe_text(title), new_x="LMARGIN", new_y="NEXT")

        self.set_x(self.l_margin)
        self.set_font(self.body_font, style="", size=9.5)
        self.set_text_color(*_GOLD)
        self.cell(
            self.epw,
            5,
            self.safe_text("Executive Document Review & Legal Summary"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        self.set_y(banner_h + 7)
        self.set_text_color(*_INK)

    def draw_meta_card(self, meta_lines: list[str]) -> None:
        if not meta_lines:
            return
        line_h = 5.5
        pad_y = 3.5
        box_h = len(meta_lines) * line_h + pad_y * 2
        y_start = self.get_y()

        self.set_fill_color(*_CARD_BG)
        self.set_draw_color(*_CARD_BORDER)
        self.rect(self.l_margin, y_start, self.epw, box_h, style="DF")
        self.set_fill_color(*_GOLD)
        self.rect(self.l_margin, y_start, 2.2, box_h, style="F")

        self.set_y(y_start + pad_y)
        self.set_font(self.body_font, style="", size=9.5)
        self.set_text_color(*_INK)
        for item in meta_lines:
            self.write_markdown_line(
                item,
                x=self.l_margin + 5,
                width=self.epw - 8,
                line_h=line_h,
                use_markdown=True,
            )
        self.set_y(y_start + box_h + 4)

    def draw_callout(self, text: str) -> None:
        y_start = self.get_y()
        self.set_font(self.body_font, style="", size=9)
        safe = self.safe_text(text)
        # Estimate wrapped lines to size the background card cleanly
        lines = self.multi_cell(
            self.epw - 10,
            4.8,
            safe,
            dry_run=True,
            output="LINES",
        )
        box_h = max(1, len(lines)) * 4.8 + 5
        if y_start + box_h > self.page_break_trigger:
            self.add_page()
            y_start = self.get_y()

        self.set_fill_color(*_WARN_BG)
        self.set_draw_color(*_GOLD)
        self.rect(self.l_margin, y_start, self.epw, box_h, style="F")
        self.rect(self.l_margin, y_start, 1.8, box_h, style="F")

        self.set_y(y_start + 2.5)
        self.set_text_color(85, 67, 34)
        self.write_markdown_line(
            safe,
            x=self.l_margin + 5,
            width=self.epw - 8,
            line_h=4.8,
            use_markdown=False,
        )
        self.set_text_color(*_INK)
        self.set_y(y_start + box_h + 5)

    def draw_section_heading(self, heading: str) -> None:
        if self.get_y() > self.page_break_trigger - 22:
            self.add_page()
        self.ln(2.5)
        self.set_x(self.l_margin)
        self.set_font(self.body_font, style="B", size=12.5)
        self.set_text_color(*_SLATE)
        self.write_markdown_line(
            heading,
            x=self.l_margin,
            width=self.epw,
            line_h=6.8,
            use_markdown=False,
        )
        y_line = self.get_y() + 0.5
        self.set_draw_color(*_GOLD)
        self.set_line_width(0.55)
        self.line(self.l_margin, y_line, self.l_margin + self.epw, y_line)
        self.set_line_width(0.2)
        self.ln(3.5)
        self.set_text_color(*_INK)

    def footer(self) -> None:
        self.set_y(-13)
        self.set_draw_color(*_CARD_BORDER)
        self.line(self.l_margin, self.get_y(), self.l_margin + self.epw, self.get_y())
        self.ln(1.5)
        self.set_font(self.body_font, style="", size=8)
        self.set_text_color(*_MUTED)
        self.set_x(self.l_margin)
        self.cell(self.epw * 0.7, 5, "Legal AI Assistant  |  Informational Review Only")
        self.cell(self.epw * 0.3, 5, f"Page {self.page_no()} of {{nb}}", align="R")


def build_pdf_report(markdown_text: str) -> bytes:
    """Render report Markdown into a styled, Unicode/Devanagari-capable PDF."""
    pdf = _LegalReportPDF()
    pdf.add_page()

    raw_lines = markdown_text.replace("\r\n", "\n").splitlines()
    title = "Legal AI Assistant Report"
    meta_lines: list[str] = []
    body_start = 0

    # Extract top title + metadata bullets if present
    for idx, line in enumerate(raw_lines):
        stripped = line.strip()
        if idx == 0 and stripped.startswith("# "):
            title = stripped[2:].strip()
            body_start = 1
            continue
        if body_start > 0 and idx <= 4:
            if stripped.startswith("- **") and (
                "Generated:" in stripped or "Documents:" in stripped
            ):
                meta_lines.append(stripped[2:].strip())
                body_start = idx + 1
                continue
            if not stripped:
                body_start = idx + 1
                continue
        break

    pdf.draw_banner(title)
    pdf.draw_meta_card(meta_lines)

    for raw_line in raw_lines[body_start:]:
        stripped = raw_line.strip()
        if not stripped:
            pdf.ln(2.5)
            continue

        if stripped in ("---", "***"):
            y_rule = pdf.get_y() + 1.5
            pdf.set_draw_color(*_CARD_BORDER)
            pdf.line(pdf.l_margin, y_rule, pdf.l_margin + pdf.epw, y_rule)
            pdf.ln(4)
            continue

        if stripped.startswith("# "):
            pdf.draw_section_heading(stripped[2:].strip())
            continue

        if stripped.startswith("## "):
            pdf.draw_section_heading(stripped[3:].strip())
            continue

        if stripped.startswith("### ") or stripped.startswith("#### "):
            heading_text = stripped.lstrip("#").strip()
            pdf.ln(1.5)
            pdf.set_font(pdf.body_font, style="B", size=10.8)
            pdf.set_text_color(30, 41, 59)
            pdf.write_markdown_line(
                heading_text,
                x=pdf.l_margin,
                width=pdf.epw,
                line_h=6,
                use_markdown=False,
            )
            pdf.set_text_color(*_INK)
            continue

        if stripped.startswith("> "):
            pdf.draw_callout(stripped[2:].strip())
            continue

        bullet_match = _BULLET_RE.match(stripped)
        if bullet_match:
            item_text = bullet_match.group(1).strip()
            if pdf.get_y() > pdf.page_break_trigger - 8:
                pdf.add_page()
            y_cur = pdf.get_y()
            pdf.set_font(pdf.body_font, style="B", size=10.5)
            pdf.set_text_color(*_GOLD)
            pdf.set_xy(pdf.l_margin + 2, y_cur)
            pdf.cell(4, 5.8, "\u2022")

            pdf.set_font(pdf.body_font, style="", size=10.2)
            pdf.set_text_color(*_INK)
            pdf.set_y(y_cur)
            pdf.write_markdown_line(
                item_text,
                x=pdf.l_margin + 7,
                width=pdf.epw - 7,
                line_h=5.8,
                use_markdown=True,
            )
            pdf.ln(0.8)
            continue

        num_match = _NUMBERED_RE.match(stripped)
        if num_match:
            num_label, item_text = num_match.group(1), num_match.group(2).strip()
            if pdf.get_y() > pdf.page_break_trigger - 8:
                pdf.add_page()
            y_cur = pdf.get_y()
            pdf.set_font(pdf.body_font, style="B", size=10.2)
            pdf.set_text_color(*_SLATE)
            pdf.set_xy(pdf.l_margin + 1, y_cur)
            pdf.cell(7, 5.8, num_label)

            pdf.set_font(pdf.body_font, style="", size=10.2)
            pdf.set_text_color(*_INK)
            pdf.set_y(y_cur)
            pdf.write_markdown_line(
                item_text,
                x=pdf.l_margin + 8,
                width=pdf.epw - 8,
                line_h=5.8,
                use_markdown=True,
            )
            pdf.ln(0.8)
            continue

        pdf.set_font(pdf.body_font, style="", size=10.2)
        pdf.set_text_color(*_INK)
        pdf.write_markdown_line(
            stripped,
            x=pdf.l_margin,
            width=pdf.epw,
            line_h=5.8,
            use_markdown=True,
        )

    output: Any = pdf.output()
    return bytes(output) if not isinstance(output, bytes) else output
