"""Data room text extraction and keyword search (BM25).

Anthropic has no embeddings API, and keyword search needs no second vendor or key. Chunks live in
the database, so one backup and one isolation rule cover them.
"""

import logging
import math
import re
import uuid
from collections import Counter

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Chunk, Document

logger = logging.getLogger("venturelens.retrieval")

ALLOWED_EXTENSIONS = (".pdf", ".txt", ".md", ".csv")
STOPWORDS = frozenset(
    "a an and are as at be been by for from has have in is it its of on or that the their this to was "
    "were what which who will with how does do our we they".split()
)


def extract_pages(path: str) -> list[tuple[int | None, str]]:
    """(page number, text) pairs. Unreadable files give an empty list."""
    try:
        if path.lower().endswith(".pdf"):
            pages = [(n, (p.extract_text() or "").strip()) for n, p in enumerate(PdfReader(path).pages, 1)]
            return [(n, t) for n, t in pages if t]
        with open(path, "rb") as handle:
            raw = handle.read()
        if b"\x00" in raw:
            return []
        content = raw.decode("utf-8").strip()
        return [(None, content)] if content else []
    except Exception as error:
        logger.warning("Could not extract text from %s: %s", path, error)
        return []


def chunk_text(content: str, size: int = 700, overlap: int = 100) -> list[str]:
    """Overlapping slices that break on whitespace, so quotes are not cut mid-word."""
    chunks, start = [], 0
    while start < len(content):
        end = min(start + size, len(content))
        if end < len(content):
            space = content.rfind(" ", start + size // 2, end)
            if space > 0:
                end = space
        piece = content[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(content):
            break
        start = max(end - overlap, start + 1)
    return chunks


def tokens(content: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", content.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in STOPWORDS]


def bm25(query: str, texts: list[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    documents = [Counter(tokens(t)) for t in texts]
    lengths = [sum(d.values()) for d in documents]
    average = sum(lengths) / len(lengths) if lengths else 0
    scores = [0.0] * len(texts)
    for term in set(tokens(query)):
        containing = sum(1 for d in documents if term in d)
        if not containing:
            continue
        idf = math.log(1 + (len(documents) - containing + 0.5) / (containing + 0.5))
        for i, document in enumerate(documents):
            count = document[term]
            if count:
                scores[i] += idf * count * (k1 + 1) / (count + k1 * (1 - b + b * lengths[i] / average))
    return scores


async def search(db: AsyncSession, company_id: uuid.UUID | None, query: str, limit: int = 5) -> list[dict]:
    statement = select(Chunk, Document.filename, Document.source_type).join(Document, Chunk.document_id == Document.id)
    if company_id:
        statement = statement.where(Chunk.company_id == company_id)
    rows = (await db.execute(statement)).all()
    scores = bm25(query, [chunk.text for chunk, _, _ in rows])
    results = [
        {"chunk_id": str(chunk.id), "document_id": str(chunk.document_id), "company_id": str(chunk.company_id),
         "filename": filename, "source_type": source_type, "page": chunk.page, "text": chunk.text,
         "score": round(value, 3)}
        for (chunk, filename, source_type), value in zip(rows, scores, strict=True) if value > 0
    ]
    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:limit]
