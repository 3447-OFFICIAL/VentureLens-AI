import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

# Ceilings on typed figures, so one slip cannot break totals or returns arithmetic.
MAX_AMOUNT = 1e12
EARLIEST_DATE = date(1970, 1, 1)
ROLES = ("viewer", "member", "admin", "owner")
DEAL_STAGES = ("Lead", "Screen", "Diligence", "IC", "Term Sheet", "Closed", "Passed")
SOURCE_TYPES = ("company", "third_party", "registry")


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Row:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Tenanted(Row):
    """Every query on these is filtered to the current firm (see core/database.py)."""

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tenants.id"), index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class Versioned:
    """Optimistic locking: a write based on a stale copy fails instead of overwriting."""

    version: Mapped[int] = mapped_column(Integer, default=1)

    @declared_attr.directive
    def __mapper_args__(cls):
        return {"version_id_col": cls.version}


class Tenant(Row, Base):
    __tablename__ = "tenants"
    name: Mapped[str] = mapped_column(String(120))
    settings: Mapped[dict] = mapped_column(JSON, default=dict)  # fund thesis and IC quorum


class User(Row, Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("sso_subject", name="uq_users_sso_subject"),)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(80))  # "!" until an invite is accepted
    totp_secret: Mapped[str | None] = mapped_column(String(64))
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    totp_last_step: Mapped[int] = mapped_column(Integer, default=0)
    recovery_codes: Mapped[list] = mapped_column(JSON, default=list)  # SHA-256 hashes
    session_version: Mapped[int] = mapped_column(Integer, default=0)  # raising it signs everyone out
    sso_subject: Mapped[str | None] = mapped_column(String(300))  # "issuer|sub" once linked


class Membership(Row, Base):
    # Not Tenanted: login has to read it before the firm is known.
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "tenant_id"),)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tenants.id"), index=True)
    role: Mapped[str] = mapped_column(String(10), default="member")


class AccessToken(Row, Base):
    """One-time invite or password reset link. Not Tenanted: it is used before sign-in."""

    __tablename__ = "access_tokens"
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tenants.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # invite, reset
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ApiToken(Row, Base):
    """For other programs. Not Tenanted: it is how the firm is identified."""

    __tablename__ = "api_tokens"
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tenants.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(80))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReportLink(Row, Base):
    """Lets a portfolio company send numbers without an account. Not Tenanted: it identifies the firm."""

    __tablename__ = "report_links"
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tenants.id"), index=True)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RateHit(Row, Base):
    """One attempt counted by the rate limiter, shared by every API copy."""

    __tablename__ = "rate_hits"
    key: Mapped[str] = mapped_column(String(400), index=True)
    at: Mapped[float] = mapped_column(Float)


class Job(Row, Base):
    # Not Tenanted: the worker picks jobs across firms, then binds to the job's firm.
    __tablename__ = "jobs"
    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("tenants.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(30))
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(10), default="queued", index=True)  # queued, running, done, failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(String(300))
    # Set for work that must not be queued twice while one is still unfinished.
    dedupe_key: Mapped[str | None] = mapped_column(String(80))


ACTIVE_JOB = text("status IN ('queued', 'running')")
Index("uq_jobs_active", Job.tenant_id, Job.dedupe_key, unique=True,
      postgresql_where=ACTIVE_JOB, sqlite_where=ACTIVE_JOB)


class Company(Tenanted, Base):
    __tablename__ = "companies"
    name: Mapped[str] = mapped_column(String(160))
    website: Mapped[str | None] = mapped_column(String(300))
    sector: Mapped[str | None] = mapped_column(String(80))
    stage: Mapped[str] = mapped_column(String(40), default="Seed")
    description: Mapped[str | None] = mapped_column(Text)


# One live company per name in a firm, however many requests arrive at once.
Index("uq_companies_tenant_name", Company.tenant_id, func.lower(Company.name), unique=True,
      postgresql_where=text("deleted_at IS NULL"), sqlite_where=text("deleted_at IS NULL"))


class Deal(Versioned, Tenanted, Base):
    __tablename__ = "deals"
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id"), index=True)
    stage: Mapped[str] = mapped_column(String(20), default="Lead")
    amount: Mapped[float] = mapped_column(Float, default=0.0)


