from datetime import datetime
from typing import Any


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


def build_pdf_report(markdown_text: str) -> bytes:
    """Render report text into a clean downloadable PDF using fpdf2."""
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)

    for raw_line in markdown_text.splitlines():
        clean = raw_line.replace("**", "").replace("### ", "").replace("## ", "").replace("# ", "")
        # Replace unsupported Unicode characters so core PDF fonts never raise encoding errors
        safe_line = clean.encode("latin-1", "replace").decode("latin-1")
        if not safe_line.strip():
            pdf.ln(4)
        else:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 6, safe_line, new_x="LMARGIN", new_y="NEXT")

    output: Any = pdf.output()
    return bytes(output) if not isinstance(output, bytes) else output
