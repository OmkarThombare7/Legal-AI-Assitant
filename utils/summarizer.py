from langchain_text_splitters import RecursiveCharacterTextSplitter
from config.groq_client import DEFAULT_MODEL, client

MAX_SINGLE_PASS_CHARS = 12000


def _call_summary_llm(prompt: str, model: str, max_tokens: int = 1200) -> str:
    response = client.chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a precise legal document analyst. "
                    "Only state facts present in the provided text."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=max_tokens,
    )
    return response.choices[0].message.content


def summarize_text(text: str, model: str = DEFAULT_MODEL) -> str:
    """Summarize short or long legal documents (map-reduce when text exceeds threshold)."""
    if not text or not text.strip():
        return "⚠️ No text provided."

    try:
        if len(text) <= MAX_SINGLE_PASS_CHARS:
            prompt = f"""Summarize this legal document clearly using structured Markdown sections:
- **Executive Overview** (2-3 sentences)
- **Key Parties & Subject Matter**
- **Important Clauses & Terms** (bullet points)
- **Dates, Deadlines & Financial Terms** (if any)

Document:
{text}"""
            return _call_summary_llm(prompt, model=model, max_tokens=1200)

        # Map-reduce summarization for long documents
        splitter = RecursiveCharacterTextSplitter(chunk_size=10000, chunk_overlap=500)
        chunks = splitter.split_text(text)

        partial_summaries: list[str] = []
        for idx, chunk in enumerate(chunks, start=1):
            chunk_prompt = (
                f"Extract the key legal points, parties, obligations, dates, and risks "
                f"from section {idx} of {len(chunks)} as concise bullet points:\n\n{chunk}"
            )
            partial_summaries.append(_call_summary_llm(chunk_prompt, model=model, max_tokens=600))

        combined = "\n\n".join(
            f"### Section {i}\n{summary}"
            for i, summary in enumerate(partial_summaries, start=1)
        )
        reduce_prompt = f"""Combine these section summaries of a legal document into one cohesive, non-redundant final summary with:
- **Executive Overview**
- **Key Parties & Subject Matter**
- **Important Clauses & Terms**
- **Dates, Deadlines & Financial Terms**

Section Summaries:
{combined}"""
        return _call_summary_llm(reduce_prompt, model=model, max_tokens=1500)

    except Exception as e:
        return f"❌ Error generating summary: {e}"
