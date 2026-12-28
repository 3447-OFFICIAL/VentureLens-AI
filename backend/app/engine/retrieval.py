"""Data room text extraction and keyword search (BM25).

Anthropic has no embeddings API, and keyword search needs no second vendor or key. Chunks live in
the database, so one backup and one isolation rule cover them.
"""

import asyncio
import logging
import math
import re
import shutil
import uuid
import zipfile
from collections import Counter

import pypdfium2
import pytesseract
from docx import Document as WordDocument
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..models import Chunk, Document
from . import embeddings

logger = logging.getLogger("venturelens.retrieval")

ALLOWED_EXTENSIONS = (".pdf", ".txt", ".md", ".csv", ".docx", ".xlsx")
MAX_UNPACKED_BYTES = 150 * 1024 * 1024  # .docx and .xlsx are zip files
MAX_OCR_PAGES = 100
MAX_ROWS = 20_000
STOPWORDS = frozenset(
    "a an and are as at be been by for from has have in is it its of on or that the their this to was "
    "were what which who will with how does do our we they".split()
)


def ocr_available() -> bool:
    return shutil.which("tesseract") is not None


def _ocr(path: str, numbers: list[int]) -> dict[int, str]:
    if not numbers or not ocr_available():
        return {}
    found = {}
    document = pypdfium2.PdfDocument(path)
    try:
        for number in numbers[:MAX_OCR_PAGES]:
            image = document[number - 1].render(scale=200 / 72).to_pil()
            found[number] = pytesseract.image_to_string(image, timeout=60).strip()
    finally:
        document.close()
    return found


def _pdf(path: str) -> list[tuple[int | None, str]]:
    pages = {n: (p.extract_text() or "").strip() for n, p in enumerate(PdfReader(path).pages, 1)}
    # A page with no text layer is usually a scan.
    pages |= _ocr(path, [n for n, content in pages.items() if not content])
    return [(n, content) for n, content in sorted(pages.items()) if content]


def _check_unpacked_size(path: str) -> None:
    with zipfile.ZipFile(path) as archive:
        if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED_BYTES:
            raise ValueError("The file unpacks to too much data")


def _docx(path: str) -> str:
    _check_unpacked_size(path)
    document = WordDocument(path)
    lines = [p.text for p in document.paragraphs]
    lines += [" | ".join(cell.text for cell in row.cells) for table in document.tables for row in table.rows]
    return "\n".join(line for line in lines if line.strip())


def _xlsx(path: str) -> str:
    _check_unpacked_size(path)
    book = load_workbook(path, read_only=True, data_only=True)  # data_only: saved values, not formulas
    lines, rows = [], 0
    try:
        for sheet in book.worksheets:
            lines.append(f"Sheet: {sheet.title}")
            for row in sheet.iter_rows(values_only=True):
                cells = [str(value) for value in row if value is not None]
                if cells:
                    lines.append(" | ".join(cells))
                    rows += 1
                if rows >= MAX_ROWS:
                    return "\n".join(lines)
    finally:
        book.close()
    return "\n".join(lines) if rows else ""


def extract_pages(path: str) -> list[tuple[int | None, str]]:
    """(page number, text) pairs. Unreadable files give an empty list."""
    name = path.lower()
    try:
        if name.endswith(".pdf"):
            return _pdf(path)
        if name.endswith(".docx"):
            content = _docx(path)
        elif name.endswith(".xlsx"):
            content = _xlsx(path)
        else:
            with open(path, "rb") as handle:
                raw = handle.read()
            if b"\x00" in raw:
                return []
            content = raw.decode("utf-8").strip()
        return [(None, content.strip())] if content.strip() else []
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
    # Columns only: building a model object for every passage stalled other requests.
    columns = [Chunk.id, Chunk.document_id, Chunk.company_id, Chunk.page, Chunk.text,
               Document.filename, Document.source_type]
    if embeddings.enabled():
        columns += [Chunk.embedding, Chunk.embedding_model]  # large, and only used for meaning
    statement = select(*columns).join(Document, Chunk.document_id == Document.id)
    if company_id:
        statement = statement.where(Chunk.company_id == company_id)
    rows = (await db.execute(statement)).all()
    # Scoring is pure Python over every passage, so keep it off the event loop.
    scores = await asyncio.to_thread(bm25, query, [row.text for row in rows])
    by_words = sorted((i for i, value in enumerate(scores) if value > 0), key=lambda i: -scores[i])
    ranked = {i: scores[i] for i in by_words}
    similar = await _by_meaning(query, rows)
    if similar:
        # Reciprocal rank fusion: a passage ranked well by either method comes through.
        ranked = {}
        for order in (by_words, similar):
            for rank, i in enumerate(order):
                ranked[i] = ranked.get(i, 0.0) + 1 / (60 + rank)
    results = []
    for i, value in sorted(ranked.items(), key=lambda item: -item[1])[:limit]:
        row = rows[i]
        results.append({
            "chunk_id": str(row.id), "document_id": str(row.document_id), "company_id": str(row.company_id),
            "filename": row.filename, "source_type": row.source_type, "page": row.page, "text": row.text,
            "score": round(value, 4)})
    return results


async def _by_meaning(query: str, chunks: list, top: int = 20) -> list[int]:
    """Indexes of the closest passages, or nothing when embeddings are unavailable."""
    if not embeddings.enabled():
        return []
    usable = [(i, c) for i, c in enumerate(chunks) if c.embedding and c.embedding_model == settings.EMBEDDING_MODEL]
    if not usable:
        return []
    try:
        vector = (await embeddings.embed([query], "query"))[0]
    except Exception:
        logger.exception("Query embedding failed; using keyword search")
        return []
    closeness = await asyncio.to_thread(lambda: {i: embeddings.cosine(vector, c.embedding) for i, c in usable})
    return sorted(closeness, key=lambda i: -closeness[i])[:top]
