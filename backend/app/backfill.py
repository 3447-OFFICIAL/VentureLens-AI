"""Add embeddings to text indexed before VOYAGE_API_KEY was set: python -m app.backfill"""

import asyncio
import sys

from sqlalchemy import or_, select

from .core.config import settings
from .core.database import SessionLocal, bind_tenant
from .engine import embeddings
from .models import Chunk, Tenant


async def backfill() -> int:
    total = 0
    async with SessionLocal() as db:
        tenants = (await db.execute(select(Tenant.id))).scalars().all()
    for tenant in tenants:
        async with SessionLocal() as db:
            await bind_tenant(db, tenant)
            missing = (await db.execute(select(Chunk).where(or_(
                Chunk.embedding_model.is_(None), Chunk.embedding_model != settings.EMBEDDING_MODEL)))).scalars().all()
            if missing:
                vectors = await embeddings.embed([c.text for c in missing], "document")
                for chunk, vector in zip(missing, vectors, strict=True):
                    chunk.embedding, chunk.embedding_model = vector, settings.EMBEDDING_MODEL
                await db.commit()
                total += len(missing)
    return total


if __name__ == "__main__":
    if not embeddings.enabled():
        sys.exit("Set VOYAGE_API_KEY first.")
    print(f"Embedded {asyncio.run(backfill())} passages.")
