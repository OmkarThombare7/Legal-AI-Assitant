from config.groq_client import DEFAULT_MODEL, get_groq_client

ANALYSIS_PROMPTS = {
    "entities": """Extract the key legal metadata from this document in clean Markdown bullets:
- **Parties & Roles** (who is involved)
- **Effective / Execution Dates & Duration**
- **Governing Law & Jurisdiction**
- **Monetary Amounts, Fees & Penalties**
If an item is not mentioned, state "Not specified".""",
    "risks": """Review this legal document for potential risks, red flags, or one-sided clauses.
Group your findings under:
- **High-Attention Clauses** (e.g., unlimited liability, unilateral termination, broad indemnification, auto-renewal, non-compete)
- **Ambiguities or Missing Protections**
- **Practical Questions to Clarify Before Signing**
Cite the relevant section/page if visible.""",
    "obligations": """Extract a clear checklist of **Obligations, Deliverables, and Deadlines** from this document:
- Group by party if applicable
- Highlight notice periods, renewal windows, payment schedules, and compliance duties.""",
}


def analyze_legal_aspect(text: str, aspect: str, model: str = DEFAULT_MODEL) -> str:
    """Run targeted legal extraction (entities, risks, obligations) on document text."""
    if not text or not text.strip():
        return "⚠️ No document text available."

    instruction = ANALYSIS_PROMPTS.get(aspect)
    if not instruction:
        return f"❌ Unknown analysis type: {aspect}"

    excerpt = text[:18000]
    truncation_note = (
        "\n\n*(Note: Document exceeded 18,000 characters; analysis covers the first portion.)*"
        if len(text) > 18000
        else ""
    )

    try:
        response = get_groq_client().chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a legal document review assistant. Provide objective, "
                        "document-grounded observations. Do not fabricate clauses."
                    ),
                },
                {
                    "role": "user",
                    "content": f"{instruction}\n\nDocument:\n{excerpt}",
                },
            ],
            temperature=0.2,
            max_tokens=1200,
        )
        return response.choices[0].message.content + truncation_note
    except Exception as e:
        return f"❌ Error during legal analysis: {e}"


def compare_contracts(
    text_a: str,
    name_a: str,
    text_b: str,
    name_b: str,
    model: str = DEFAULT_MODEL,
) -> str:
    """Compare two legal documents and highlight substantive differences and risk shifts."""
    if not text_a.strip() or not text_b.strip():
        return "⚠️ Both documents must contain readable text to compare."

    excerpt_a = text_a[:9000]
    excerpt_b = text_b[:9000]

    prompt = f"""Compare Document A and Document B from a legal review perspective. Provide:
1. **High-Level Summary of Changes**
2. **Added or Expanded Clauses in Document B**
3. **Removed or Narrowed Clauses from Document A**
4. **Risk & Liability Shift** (who benefits from the changes)

--- Document A ({name_a}) ---
{excerpt_a}

--- Document B ({name_b}) ---
{excerpt_b}"""

    try:
        response = get_groq_client().chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a precise contract comparison assistant. "
                        "Focus on material legal differences (rights, obligations, liability, dates, payment, termination)."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
            max_tokens=1500,
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"❌ Error comparing documents: {e}"
