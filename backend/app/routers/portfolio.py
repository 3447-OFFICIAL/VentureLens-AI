"""Point-in-time company metrics, cash flows, fund performance and the dashboard."""

import secrets
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..core.database import bind_tenant
from ..core.links import digest
from ..core.security import client_ip, limiter
from ..deps import DB, Admin, Auth, Writer, find
from ..engine.analytics import concentration, performance
from ..models import (
    EARLIEST_DATE,
    MAX_AMOUNT,
    CashFlow,
    Company,
    Deal,
    DiligenceItem,
    Metric,
    ReportLink,
    Task,
    Tenant,
    now,
)

router = APIRouter(tags=["portfolio"])

MetricName = Literal["arr", "monthly_burn", "cash", "gross_margin", "headcount"]
MIN_RUNWAY_MONTHS = 9
REPORT_LINK_DAYS = 30


class MetricIn(BaseModel):
    name: MetricName
    value: float = Field(ge=0, le=MAX_AMOUNT, allow_inf_nan=False)
    as_of: date = Field(ge=EARLIEST_DATE)


class CashFlowIn(BaseModel):
    kind: Literal["investment", "distribution", "valuation"]
    amount: float = Field(ge=0, le=MAX_AMOUNT, allow_inf_nan=False)
    on_date: date = Field(ge=EARLIEST_DATE)
    reference: str | None = Field(default=None, max_length=80)


async def metrics_as_known(db, known_at: datetime | None, company_id: uuid.UUID | None = None) -> list:
    """For each company, metric and date: the newest value the firm had recorded at known_at."""
    # Columns only: building a model object per row dominated the dashboard's time.
    statement = select(Metric.company_id, Metric.name, Metric.as_of, Metric.value, Metric.created_at,
                       Metric.source).order_by(Metric.created_at)
    if company_id:
        statement = statement.where(Metric.company_id == company_id)
    if known_at:
        if known_at.tzinfo:
            known_at = known_at.astimezone(UTC)
        statement = statement.where(Metric.created_at <= known_at)
    latest = {(m.company_id, m.name, m.as_of): m for m in (await db.execute(statement)).all()}
    return sorted(latest.values(), key=lambda m: (m.as_of, m.name))


def current_values(metrics: list) -> dict[uuid.UUID, dict[str, float]]:
    values: dict = {}
    for metric in sorted(metrics, key=lambda m: m.as_of):
        values.setdefault(metric.company_id, {})[metric.name] = metric.value
    return values


def runway_months(values: dict) -> float | None:
    burn, cash = values.get("monthly_burn"), values.get("cash")
    return round(cash / burn, 1) if burn and cash is not None else None


def check_as_of(as_of: date) -> None:
    """A future figure would stay "latest" and hide every real one. A day's grace covers time zones."""
    if as_of > date.today() + timedelta(days=1):
        raise HTTPException(422, "The date is in the future")


def check_value(name: str, value: float) -> None:
    if not 0 <= value <= MAX_AMOUNT:
        raise HTTPException(422, "Values must be positive numbers, at most one trillion")
    if name == "gross_margin" and value > 100:
        raise HTTPException(422, "Gross margin is a percentage, at most 100")


@router.get("/companies/{company_id}/metrics")
async def company_metrics(company_id: uuid.UUID, context: Auth, db: DB, known_at: datetime | None = None):
    await find(db, Company, company_id)
    metrics = await metrics_as_known(db, known_at, company_id)
    values = current_values(metrics).get(company_id, {})
    return {
        "history": [{"name": m.name, "value": m.value, "as_of": m.as_of, "recorded_at": m.created_at,
                     "source": m.source}
                    for m in metrics],
        "latest": values, "runway_months": runway_months(values),
    }


@router.post("/companies/{company_id}/metrics", status_code=201)
async def record_metric(company_id: uuid.UUID, body: MetricIn, context: Writer, db: DB):
    await find(db, Company, company_id)
    check_as_of(body.as_of)
    check_value(body.name, body.value)
    db.add(Metric(company_id=company_id, **body.model_dump()))
    await db.commit()
    return body


class LinkIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)


class ReportIn(LinkIn):
    as_of: date = Field(ge=EARLIEST_DATE)
    values: dict[MetricName, float] = Field(min_length=1)


async def _revoke_links(db, company_id: uuid.UUID) -> None:
    links = (await db.execute(select(ReportLink).where(
        ReportLink.company_id == company_id, ReportLink.revoked_at.is_(None)))).scalars()
    for link in links:
        link.revoked_at = now()


@router.post("/companies/{company_id}/report-link", status_code=201)
async def create_report_link(company_id: uuid.UUID, context: Writer, db: DB):
    """One live link per company; a new one replaces the old."""
    await find(db, Company, company_id)
    await _revoke_links(db, company_id)
    token = secrets.token_urlsafe(32)
    expires = now() + timedelta(days=REPORT_LINK_DAYS)
    db.add(ReportLink(tenant_id=context.tenant.id, company_id=company_id, token_hash=digest(token),
                      expires_at=expires))
    await db.commit()
    return {"path": f"/report#token={token}", "expires_at": expires}


@router.delete("/companies/{company_id}/report-link", status_code=204)
async def revoke_report_link(company_id: uuid.UUID, context: Writer, db: DB):
    await find(db, Company, company_id)
    await _revoke_links(db, company_id)
    await db.commit()