class Document(Tenanted, Base):
    __tablename__ = "documents"
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    path: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64))
    source_type: Mapped[str] = mapped_column(String(20), default="company")
    status: Mapped[str] = mapped_column(String(20), default="processing")  # processing, indexed, failed
    error: Mapped[str | None] = mapped_column(String(300))
    size: Mapped[int] = mapped_column(Integer, default=0)


# The same file once per data room, even when two uploads arrive together.
Index("uq_documents_company_sha256", Document.company_id, Document.sha256, unique=True,
      postgresql_where=text("deleted_at IS NULL"), sqlite_where=text("deleted_at IS NULL"))


class Chunk(Tenanted, Base):
    __tablename__ = "chunks"
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id"), index=True)
    document_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("documents.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    page: Mapped[int | None] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list | None] = mapped_column(JSON)
    embedding_model: Mapped[str | None] = mapped_column(String(60))


class Integration(Tenanted, Base):
    """A CRM connection. The token is encrypted (core/vault.py)."""

    __tablename__ = "integrations"
    __table_args__ = (UniqueConstraint("tenant_id", "provider"),)
    provider: Mapped[str] = mapped_column(String(20))
    secret: Mapped[str] = mapped_column(Text)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Analysis(Tenanted, Base):
    """One run of the diligence engine. Never edited, so past decisions can be reconstructed."""

    __tablename__ = "analyses"
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id"), index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"))
    score: Mapped[float | None] = mapped_column(Float)
    coverage: Mapped[float] = mapped_column(Float, default=0.0)
    model: Mapped[str | None] = mapped_column(String(60))  # null: no model was used
    prompt_version: Mapped[str] = mapped_column(String(20))
    memo: Mapped[str] = mapped_column(Text)
    result: Mapped[dict] = mapped_column(JSON)


class DiligenceItem(Versioned, Tenanted, Base):
    __tablename__ = "diligence_items"
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id"), index=True)
    category: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="Open")
    severity: Mapped[str] = mapped_column(String(10), default="Medium")
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    notes: Mapped[str | None] = mapped_column(Text)


class Vote(Tenanted, Base):
    __tablename__ = "ic_votes"
    __table_args__ = (UniqueConstraint("company_id", "user_id", "round"),)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id"))
    round: Mapped[int] = mapped_column(Integer)  # closed deals before this one: each round votes afresh
    vote: Mapped[str] = mapped_column(String(12))
    conviction: Mapped[int] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)


class Metric(Tenanted, Base):
    """Point-in-time: a correction is a new row, and created_at records when the firm learned it."""

    __tablename__ = "metrics"
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id"), index=True)
    name: Mapped[str] = mapped_column(String(30))
    value: Mapped[float] = mapped_column(Float)
    as_of: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(10), default="firm")  # "company": sent through a report link


class CashFlow(Tenanted, Base):
    __tablename__ = "cash_flows"
    __table_args__ = (UniqueConstraint("tenant_id", "reference"),)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("companies.id"), index=True)
    kind: Mapped[str] = mapped_column(String(15))  # investment, distribution, valuation
    amount: Mapped[float] = mapped_column(Float)
    on_date: Mapped[date] = mapped_column(Date)
    reference: Mapped[str | None] = mapped_column(String(80))  # caller's id; stops double booking


class Task(Versioned, Tenanted, Base):
    __tablename__ = "tasks"
    company_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("companies.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    priority: Mapped[str] = mapped_column(String(10), default="Medium")
    status: Mapped[str] = mapped_column(String(15), default="todo")
    due: Mapped[date | None] = mapped_column(Date)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))


class AuditLog(Tenanted, Base):
    """Hash-chained per firm: editing or removing an entry breaks every hash after it."""

    __tablename__ = "audit_logs"
    __table_args__ = (UniqueConstraint("tenant_id", "seq"),)
    seq: Mapped[int] = mapped_column(Integer)
    at: Mapped[str] = mapped_column(String(40))  # stored as text so the hashed value never changes
    actor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(10))
    resource: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    changes: Mapped[dict] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))
