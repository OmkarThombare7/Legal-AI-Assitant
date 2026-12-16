import base64
import io
import os
from typing import Any

import docx
import PyPDF2

from config.groq_client import VISION_OCR_MODEL, get_groq_client

try:
    import pytesseract
    from PIL import Image

    _DEFAULT_TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    if os.path.exists(_DEFAULT_TESSERACT_PATH):
        pytesseract.pytesseract.tesseract_cmd = _DEFAULT_TESSERACT_PATH
    _OCR_AVAILABLE = True
except Exception:
    pytesseract = None
    Image = None
    _OCR_AVAILABLE = False

_IMAGE_MIME_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


def _ocr_image_bytes_with_groq(file_bytes: bytes, mime_type: str) -> str:
    """Extract readable text from an image using Groq's multimodal vision model."""
    encoded = base64.b64encode(file_bytes).decode("ascii")
    response = get_groq_client().chat.completions.create(
        model=VISION_OCR_MODEL,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "Perform strict OCR on this document image. Transcribe all visible "
                            "text verbatim, preserving headings, labels, numbers, and line breaks. "
                            "Do not add commentary or fabricate missing text."
                        ),
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime_type};base64,{encoded}"},
                    },
                ],
            }
        ],
        temperature=0.1,
        max_tokens=2048,
    )
    return (response.choices[0].message.content or "").strip()


def _ocr_pdf_page(file_bytes: bytes, page: Any, page_index: int) -> str:
    """Attempt OCR on a scanned PDF page using local Tesseract or Groq Vision on embedded images."""
    if _OCR_AVAILABLE:
        try:
            import pdfplumber

            with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                if page_index < len(pdf.pages):
                    page_image = pdf.pages[page_index].to_image(resolution=200).original
                    text = pytesseract.image_to_string(page_image).strip()
                    if text:
                        return text
        except Exception:
            pass

    if os.getenv("GROQ_API_KEY"):
        try:
            parts: list[str] = []
            for img in getattr(page, "images", [])[:3]:
                img_name = getattr(img, "name", "") or ""
                ext = img_name.rsplit(".", 1)[-1].lower() if "." in img_name else ""
                mime = _IMAGE_MIME_TYPES.get(ext)
                if mime and getattr(img, "data", None):
                    extracted = _ocr_image_bytes_with_groq(img.data, mime)
                    if extracted:
                        parts.append(extracted)
            if parts:
                return "\n".join(parts)
        except Exception:
            return ""

    return ""


def _extract_pdf_sections(file_bytes: bytes, filename: str) -> list[dict[str, Any]]:
    """Extract text per page from a PDF, falling back to OCR when available."""
    reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
    sections: list[dict[str, Any]] = []

    for idx, page in enumerate(reader.pages):
        page_text = (page.extract_text() or "").strip()
        if not page_text:
            page_text = _ocr_pdf_page(file_bytes, page, idx)
        if page_text:
            sections.append({"source": filename, "page": idx + 1, "text": page_text})

    return sections


def _extract_docx_sections(file_bytes: bytes, filename: str) -> list[dict[str, Any]]:
    """Extract paragraphs and table rows from a DOCX document."""
    document = docx.Document(io.BytesIO(file_bytes))
    parts: list[str] = []

    for para in document.paragraphs:
        text = para.text.strip()
        if text:
            parts.append(text)

    for table in document.tables:
        for row in table.rows:
            row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if row_cells:
                parts.append(" | ".join(row_cells))

    combined = "\n".join(parts).strip()
    return [{"source": filename, "page": 1, "text": combined}] if combined else []


