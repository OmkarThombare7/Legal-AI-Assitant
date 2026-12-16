from typing import Any

from config.groq_client import DEFAULT_MODEL, get_groq_client
from utils.rag_engine import DocumentRAGIndex


def _format_retrieved_context(results: list[tuple[Any, float]]) -> str:
    blocks = []
    for chunk, score in results:
        blocks.append(
            f"[Source: {chunk.source} | Page {chunk.page} | Relevance: {score:.2f}]\n{chunk.text}"
        )
    return "\n\n---\n\n".join(blocks)


def ask_question(
    text: str,
    question: str,
    model: str = DEFAULT_MODEL,
    rag_index: DocumentRAGIndex | None = None,
    chat_history: list[dict[str, str]] | None = None,
    top_k: int = 5,
) -> tuple[str, list[dict[str, Any]]]:
    """Answer a question grounded in the uploaded legal document(s).

    Returns:
        (answer_markdown, retrieved_sources)
    """
    if not question or not question.strip():
        return "⚠️ Please enter a question.", []

    if not text or not text.strip():
        return "⚠️ No document text available to answer from.", []

    sources: list[dict[str, Any]] = []
    try:
        if rag_index is not None:
            retrieved = rag_index.retrieve(question, top_k=top_k)
            context = _format_retrieved_context(retrieved)
            sources = [
                {
                    "source": chunk.source,
                    "page": chunk.page,
                    "score": round(score, 3),
                    "excerpt": chunk.text,
                }
                for chunk, score in retrieved
            ]
        else:
            context = text[:14000]

        messages: list[dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    "You are a careful Legal AI Assistant. Answer strictly based on the "
                    "provided document excerpts. Cite the source and page number like "
                    "[Source | Page X] when available. If the answer is not in the document, "
                    "explicitly say so instead of guessing."
                ),
            }
        ]

        if chat_history:
            for turn in chat_history[-6:]:
                role = turn.get("role")
                content = turn.get("content")
                if role in ("user", "assistant") and content:
                    messages.append({"role": role, "content": content})

        user_prompt = f"""Document Excerpts:
{context}

Question: {question}"""
        messages.append({"role": "user", "content": user_prompt})

        response = get_groq_client().chat.completions.create(
            model=model,
            messages=messages,
            temperature=0.2,
            max_tokens=1000,
        )
        return response.choices[0].message.content, sources

    except Exception as e:
        return f"❌ Error finding answer: {e}", sources
