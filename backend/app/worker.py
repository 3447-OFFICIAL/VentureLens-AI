import asyncio
import logging

from celery import Celery
from pypdf import PdfReader

from .core.config import settings
from .core.qdrant import upsert_document_chunks

logger = logging.getLogger(__name__)

# Initialize Celery app
celery_app = Celery(
    "venturelens_worker",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_always_eager=True,
)

def chunk_text(text: str, chunk_size: int = 600, overlap: int = 60) -> list[str]:
    """
    Chunks raw text into semantic slices with overlap.
    """
    if not text:
        return []
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start += chunk_size - overlap
    return chunks

def extract_pages(file_path: str) -> list[tuple[int | None, str]]:
    """Return (page number, text) pairs. Unreadable files give an empty list."""
    try:
        if file_path.lower().endswith(".pdf"):
            pages = [(n, (p.extract_text() or "").strip()) for n, p in enumerate(PdfReader(file_path).pages, 1)]
            return [(n, text) for n, text in pages if text]
        with open(file_path, "rb") as f:
            raw = f.read()
        if b"\x00" in raw:  # binary formats other than PDF are not supported
            return []
        text = raw.decode("utf-8").strip()
        return [(None, text)] if text else []
    except Exception as e:
        logger.warning(f"Could not extract text from {file_path}: {e}")
        return []


@celery_app.task(name="process_document")
def process_document(document_id: str, tenant_id: str, company_id: str, file_path: str, filename: str):
    """
    Background task to parse a document, chunk it page by page, generate embeddings,
    and index them into Qdrant under the tenant's isolated namespace.
    """
    logger.info(f"Processing document {filename} ({document_id}) for tenant {tenant_id} and company {company_id}")

    chunks, pages = [], []
    for page, text in extract_pages(file_path):
        for chunk in chunk_text(text):
            chunks.append(chunk)
            pages.append(page)
    if not chunks:
        return {"status": "Failed", "doc_id": document_id, "chunks_indexed": 0}

    # Run async embedding and Qdrant upsert inside worker loop
    loop = asyncio.new_event_loop()
    try:
        count = loop.run_until_complete(
            upsert_document_chunks(
                tenant_id=tenant_id,
                company_id=company_id,
                doc_id=document_id,
                filename=filename,
                chunks=chunks,
                pages=pages,
            )
        )
        logger.info(f"Indexed {count} chunks for document {document_id}")
    finally:
        loop.close()

    return {"status": "Indexed", "doc_id": document_id, "chunks_indexed": count}
