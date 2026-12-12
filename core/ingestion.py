import re
import uuid
from pathlib import Path

import pymupdf4llm
import tiktoken

from core.auth import allowed_roles_for_level
from core.schemas import Chunk, DocumentACL

_ENCODER = tiktoken.get_encoding("cl100k_base")


def clean_markdown(text: str) -> str:
    text = text.replace("\x00", "")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def count_tokens(text: str) -> int:
    return len(_ENCODER.encode(text))


def extract_pages_markdown(pdf_path: Path) -> list[tuple[int, str]]:
    raw_pages = pymupdf4llm.to_markdown(str(pdf_path), page_chunks=True)
    pages: list[tuple[int, str]] = []
    for idx, item in enumerate(raw_pages, start=1):
        meta = item.get("metadata", {}) if isinstance(item, dict) else {}
        page_num = int(meta.get("page", idx))
        raw_text = item.get("text", "") if isinstance(item, dict) else str(item)
        cleaned = clean_markdown(raw_text)
        if cleaned:
            pages.append((page_num, cleaned))
    return pages


def chunk_pages(
    pages: list[tuple[int, str]],
    doc_name: str,
    acl: DocumentACL,
    chunk_size: int = 400,
    chunk_overlap: int = 50,
) -> list[Chunk]:
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size.")

    roles = acl.allowed_roles or allowed_roles_for_level(acl.access_level)
    chunks: list[Chunk] = []
    chunk_index = 0
    step = chunk_size - chunk_overlap

    for page_num, text in pages:
        tokens = _ENCODER.encode(text)
        if not tokens:
            continue

        start = 0
        while start < len(tokens):
            end = min(start + chunk_size, len(tokens))
            slice_tokens = tokens[start:end]
            chunk_text = _ENCODER.decode(slice_tokens).strip()
            if chunk_text:
                chunks.append(
                    Chunk(
                        chunk_id=str(uuid.uuid4()),
                        text=chunk_text,
                        doc_name=doc_name,
                        page_num=page_num,
                        chunk_index=chunk_index,
                        token_count=len(slice_tokens),
                        doc_type=acl.doc_type,
                        department=acl.department,
                        access_level=acl.access_level,
                        allowed_roles=roles,
                    )
                )
                chunk_index += 1
            if end == len(tokens):
                break
            start += step

    return chunks


def ingest_pdf(
    pdf_path: str | Path,
    acl: DocumentACL,
    doc_name: str | None = None,
    chunk_size: int = 400,
    chunk_overlap: int = 50,
) -> tuple[list[Chunk], int]:
    path = Path(pdf_path)
    if not path.exists():
        raise FileNotFoundError(f"PDF file not found: {path}")

    pages = extract_pages_markdown(path)
    if not pages:
        raise ValueError(f"No readable text extracted from '{path.name}'.")

    resolved_name = doc_name or path.name
    chunks = chunk_pages(
        pages=pages,
        doc_name=resolved_name,
        acl=acl,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return chunks, len(pages)