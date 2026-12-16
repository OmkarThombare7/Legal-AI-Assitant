from config.groq_client import (
    DEFAULT_LANGUAGE,
    DEFAULT_MODEL,
    SUPPORTED_LANGUAGES,
    get_groq_client,
)
from utils.rag_engine import split_text_recursively

MAX_SINGLE_PASS_CHARS = 12000

_LANGUAGE_TEMPLATES = {
    "English": {
        "system_rule": "Respond strictly in clear, plain English.",
        "headings": (
            "- **Executive Overview** (2-3 sentences)\n"
            "- **Key Parties & Subject Matter**\n"
            "- **Important Clauses & Terms** (bullet points)\n"
            "- **Dates, Deadlines & Financial Terms** (if any)"
        ),
        "instruction": "Write the entire summary in clear, plain English.",
    },
    "Hindi": {
        "system_rule": (
            "You MUST write your entire response strictly in Hindi (हिन्दी, Devanagari script). "
            "Do NOT write the summary in English."
        ),
        "headings": (
            "- **मुख्य सारांश** (2-3 वाक्य)\n"
            "- **प्रमुख पक्ष और विषय** (कौन शामिल है और करार किस बारे में है)\n"
            "- **महत्वपूर्ण नियम और शर्तें** (बुलेट पॉइंट्स)\n"
            "- **तारीखें, समय-सीमा और वित्तीय शर्तें** (यदि कोई हों)"
        ),
        "instruction": (
            "पूरा सारांश सरल और स्पष्ट हिन्दी (Devanagari script) में लिखें। "
            "सभी शीर्षक और विवरण हिन्दी में होने चाहिए; केवल व्यक्तियों/कंपनियों के नाम, "
            "तारीखें, रकम और कानूनी धारा संख्याएँ सटीक रखें।"
        ),
    },
    "Marathi": {
        "system_rule": (
            "You MUST write your entire response strictly in Marathi (मराठी, Devanagari script). "
            "Do NOT write the summary in English. Note: Landlord = घरमालक / मालक, Tenant = भाडेकरू."
        ),
        "headings": (
            "- **मुख्य सारांश** (२-३ वाक्ये)\n"
            "- **प्रमुख पक्ष आणि विषय** (कोण सहभागी आहे आणि करार कशाबद्दल आहे)\n"
            "- **महत्त्वाच्या अटी व शर्ती** (बुलेट पॉइंट्स)\n"
            "- **तारखा, मुदत आणि आर्थिक अटी** (असल्यास)"
        ),
        "instruction": (
            "संपूर्ण सारांश सोप्या आणि स्पष्ट मराठीत (Devanagari script) लिहा. "
            "सर्व शीर्षके आणि मुद्दे मराठीतच असावेत; फक्त व्यक्ती/कंपन्यांची नावे, तारखा, "
            "रक्कम आणि कायदेशीर कलम क्रमांक अचूक ठेवा."
        ),
    },
}


def _normalize_language(language: str | None) -> str:
    if language and language in SUPPORTED_LANGUAGES:
        return language
    return DEFAULT_LANGUAGE


def _call_summary_llm(
    prompt: str,
    model: str,
    system_rule: str,
    max_tokens: int = 1200,
) -> str:
    response = get_groq_client().chat.completions.create(
        model=model,
        messages=[
            {
                "role": "system",
                "content": (
                    "You are a precise legal document analyst. "
                    "Only state facts present in the provided text. "
                    f"{system_rule}"
                ),
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=max_tokens,
    )
    return response.choices[0].message.content


def summarize_text(
    text: str,
    model: str = DEFAULT_MODEL,
    language: str = DEFAULT_LANGUAGE,
) -> str:
    """Summarize short or long legal documents in the requested language."""
    if not text or not text.strip():
        return "⚠️ No text provided."

    lang = _normalize_language(language)
    template = _LANGUAGE_TEMPLATES[lang]

    try:
        if len(text) <= MAX_SINGLE_PASS_CHARS:
            prompt = f"""Summarize this legal document using these Markdown sections:
{template['headings']}

Language requirement ({lang}): {template['instruction']}

Document:
{text}"""
            return _call_summary_llm(
                prompt,
                model=model,
                system_rule=template["system_rule"],
                max_tokens=1500,
            )

        # Map-reduce summarization for long documents
        chunks = split_text_recursively(text, chunk_size=10000, chunk_overlap=500)

        partial_summaries: list[str] = []
        for idx, chunk in enumerate(chunks, start=1):
            chunk_prompt = (
                f"Extract the key legal points, parties, obligations, dates, and risks "
                f"from section {idx} of {len(chunks)} as concise bullet points:\n\n{chunk}"
            )
            partial_summaries.append(
                _call_summary_llm(
                    chunk_prompt,
                    model=model,
                    system_rule="Extract concise factual bullet points.",
                    max_tokens=600,
                )
            )

        combined = "\n\n".join(
            f"### Section {i}\n{summary}"
            for i, summary in enumerate(partial_summaries, start=1)
        )
        reduce_prompt = f"""Combine these section summaries of a legal document into one cohesive, non-redundant final summary with:
{template['headings']}

Language requirement ({lang}): {template['instruction']}

Section Summaries:
{combined}"""
        return _call_summary_llm(
            reduce_prompt,
            model=model,
            system_rule=template["system_rule"],
            max_tokens=1600,
        )

    except Exception as e:
        return f"❌ Error generating summary: {e}"
