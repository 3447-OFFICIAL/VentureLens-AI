"""A small durable job queue in the database, so work survives restarts without another service."""

import asyncio
import hashlib
import logging
import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..core import storage
from ..core.config import settings
from ..core.database import SessionLocal, bind_tenant, engine
from ..models import Analysis, Chunk, Company, Document, Job, now
from . import embeddings
from .graph import PROMPT_VERSION, PROMPTS, build_graph
from .llm import get_llm
from .retrieval import chunk_text, extract_pages, search

logger = logging.getLogger("venturelens.jobs")

MAX_ATTEMPTS = 3
STALE_AFTER = timedelta(minutes=2)  # no heartbeat for this long: its process is gone
HEARTBEAT_SECONDS = 20
INDEX, ANALYSE = "index_document", "analyse_company"


class PermanentError(Exception):
    """Retrying cannot help. The message is shown to the user."""


class ModelUnavailable(Exception):
    """Worth retrying. The message is shown to the user if every attempt fails."""


def enqueue(db: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID, kind: str, payload: dict,
            dedupe_key: str | None = None) -> Job:
    job = Job(id=uuid.uuid4(), tenant_id=tenant_id, user_id=user_id, kind=kind, payload=payload,
              status="queued", attempts=0, dedupe_key=dedupe_key)
    db.add(job)
    return job


async def index_document(db: AsyncSession, job: Job) -> dict:
    document = (await db.execute(
        select(Document).where(Document.id == uuid.UUID(job.payload["document_id"]))
    )).scalar_one_or_none()
    if document is None:
        return {}
    def read():
        with storage.local_copy(document.path) as path:
            return extract_pages(path)

    pages = await asyncio.to_thread(read)
    pieces = [(page, piece) for page, content in pages for piece in chunk_text(content)]
    if not pieces:
        document.status, document.error = "failed", "No readable text found in this file."
    else:
        # A retry must not index the same text twice.
        existing = (await db.execute(select(Chunk.id).where(Chunk.document_id == document.id).limit(1))).first()
        if not existing:
            chunks = [Chunk(company_id=document.company_id, document_id=document.id, position=i,
                            page=page, text=piece) for i, (page, piece) in enumerate(pieces)]
            if embeddings.enabled():
                try:
                    vectors = await embeddings.embed([piece for _, piece in pieces], "document")
                    for chunk, vector in zip(chunks, vectors, strict=True):
                        chunk.embedding, chunk.embedding_model = vector, settings.EMBEDDING_MODEL
                except Exception:
                    # The file is still searchable by keyword; app.backfill adds vectors later.
                    logger.exception("Embedding failed for document %s", document.id)
            db.add_all(chunks)
        document.status, document.error = "indexed", None
    await db.commit()
    return {"chunks": len(pieces)}


async def analyse_company(db: AsyncSession, job: Job) -> dict:
    company = (await db.execute(
        select(Company).where(Company.id == uuid.UUID(job.payload["company_id"]))
    )).scalar_one_or_none()
    if company is None:
        raise PermanentError("The company no longer exists.")
    evidence = {key: await search(db, company.id, query, limit=6) for key, (query, _) in PROMPTS.items()}
    documents = (await db.execute(select(Document).where(
        Document.company_id == company.id, Document.status == "indexed"))).scalars().all()
    if not documents:
        raise PermanentError("Upload a readable document to the data room first.")
    await db.commit()  # release the connection while the model works
    llm = get_llm()
    state = await build_graph(evidence, llm).ainvoke({"company": company.name, "stage": company.stage})
    result = state["result"]
    asked = [f for f in result["findings"].values() if f["retrieved"]]
    if llm and asked and all(f["error"] for f in asked):
        # Saving this would look like a finished analysis of a company with no evidence.
        raise ModelUnavailable("The AI service could not complete the analysis. "
                               "Check the API key and the server logs, then run it again.")
    # Fingerprints of exactly what the model was shown, for later reconstruction.
    result["provenance"] = {
        "documents": [{"id": str(d.id), "filename": d.filename, "sha256": d.sha256} for d in documents],
        "passages": sorted({(c["chunk_id"], hashlib.sha256(c["text"].encode()).hexdigest())
                            for found in evidence.values() for c in found}),
        "usage": dict(llm.usage) if llm else {},
    }
    analysis = Analysis(
        company_id=company.id, created_by=job.user_id, score=result["score"], coverage=result["coverage"],
        model=llm.model if llm else None, prompt_version=PROMPT_VERSION, memo=result.pop("memo"), result=result,
    )
    db.add(analysis)
    await db.commit()
    return {"analysis_id": str(analysis.id)}


