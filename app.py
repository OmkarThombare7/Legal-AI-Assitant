from pathlib import Path
from typing import Any
import os

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config.groq_client import (
    DEFAULT_LANGUAGE,
    DEFAULT_MODEL,
    SUPPORTED_LANGUAGES,
    SUPPORTED_MODELS,
)
from utils.exporter import build_markdown_report, build_pdf_report
from utils.file_loader import (
    extract_sections_from_bytes,
    format_sections,
    load_multiple_byte_files,
)
from utils.legal_analyzer import analyze_legal_aspect, compare_contracts
from utils.qa_engine import ask_question
from utils.rag_engine import build_rag_index, chunk_sections
from utils.summarizer import summarize_text

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Legal AI Assistant")


@app.middleware("http")
async def disable_static_cache(request: Request, call_next: Any) -> Response:
    response = await call_next(request)
    if request.url.path == "/" or request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _require_groq_key() -> None:
    if not os.getenv("GROQ_API_KEY"):
        raise HTTPException(
            status_code=503,
            detail=(
                "GROQ_API_KEY is not configured. Add it in Vercel Project Settings -> "
                "Environment Variables (or in your local .env file)."
            ),
        )


def _validate_model(model: str | None) -> str:
    if model and model in SUPPORTED_MODELS:
        return model
    return DEFAULT_MODEL


def _validate_language(language: str | None) -> str:
    if language and language in SUPPORTED_LANGUAGES:
        return language
    return DEFAULT_LANGUAGE


class SummarizeRequest(BaseModel):
    text: str
    model: str | None = DEFAULT_MODEL
    language: str | None = DEFAULT_LANGUAGE


class AnalyzeRequest(BaseModel):
    text: str
    aspect: str
    model: str | None = DEFAULT_MODEL


class QARequest(BaseModel):
    text: str
    sections: list[dict[str, Any]] = Field(default_factory=list)
    question: str
    model: str | None = DEFAULT_MODEL
    chat_history: list[dict[str, str]] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=2, le=8)


class ExportRequest(BaseModel):
    doc_names: list[str] = Field(default_factory=list)
    summary: str | None = ""
    analyses: dict[str, str] = Field(default_factory=dict)
    chat_history: list[dict[str, str]] = Field(default_factory=list)


@app.get("/", response_class=HTMLResponse)
async def serve_home() -> HTMLResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend index.html not found.")
    return HTMLResponse(content=index_path.read_text(encoding="utf-8"))


@app.get("/api/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/config")
async def get_config() -> dict[str, Any]:
    return {
        "models": SUPPORTED_MODELS,
        "default_model": DEFAULT_MODEL,
        "languages": SUPPORTED_LANGUAGES,
        "default_language": DEFAULT_LANGUAGE,
        "groq_configured": bool(os.getenv("GROQ_API_KEY")),
    }


@app.post("/api/extract")
async def extract_documents(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Please upload at least one file.")

    file_pairs: list[tuple[str, bytes]] = []
    for f in files:
        data = await f.read()
        file_pairs.append((f.filename or "document", data))

    formatted_text, sections, warnings = load_multiple_byte_files(file_pairs)
    chunks = chunk_sections(sections) if sections else []

    return {
        "doc_names": [name for name, _ in file_pairs],
        "doc_text": formatted_text,
        "sections": sections,
        "warnings": warnings,
        "chunk_count": len(chunks),
    }


@app.post("/api/summarize")
async def summarize_document(payload: SummarizeRequest) -> dict[str, str]:
    _require_groq_key()
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="No document text provided.")
    model = _validate_model(payload.model)
    language = _validate_language(payload.language)
    summary = summarize_text(payload.text, model=model, language=language)
    return {"summary": summary, "language": language}


@app.post("/api/analyze")
async def analyze_document(payload: AnalyzeRequest) -> dict[str, str]:
    _require_groq_key()
    if payload.aspect not in ("entities", "risks", "obligations"):
        raise HTTPException(status_code=400, detail=f"Unsupported aspect: {payload.aspect}")
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="No document text provided.")
    model = _validate_model(payload.model)
    result = analyze_legal_aspect(payload.text, payload.aspect, model=model)
    return {"aspect": payload.aspect, "result": result}


@app.post("/api/qa")
async def question_answering(payload: QARequest) -> dict[str, Any]:
    _require_groq_key()
    if not payload.question.strip():
        raise HTTPException(status_code=400, detail="Please enter a question.")
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="No document text available.")

    model = _validate_model(payload.model)
    rag_index = build_rag_index(payload.sections) if payload.sections else None
    answer, sources = ask_question(
        text=payload.text,
        question=payload.question,
        model=model,
        rag_index=rag_index,
        chat_history=payload.chat_history,
        top_k=payload.top_k,
    )
    return {"answer": answer, "sources": sources}


@app.post("/api/compare")
async def compare_documents(
    file_a: UploadFile = File(...),
    file_b: UploadFile = File(...),
    model: str = Form(DEFAULT_MODEL),
) -> dict[str, str]:
    _require_groq_key()
    try:
        bytes_a = await file_a.read()
        bytes_b = await file_b.read()
        name_a = file_a.filename or "Document A"
        name_b = file_b.filename or "Document B"

        sec_a = extract_sections_from_bytes(bytes_a, name_a)
        sec_b = extract_sections_from_bytes(bytes_b, name_b)
        text_a = format_sections(sec_a)
        text_b = format_sections(sec_b)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read documents: {exc}") from exc

    selected_model = _validate_model(model)
    comparison = compare_contracts(
        text_a=text_a,
        name_a=name_a,
        text_b=text_b,
        name_b=name_b,
        model=selected_model,
    )
    return {"comparison": comparison, "name_a": name_a, "name_b": name_b}


@app.post("/api/export/markdown")
async def export_markdown(payload: ExportRequest) -> dict[str, str]:
    report_md = build_markdown_report(
        doc_names=payload.doc_names,
        summary=payload.summary,
        analyses=payload.analyses,
        chat_history=payload.chat_history,
    )
    return {"markdown": report_md}


@app.post("/api/export/pdf")
async def export_pdf(payload: ExportRequest) -> Response:
    report_md = build_markdown_report(
        doc_names=payload.doc_names,
        summary=payload.summary,
        analyses=payload.analyses,
        chat_history=payload.chat_history,
    )
    try:
        pdf_bytes = build_pdf_report(report_md)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PDF export unavailable: {exc}") from exc

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="legal_report.pdf"'},
    )
