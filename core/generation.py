from collections.abc import Iterator

from openai import OpenAI

from core.config import get_settings
from core.schemas import SourceCitation

SYSTEM_PROMPT = (
    "You are FinDocMind, an enterprise BFSI regulatory and document intelligence assistant. "
    "Answer strictly using the provided context passages. "
    "Cite every factual claim inline using the format [DocName, Page X]. "
    "Report exact numbers, percentages, and thresholds verbatim as written in the context; "
    "do not extrapolate or invent figures, and do not provide personal financial advice. "
    "If the context does not contain sufficient evidence, respond exactly with: "
    "'I could not find sufficient evidence in the authorized BFSI documents to answer this.'"
)

NO_CONTEXT_MESSAGE = (
    "I could not find sufficient evidence in the authorized BFSI documents to answer this."
)


def _get_llm_client() -> tuple[OpenAI, str]:
    settings = get_settings()
    api_key = settings.llm_api_key or ("ollama" if settings.llm_provider == "ollama" else "")
    if not api_key:
        raise RuntimeError("LLM_API_KEY is not configured in .env.")
    client = OpenAI(api_key=api_key, base_url=settings.llm_base_url)
    return client, settings.llm_model


def build_context_block(sources: list[SourceCitation]) -> str:
    blocks = [
        f"[{idx}] Source: {src.doc_name} | Page: {src.page_num} | "
        f"Classification: {src.access_level.upper()}\n{src.excerpt}"
        for idx, src in enumerate(sources, start=1)
    ]
    return "\n\n---\n\n".join(blocks)


def _build_messages(question: str, sources: list[SourceCitation]) -> list[dict[str, str]]:
    context_block = build_context_block(sources)
    user_prompt = (
        f"Context Passages:\n{context_block}\n\n"
        f"Question: {question}\n\n"
        "Provide a clear, structured answer with inline [DocName, Page X] citations."
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]


def generate_answer(question: str, sources: list[SourceCitation]) -> tuple[str, str]:
    if not sources:
        return NO_CONTEXT_MESSAGE, get_settings().llm_model

    client, model = _get_llm_client()
    response = client.chat.completions.create(
        model=model,
        messages=_build_messages(question, sources),
        temperature=0.1,
    )
    content = response.choices[0].message.content or NO_CONTEXT_MESSAGE
    return content.strip(), model


def stream_answer(question: str, sources: list[SourceCitation]) -> Iterator[str]:
    if not sources:
        yield NO_CONTEXT_MESSAGE
        return

    client, model = _get_llm_client()
    stream = client.chat.completions.create(
        model=model,
        messages=_build_messages(question, sources),
        temperature=0.1,
        stream=True,
    )
    for event in stream:
        delta = event.choices[0].delta.content if event.choices else None
        if delta:
            yield delta