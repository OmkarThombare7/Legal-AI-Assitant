import html
import streamlit as st

from config.groq_client import SUPPORTED_MODELS
from utils.exporter import build_markdown_report, build_pdf_report
from utils.file_loader import format_sections, load_document_sections, load_multiple_files
from utils.legal_analyzer import analyze_legal_aspect, compare_contracts
from utils.qa_engine import ask_question
from utils.rag_engine import build_rag_index
from utils.summarizer import summarize_text

st.set_page_config(page_title="Legal AI Assistant", layout="wide")

CUSTOM_CSS = """
<style>
    /* Tighten Streamlit shell spacing on a 4px grid */
    .block-container {
        padding-top: 1.5rem !important;
        padding-bottom: 1.5rem !important;
        padding-left: 2rem !important;
        padding-right: 2rem !important;
        max-width: 1480px;
    }

    /* Hide anchor links next to headings */
    h1 a, h2 a, h3 a, .stMarkdown h1 a, .stMarkdown h2 a, .stMarkdown h3 a {
        display: none !important;
    }

    /* Header bar */
    .legal-header {
        display: flex;
        align-items: baseline;
        justify-content: space-between;
        gap: 16px;
        padding-bottom: 12px;
        margin-bottom: 16px;
        border-bottom: 1px solid rgba(242, 244, 248, 0.08);
    }
    .legal-title {
        font-size: 1.5rem;
        font-weight: 600;
        letter-spacing: -0.02em;
        color: #F2F4F8;
        margin: 0;
        line-height: 1.2;
    }
    .legal-subtitle {
        font-size: 0.875rem;
        color: #8F99AB;
        margin: 4px 0 0 0;
    }
    .legal-status-pill {
        font-size: 0.78rem;
        color: #D4A359;
        background: rgba(212, 163, 89, 0.10);
        border: 1px solid rgba(212, 163, 89, 0.25);
        border-radius: 6px;
        padding: 4px 10px;
        white-space: nowrap;
        font-variant-numeric: tabular-nums;
    }

    /* Quiet surface styling */
    section[data-testid="stSidebar"] {
        background-color: #11151C;
        border-right: 1px solid rgba(242, 244, 248, 0.08);
    }
    section[data-testid="stSidebar"] .block-container {
        padding-top: 1.5rem !important;
    }

    /* Keep buttons single-line and uniform */
    .stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
        border-radius: 8px !important;
        font-weight: 500 !important;
        font-size: 0.875rem !important;
        min-height: 38px !important;
        white-space: nowrap !important;
        border: 1px solid rgba(242, 244, 248, 0.12) !important;
        transition: background-color 150ms ease, border-color 150ms ease !important;
    }
    .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
        background-color: #D4A359 !important;
        color: #0E1117 !important;
        border-color: #D4A359 !important;
    }
    .stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {
        background-color: #DFB472 !important;
        border-color: #DFB472 !important;
    }

    /* Compact file uploader */
    [data-testid="stFileUploader"] section {
        padding: 12px 16px !important;
        border-radius: 10px !important;
        background-color: #141820 !important;
        border: 1px dashed rgba(242, 244, 248, 0.16) !important;
    }

    /* Tab bar refinement */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        border-bottom: 1px solid rgba(242, 244, 248, 0.08);
        padding-bottom: 0;
        margin-bottom: 12px;
    }
    .stTabs [data-baseweb="tab"] {
        height: 36px;
        padding: 0 12px;
        font-size: 0.875rem;
        font-weight: 500;
        color: #8F99AB;
        background: transparent;
    }
    .stTabs [aria-selected="true"] {
        color: #D4A359 !important;
    }

    /* Panel heading inside fixed panes */
    .pane-heading {
        font-size: 0.875rem;
        font-weight: 600;
        color: #E2E6EE;
        margin: 0 0 8px 0;
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    .pane-meta {
        font-size: 0.78rem;
        font-weight: 400;
        color: #7D8799;
        font-variant-numeric: tabular-nums;
    }

    /* Reader preformatted text */
    .doc-reader-body {
        font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
        font-size: 0.82rem;
        line-height: 1.55;
        color: #C9D1DF;
        white-space: pre-wrap;
        word-break: break-word;
    }

    /* Disclaimer footer */
    .legal-footer {
        margin-top: 12px;
        padding-top: 10px;
        border-top: 1px solid rgba(242, 244, 248, 0.08);
        font-size: 0.78rem;
        color: #7D8799;
    }
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

SUPPORTED_TYPES = ["pdf", "docx", "png", "jpg", "jpeg", "txt"]
PANE_HEIGHT = 560


def _init_state() -> None:
    defaults = {
        "doc_signature": None,
        "doc_names": [],
        "doc_text": "",
        "doc_sections": [],
        "doc_warnings": [],
        "rag_index": None,
        "rag_error": None,
        "summary": "",
        "analyses": {},
        "chat_history": [],
        "comparison_result": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _reset_analysis_state() -> None:
    st.session_state["summary"] = ""
    st.session_state["analyses"] = {}
    st.session_state["chat_history"] = []


_init_state()

# Sidebar
with st.sidebar:
    st.markdown("### Workspace")
    mode = st.radio(
        "Mode",
        ["Document Analysis", "Compare Contracts"],
        label_visibility="collapsed",
    )

    st.markdown("### Model & Retrieval")
    selected_model = st.selectbox("Groq Model", SUPPORTED_MODELS, index=0)
    top_k = st.slider("Retrieved Passages (Top-K)", min_value=2, max_value=8, value=5)

    st.markdown("### Reader")
    show_full_text = st.checkbox("Show Full Extracted Text", value=True)

    st.markdown("---")
    if st.button("Clear Results & Chat", use_container_width=True):
        _reset_analysis_state()
        st.session_state["comparison_result"] = ""
        st.rerun()

# Header
status_html = ""
if mode == "Document Analysis" and st.session_state["doc_text"]:
    rag_obj = st.session_state["rag_index"]
    chunk_count = len(rag_obj.chunks) if rag_obj else 0
    file_count = len(st.session_state["doc_names"])
    page_count = len(st.session_state["doc_sections"])
    status_html = (
        f"<span class='legal-status-pill'>"
        f"{file_count} file(s) · {page_count} section(s) · {chunk_count} RAG chunks"
        f"</span>"
    )

st.markdown(
    f"""
    <div class="legal-header">
        <div>
            <h1 class="legal-title">Legal AI Assistant</h1>
            <p class="legal-subtitle">Contract summarization, clause risk extraction, and citation-backed Q&amp;A</p>
        </div>
        {status_html}
    </div>
    """,
    unsafe_allow_html=True,
)

if mode == "Document Analysis":
    uploaded_files = st.file_uploader(
        "Upload documents (PDF, DOCX, PNG, JPG, TXT)",
        type=SUPPORTED_TYPES,
        accept_multiple_files=True,
    )

    if uploaded_files:
        signature = tuple((f.name, f.size) for f in uploaded_files)
        if st.session_state["doc_signature"] != signature:
            with st.spinner("Extracting document text and building FAISS index..."):
                formatted_text, sections, warnings = load_multiple_files(uploaded_files)
                st.session_state["doc_signature"] = signature
                st.session_state["doc_names"] = [f.name for f in uploaded_files]
                st.session_state["doc_text"] = formatted_text
                st.session_state["doc_sections"] = sections
                st.session_state["doc_warnings"] = warnings
                st.session_state["rag_error"] = None
                _reset_analysis_state()

                if sections:
                    try:
                        st.session_state["rag_index"] = build_rag_index(sections)
                    except Exception as exc:
                        st.session_state["rag_index"] = None
                        st.session_state["rag_error"] = str(exc)
                else:
                    st.session_state["rag_index"] = None
            st.rerun()

        for warning in st.session_state["doc_warnings"]:
            st.warning(warning)

        if st.session_state["rag_error"]:
            st.warning(
                f"Vector RAG index unavailable ({st.session_state['rag_error']}); "
                "using direct document context."
            )

        text = st.session_state["doc_text"]
        rag_index = st.session_state["rag_index"]

        if not text.strip():
            st.error("No readable text could be extracted from the uploaded file(s).")
        else:
            left_col, right_col = st.columns([1, 1.35], gap="medium")

            # Left Pane: Fixed-height Document Reader
            with left_col:
                st.markdown(
                    f"<div class='pane-heading'><span>Extracted Document</span>"
                    f"<span class='pane-meta'>{len(text):,} chars</span></div>",
                    unsafe_allow_html=True,
                )
                with st.container(height=PANE_HEIGHT, border=True):
                    display_text = (
                        text
                        if show_full_text
                        else text[:2500] + ("\n\n... (enable 'Show Full Extracted Text' in sidebar)" if len(text) > 2500 else "")
                    )
                    st.markdown(
                        f"<div class='doc-reader-body'>{html.escape(display_text)}</div>",
                        unsafe_allow_html=True,
                    )

            # Right Pane: Fixed-height Workbench
            with right_col:
                st.markdown(
                    f"<div class='pane-heading'><span>Analysis Workbench</span>"
                    f"<span class='pane-meta'>{html.escape(selected_model)}</span></div>",
                    unsafe_allow_html=True,
                )
                with st.container(height=PANE_HEIGHT, border=True):
                    tab_summary, tab_legal, tab_chat, tab_export = st.tabs(
                        ["Summary", "Risk & Clauses", "Q&A", "Export"]
                    )

                    with tab_summary:
                        if st.button("Generate Summary", type="primary"):
                            with st.spinner("Generating structured summary..."):
                                st.session_state["summary"] = summarize_text(
                                    text, model=selected_model
                                )

                        if st.session_state["summary"]:
                            st.markdown(st.session_state["summary"])
                        else:
                            st.caption("Generate a structured overview of parties, key clauses, and dates.")

                    with tab_legal:
                        b1, b2, b3 = st.columns(3, gap="small")
                        with b1:
                            if st.button("Parties & Dates", use_container_width=True):
                                with st.spinner("Extracting parties and dates..."):
                                    st.session_state["analyses"]["entities"] = analyze_legal_aspect(
                                        text, "entities", model=selected_model
                                    )
                        with b2:
                            if st.button("Risks & Flags", use_container_width=True):
                                with st.spinner("Reviewing clauses for risks..."):
                                    st.session_state["analyses"]["risks"] = analyze_legal_aspect(
                                        text, "risks", model=selected_model
                                    )
                        with b3:
                            if st.button("Obligations", use_container_width=True):
                                with st.spinner("Extracting obligations and deadlines..."):
                                    st.session_state["analyses"]["obligations"] = analyze_legal_aspect(
                                        text, "obligations", model=selected_model
                                    )

                        aspect_labels = {
                            "entities": "Key Parties, Dates & Governing Law",
                            "risks": "Risks & Red Flags",
                            "obligations": "Obligations & Deadlines",
                        }
                        if not st.session_state["analyses"]:
                            st.caption("Select an analysis above to inspect entities, risks, or obligations.")
                        else:
                            for key, heading in aspect_labels.items():
                                result = st.session_state["analyses"].get(key)
                                if result:
                                    with st.expander(heading, expanded=True):
                                        st.markdown(result)

                    with tab_chat:
                        chat_box = st.container(height=395, border=False)
                        with chat_box:
                            if not st.session_state["chat_history"]:
                                st.caption(
                                    "Ask a question below. Answers retrieve the most relevant passages "
                                    "via FAISS and cite page numbers."
                                )
                            for turn in st.session_state["chat_history"]:
                                with st.chat_message(turn["role"]):
                                    st.markdown(turn["content"])
                                    sources = turn.get("sources") or []
                                    if sources:
                                        with st.expander(f"Retrieved sources ({len(sources)})"):
                                            for src in sources:
                                                st.markdown(
                                                    f"**{src['source']} | Page {src['page']}** "
                                                    f"(score `{src['score']}`)"
                                                )
                                                st.caption(src["excerpt"])

                        with st.form("qa_form", clear_on_submit=True):
                            q_col, btn_col = st.columns([5, 1], gap="small")
                            with q_col:
                                question = st.text_input(
                                    "Ask a question",
                                    placeholder="Ask about termination, liability, payment terms...",
                                    label_visibility="collapsed",
                                )
                            with btn_col:
                                submitted = st.form_submit_button(
                                    "Ask", type="primary", use_container_width=True
                                )

                        if submitted and question.strip():
                            with st.spinner("Searching passages and generating answer..."):
                                answer, sources = ask_question(
                                    text=text,
                                    question=question,
                                    model=selected_model,
                                    rag_index=rag_index,
                                    chat_history=st.session_state["chat_history"],
                                    top_k=top_k,
                                )
                            st.session_state["chat_history"].append(
                                {"role": "user", "content": question}
                            )
                            st.session_state["chat_history"].append(
                                {"role": "assistant", "content": answer, "sources": sources}
                            )
                            st.rerun()

                    with tab_export:
                        has_exportable = bool(
                            st.session_state["summary"]
                            or st.session_state["analyses"]
                            or st.session_state["chat_history"]
                        )
                        if not has_exportable:
                            st.caption(
                                "Generate a summary, run a clause analysis, or ask a question first "
                                "to enable report export."
                            )
                        else:
                            report_md = build_markdown_report(
                                doc_names=st.session_state["doc_names"],
                                summary=st.session_state["summary"],
                                analyses=st.session_state["analyses"],
                                chat_history=st.session_state["chat_history"],
                            )
                            e1, e2 = st.columns(2, gap="small")
                            with e1:
                                st.download_button(
                                    "Download Markdown (.md)",
                                    data=report_md,
                                    file_name="legal_report.md",
                                    mime="text/markdown",
                                    use_container_width=True,
                                )
                            with e2:
                                try:
                                    pdf_bytes = build_pdf_report(report_md)
                                    st.download_button(
                                        "Download PDF (.pdf)",
                                        data=pdf_bytes,
                                        file_name="legal_report.pdf",
                                        mime="application/pdf",
                                        use_container_width=True,
                                    )
                                except Exception as exc:
                                    st.caption(f"PDF export unavailable: {exc}")

                            with st.expander("Report Preview", expanded=True):
                                st.markdown(report_md)
    else:
        with st.container(border=True):
            st.markdown("#### Ready for Document Review")
            st.caption(
                "Upload one or more legal files above (PDF, DOCX, scanned image, or TXT) to "
                "extract text, build a local FAISS search index, and review clauses."
            )

else:
    comp_col1, comp_col2 = st.columns(2, gap="medium")
    with comp_col1:
        file_a = st.file_uploader(
            "Document A (Original / Baseline)", type=SUPPORTED_TYPES, key="compare_a"
        )
    with comp_col2:
        file_b = st.file_uploader(
            "Document B (Revised / Counterparty)", type=SUPPORTED_TYPES, key="compare_b"
        )

    if file_a and file_b:
        if st.button("Compare Documents", type="primary"):
            with st.spinner("Extracting both documents and comparing clauses..."):
                try:
                    sec_a = load_document_sections(file_a)
                    sec_b = load_document_sections(file_b)
                    text_a = format_sections(sec_a)
                    text_b = format_sections(sec_b)
                    st.session_state["comparison_result"] = compare_contracts(
                        text_a=text_a,
                        name_a=file_a.name,
                        text_b=text_b,
                        name_b=file_b.name,
                        model=selected_model,
                    )
                except Exception as exc:
                    st.error(f"Failed to read documents: {exc}")

        if st.session_state["comparison_result"]:
            with st.container(height=480, border=True):
                st.markdown(st.session_state["comparison_result"])
            st.download_button(
                "Download Comparison (.md)",
                data=st.session_state["comparison_result"],
                file_name="contract_comparison.md",
                mime="text/markdown",
            )
    else:
        with st.container(border=True):
            st.caption("Upload both Document A and Document B above to compare additions, removals, and risk shifts.")

st.markdown(
    "<div class='legal-footer'>Disclaimer: AI-generated summaries, risk flags, and answers are for informational review only and do not constitute formal legal advice.</div>",
    unsafe_allow_html=True,
)