HANDLERS = {INDEX: index_document, ANALYSE: analyse_company}


async def _claim() -> Job | None:
    abandoned: list[Job] = []
    async with SessionLocal() as db:
        stale = (Job.status == "running", Job.locked_at < now() - STALE_AFTER)
        # A job that takes its process down never reaches the error handler, so count it here.
        dead = select(Job).where(*stale, Job.attempts >= MAX_ATTEMPTS)
        if engine.dialect.name == "postgresql":
            dead = dead.with_for_update(skip_locked=True)
        for lost in (await db.execute(dead)).scalars():
            lost.status, lost.locked_at = "failed", None
            lost.error = "This stopped the server several times. Check the server logs."
            abandoned.append(lost)
        await db.execute(update(Job).where(*stale, Job.attempts < MAX_ATTEMPTS).values(status="queued"))
        statement = (select(Job).where(Job.status == "queued", Job.run_after <= now())
                     .order_by(Job.created_at).limit(1))
        if engine.dialect.name == "postgresql":
            statement = statement.with_for_update(skip_locked=True)
        job = (await db.execute(statement)).scalar_one_or_none()
        if job:
            job.status, job.attempts, job.locked_at = "running", job.attempts + 1, now()
        await db.commit()
    for lost in abandoned:
        if lost.kind == INDEX:
            await _mark_document_failed(lost)
    return job


async def _finish(job_id: uuid.UUID, **values) -> None:
    async with SessionLocal() as db:
        await db.execute(update(Job).where(Job.id == job_id).values(locked_at=None, **values))
        await db.commit()


async def _mark_document_failed(job: Job) -> None:
    async with SessionLocal() as db:
        await bind_tenant(db, job.tenant_id, job.user_id)
        document = (await db.execute(
            select(Document).where(Document.id == uuid.UUID(job.payload["document_id"]))
        )).scalar_one_or_none()
        if document:
            document.status, document.error = "failed", "Indexing failed. Delete it and upload again."
            await db.commit()


async def _heartbeat(job_id: uuid.UUID) -> None:
    """Keep a long job marked as alive, so another API copy does not take it over and run it twice."""
    while True:
        await asyncio.sleep(HEARTBEAT_SECONDS)
        try:
            async with SessionLocal() as db:
                await db.execute(update(Job).where(Job.id == job_id, Job.status == "running").values(locked_at=now()))
                await db.commit()
        except Exception:
            logger.exception("Heartbeat for job %s failed", job_id)


async def run_next() -> bool:
    job = await _claim()
    if job is None:
        return False
    heartbeat = asyncio.create_task(_heartbeat(job.id))
    try:
        await _run(job)
    finally:
        heartbeat.cancel()
    return True


async def _run(job: Job) -> None:
    try:
        async with SessionLocal() as db:
            await bind_tenant(db, job.tenant_id, job.user_id)
            result = await HANDLERS[job.kind](db, job)
        await _finish(job.id, status="done", error=None, payload=job.payload | result)
    except PermanentError as error:
        await _finish(job.id, status="failed", error=str(error))
    except Exception as error:
        logger.exception("Job %s (%s) failed on attempt %s", job.id, job.kind, job.attempts)
        if job.attempts < MAX_ATTEMPTS:
            await _finish(job.id, status="queued", run_after=now() + timedelta(seconds=10 * 2 ** job.attempts))
        else:
            message = "This failed several times. Check the server logs."
            if isinstance(error, ModelUnavailable):
                message = str(error)
            await _finish(job.id, status="failed", error=message)
            if job.kind == INDEX:
                await _mark_document_failed(job)


async def run_pending() -> None:
    while await run_next():
        pass


async def worker(poll_seconds: float = 1.0) -> None:
    while True:
        try:
            if not await run_next():
                await asyncio.sleep(poll_seconds)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Worker loop error")
            await asyncio.sleep(5)


def start_workers(poll_seconds: float = 1.0) -> list[asyncio.Task]:
    """Several, so one slow analysis does not hold up every firm's uploads."""
    # SQLite has no row locks, so two workers there could take the same job.
    count = settings.WORKER_CONCURRENCY if engine.dialect.name == "postgresql" else 1
    return [asyncio.create_task(worker(poll_seconds)) for _ in range(max(count, 1))]