def _extract_image_sections(file_bytes: bytes, filename: str) -> list[dict[str, Any]]:
    """Run OCR on an image using Groq Vision (serverless-compatible) or local Tesseract."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpeg"
    mime_type = _IMAGE_MIME_TYPES.get(ext, "image/jpeg")

    if os.getenv("GROQ_API_KEY"):
        text = _ocr_image_bytes_with_groq(file_bytes, mime_type)
        return [{"source": filename, "page": 1, "text": text}] if text else []

    if _OCR_AVAILABLE and Image is not None and pytesseract is not None:
        image = Image.open(io.BytesIO(file_bytes))
        text = pytesseract.image_to_string(image).strip()
        return [{"source": filename, "page": 1, "text": text}] if text else []

    raise ValueError(
        "Image OCR requires GROQ_API_KEY to be configured in environment variables."
    )


def _extract_txt_sections(file_bytes: bytes, filename: str) -> list[dict[str, Any]]:
    """Decode plain text bytes using UTF-8 with latin-1 fallback."""
    try:
        text = file_bytes.decode("utf-8").strip()
    except UnicodeDecodeError:
        text = file_bytes.decode("latin-1").strip()
    return [{"source": filename, "page": 1, "text": text}] if text else []


def extract_sections_from_bytes(file_bytes: bytes, filename: str) -> list[dict[str, Any]]:
    """Return a list of {source, page, text} sections extracted from raw file bytes."""
    file_type = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    extractors = {
        "pdf": _extract_pdf_sections,
        "docx": _extract_docx_sections,
        "png": _extract_image_sections,
        "jpg": _extract_image_sections,
        "jpeg": _extract_image_sections,
        "webp": _extract_image_sections,
        "txt": _extract_txt_sections,
    }
    extractor = extractors.get(file_type)
    if extractor is None:
        raise ValueError(f"Unsupported file type: .{file_type or 'unknown'}")

    return extractor(file_bytes, filename)


def load_document_sections(uploaded_file: Any) -> list[dict[str, Any]]:
    """Return a list of {source, page, text} sections extracted from an uploaded file object."""
    filename = getattr(uploaded_file, "name", None) or getattr(uploaded_file, "filename", "document")

    if hasattr(uploaded_file, "seek"):
        uploaded_file.seek(0)
    file_bytes = uploaded_file.read()
    if hasattr(uploaded_file, "seek"):
        uploaded_file.seek(0)

    return extract_sections_from_bytes(file_bytes, filename)


def format_sections(sections: list[dict[str, Any]], include_source: bool = False) -> str:
    """Format extracted sections into readable page-tagged text."""
    blocks = []
    for sec in sections:
        label = (
            f"[{sec['source']} | Page {sec['page']}]"
            if include_source
            else f"[Page {sec['page']}]"
        )
        blocks.append(f"{label}\n{sec['text']}")
    return "\n\n".join(blocks)


def load_file(uploaded_file: Any) -> str:
    """Extract readable text from a single uploaded file."""
    try:
        sections = load_document_sections(uploaded_file)
        if not sections:
            return "⚠️ No text could be extracted from the file."
        return format_sections(sections, include_source=False)
    except Exception as e:
        return f"❌ Error processing file: {e}"


def load_multiple_byte_files(
    files: list[tuple[str, bytes]],
) -> tuple[str, list[dict[str, Any]], list[str]]:
    """Extract and combine sections across multiple (filename, bytes) tuples."""
    all_sections: list[dict[str, Any]] = []
    warnings: list[str] = []

    for filename, file_bytes in files:
        try:
            sections = extract_sections_from_bytes(file_bytes, filename)
            if not sections:
                warnings.append(f"No readable text found in {filename}.")
            else:
                all_sections.extend(sections)
        except Exception as exc:
            warnings.append(f"Failed to read {filename}: {exc}")

    formatted = format_sections(all_sections, include_source=len(files) > 1)
    return formatted, all_sections, warnings


def load_multiple_files(uploaded_files: list[Any]) -> tuple[str, list[dict[str, Any]], list[str]]:
    """Extract and combine sections across multiple uploaded file objects."""
    pairs: list[tuple[str, bytes]] = []
    for uploaded_file in uploaded_files:
        name = getattr(uploaded_file, "name", None) or getattr(uploaded_file, "filename", "document")
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(0)
        data = uploaded_file.read()
        if hasattr(uploaded_file, "seek"):
            uploaded_file.seek(0)
        pairs.append((name, data))
    return load_multiple_byte_files(pairs)
