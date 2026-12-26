"""Sessions with firm isolation and a tamper-evident audit trail.

A session sees tenant rows only after bind_tenant(). Without it, queries return nothing and
writes fail. On Postgres, row-level security (see the Alembic migration) enforces the same rule.
"""

import hashlib
import json
import uuid

from sqlalchemy import event, false, inspect, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session, with_loader_criteria

from ..models import AccessToken, ApiToken, AuditLog, Chunk, Membership, Tenant, Tenanted, User, now
from .config import settings

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

SET_TENANT = text("SELECT set_config('app.tenant_id', :tenant, true)")
CHAIN_LOCK = text("SELECT pg_advisory_xact_lock(hashtextextended(:tenant, 0))")
GENESIS = "0" * 64
UNAUDITED_FIELDS = {"version", "memo", "result", "password_hash", "totp_secret", "totp_last_step",
                    "recovery_codes", "token_hash", "secret", "embedding", "embedding_model", "last_used_at",
                    "sso_subject"}


class TenantViolation(Exception):
    pass


def entry_hash(entry: AuditLog) -> str:
    body = json.dumps(
        [entry.prev_hash, str(entry.tenant_id), entry.seq, entry.at, str(entry.actor_id), entry.action,
         entry.resource, str(entry.resource_id), entry.changes],
        sort_keys=True, separators=(",", ":"),
    )
    return hashlib.sha256(body.encode()).hexdigest()


@event.listens_for(Session, "do_orm_execute")
def _scope_queries(state):
    if state.is_column_load or state.is_relationship_load:
        return
    if not (state.is_select or state.is_update or state.is_delete):
        return
    tenant = state.session.info.get("tenant_id")
    if tenant is None:
        criteria = with_loader_criteria(Tenanted, lambda cls: false(), include_aliases=True)
    else:
        criteria = with_loader_criteria(
            Tenanted,
            lambda cls: (cls.tenant_id == tenant) & cls.deleted_at.is_(None),
            include_aliases=True,
        )
    state.statement = state.statement.options(criteria)


def _changes(obj, action: str) -> dict:
    changed = {}
    if action == "delete" and isinstance(obj, Membership):
        return {"user_id": str(obj.user_id), "role": obj.role}
    if action == "update" and isinstance(obj, Membership):
        changed["user_id"] = str(obj.user_id)  # whose role it was
    for attribute in inspect(obj).mapper.column_attrs:
        key = attribute.key
        if key in UNAUDITED_FIELDS or key in ("id", "tenant_id", "created_at"):
            continue
        history = inspect(obj).attrs[key].history
        if action == "create":
            value = getattr(obj, key)
            if value is not None:
                changed[key] = str(value)[:200]
        elif history.has_changes():
            before = history.deleted[0] if history.deleted else None
            after = history.added[0] if history.added else None
            changed[key] = [None if before is None else str(before)[:200], None if after is None else str(after)[:200]]
    return changed


@event.listens_for(Session, "before_flush")
def _guard_and_audit(session, flush_context, instances):
    tenant = session.info.get("tenant_id")
    actor = session.info.get("user_id")
    touched = [("create", o) for o in session.new]
    touched += [("update", o) for o in session.dirty if session.is_modified(o)]
    touched += [("delete", o) for o in session.deleted]
    pending = []
    for action, obj in touched:
        if isinstance(obj, Tenanted):
            if obj.tenant_id is None:
                obj.tenant_id = tenant
            if tenant is None or obj.tenant_id != tenant:
                raise TenantViolation(f"{type(obj).__name__} does not belong to the current firm")
        elif isinstance(obj, (Membership, Tenant, AccessToken, ApiToken)):
            # Unbound sessions (sign-up, seeding) create these before any firm context exists.
            if tenant is None:
                continue
            if (obj.id if isinstance(obj, Tenant) else obj.tenant_id) != tenant:
                raise TenantViolation(f"{type(obj).__name__} does not belong to the current firm")
        elif not isinstance(obj, User) or tenant is None:
            continue
        # Chunks are derived from documents, which are already audited.
        if isinstance(obj, (AuditLog, Chunk)):
            continue
        if obj.id is None:
            obj.id = uuid.uuid4()
        if action == "update" and getattr(obj, "deleted_at", None) is not None:
            action = "delete"
        changes = _changes(obj, action)
        # Recording that a token was used is not a change anyone made.
        if isinstance(obj, ApiToken) and action == "update" and not changes:
            continue
        pending.append((action, obj, changes))
    if not pending:
        return
    if session.get_bind().dialect.name == "postgresql":
        session.execute(CHAIN_LOCK, {"tenant": str(tenant)})  # one writer extends the chain at a time
    with session.no_autoflush:
        last = session.execute(
            select(AuditLog.seq, AuditLog.hash).order_by(AuditLog.seq.desc()).limit(1)
        ).first()
    seq, previous = (last.seq, last.hash) if last else (0, GENESIS)
    for action, obj, changes in pending:
        seq += 1
        entry = AuditLog(
            tenant_id=tenant, seq=seq, at=now().isoformat(), actor_id=actor, action=action,
            resource=obj.__tablename__, resource_id=obj.id, changes=changes, prev_hash=previous,
        )
        entry.hash = previous = entry_hash(entry)
        session.add(entry)


@event.listens_for(Session, "after_begin")
def _set_rls_tenant(session, transaction, connection):
    tenant = session.info.get("tenant_id")
    if tenant and connection.dialect.name == "postgresql":
        connection.execute(SET_TENANT, {"tenant": str(tenant)})


async def bind_tenant(db: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID | None = None) -> None:
    db.info["tenant_id"] = tenant_id
    db.info["user_id"] = user_id
    # Covers the transaction that is already open; after_begin covers later ones.
    if db.bind.dialect.name == "postgresql" and db.in_transaction():
        await db.execute(SET_TENANT, {"tenant": str(tenant_id)})


async def get_db():
    async with SessionLocal() as session:
        yield session