async def _open_link(request: Request, db, token: str) -> tuple[ReportLink, Company, Tenant]:
    """The public side. It reveals only the two names, and accepts numbers."""
    await limiter.check(f"report:{client_ip(request)}", 60, 3600)
    link = (await db.execute(select(ReportLink).where(ReportLink.token_hash == digest(token)))).scalar_one_or_none()
    expires = link and (link.expires_at if link.expires_at.tzinfo else link.expires_at.replace(tzinfo=UTC))
    company = None
    if link and not link.revoked_at and expires > now():
        await bind_tenant(db, link.tenant_id)
        company = (await db.execute(select(Company).where(Company.id == link.company_id))).scalar_one_or_none()
    if not company:
        raise HTTPException(400, "This link is no longer valid. Ask your investor for a new one.")
    tenant = (await db.execute(select(Tenant).where(Tenant.id == link.tenant_id))).scalar_one()
    return link, company, tenant


@router.post("/report/describe")
async def describe_report(body: LinkIn, request: Request, db: DB):
    _, company, tenant = await _open_link(request, db, body.token)
    return {"company": company.name, "firm": tenant.name}


@router.post("/report", status_code=204)
async def submit_report(body: ReportIn, request: Request, db: DB):
    _, company, _ = await _open_link(request, db, body.token)
    check_as_of(body.as_of)
    for name, value in body.values.items():
        check_value(name, value)
    db.add_all(Metric(company_id=company.id, name=name, value=value, as_of=body.as_of, source="company")
               for name, value in body.values.items())
    await db.commit()


@router.get("/companies/{company_id}/cashflows")
async def company_cash_flows(company_id: uuid.UUID, context: Auth, db: DB):
    await find(db, Company, company_id)
    rows = (await db.execute(select(CashFlow).where(CashFlow.company_id == company_id)
                             .order_by(CashFlow.on_date))).scalars().all()
    return {
        "flows": [{"id": str(f.id), "kind": f.kind, "amount": f.amount, "on_date": f.on_date,
                   "reference": f.reference} for f in rows],
        "performance": performance(rows, date.today()),
    }


@router.post("/companies/{company_id}/cashflows", status_code=201)
async def record_cash_flow(company_id: uuid.UUID, body: CashFlowIn, context: Admin, db: DB):
    await find(db, Company, company_id)
    if body.on_date > date.today():
        raise HTTPException(422, "The date cannot be in the future")
    flow = CashFlow(company_id=company_id, **body.model_dump())
    db.add(flow)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "A cash flow with that reference is already booked") from None
    return {"id": str(flow.id)}


@router.delete("/companies/{company_id}/cashflows/{flow_id}", status_code=204)
async def remove_cash_flow(company_id: uuid.UUID, flow_id: uuid.UUID, context: Admin, db: DB):
    """Take a wrong entry out of the books. The audit log keeps what it was."""
    flow = await find(db, CashFlow, flow_id)
    if flow.company_id != company_id:
        raise HTTPException(404, "CashFlow not found")
    flow.deleted_at, flow.reference = now(), None  # the reference can be booked again
    await db.commit()


@router.get("/portfolio")
async def portfolio(context: Auth, db: DB, known_at: datetime | None = None):
    companies = {c.id: c for c in (await db.execute(select(Company))).scalars()}
    flows = (await db.execute(select(CashFlow))).scalars().all()
    values = current_values(await metrics_as_known(db, known_at))
    by_company: dict = {}
    for flow in flows:
        by_company.setdefault(flow.company_id, []).append(flow)
    rows, sectors = [], {}
    for company_id, company_flows in by_company.items():
        company = companies.get(company_id)
        if not company:
            continue
        stats = performance(company_flows, date.today())
        latest = values.get(company_id, {})
        rows.append({"company_id": str(company_id), "name": company.name, "sector": company.sector,
                     "arr": latest.get("arr"), "runway_months": runway_months(latest), **stats})
        sector = company.sector or "Unclassified"
        sectors[sector] = sectors.get(sector, 0) + stats["invested"]
    held = [f for f in flows if f.company_id in companies]
    return {
        "fund": performance(held, date.today()),
        "companies": sorted(rows, key=lambda r: -r["invested"]),
        "sectors": concentration(sectors),
    }


@router.get("/dashboard")
async def dashboard(context: Auth, db: DB):
    stages = (await db.execute(
        select(Deal.stage, func.count(Deal.id), func.coalesce(func.sum(Deal.amount), 0)).group_by(Deal.stage))).all()
    companies = dict((await db.execute(select(Company.id, Company.name))).all())
    alerts = []
    for company_id, latest in current_values(await metrics_as_known(db, None)).items():
        months = runway_months(latest)
        if months is not None and months < MIN_RUNWAY_MONTHS and company_id in companies:
            alerts.append({"kind": "runway", "company_id": str(company_id),
                           "message": f"{companies[company_id]} has {months} months of runway"})
    flagged = await db.execute(select(DiligenceItem).where(
        DiligenceItem.status == "Flagged", DiligenceItem.severity.in_(["High", "Critical"])))
    for item in flagged.scalars():
        alerts.append({"kind": "diligence", "company_id": str(item.company_id),
                       "message": f"{companies.get(item.company_id, 'A company')}: {item.title}"})
    overdue = await db.execute(select(Task).where(Task.status != "done", Task.due < date.today()))
    for task in overdue.scalars():
        alerts.append({"kind": "task", "company_id": str(task.company_id) if task.company_id else None,
                       "message": f"Overdue: {task.title}"})
    return {
        "companies": len(companies),
        "stages": [{"stage": s, "count": c, "amount": a} for s, c, a in stages],
        "alerts": alerts,
    }
