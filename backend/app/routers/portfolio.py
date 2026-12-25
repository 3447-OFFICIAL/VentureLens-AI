"""Point-in-time company metrics, cash flows, fund performance and the dashboard."""

import uuid
from datetime import UTC, date, datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..deps import DB, Admin, Auth, Writer, find
from ..engine.analytics import concentration, performance
from ..models import CashFlow, Company, Deal, DiligenceItem, Metric, Task

router = APIRouter(tags=["portfolio"])

MetricName = Literal["arr", "monthly_burn", "cash", "gross_margin", "headcount"]
MIN_RUNWAY_MONTHS = 9


class MetricIn(BaseModel):
    name: MetricName
    value: float = Field(ge=0)
    as_of: date


class CashFlowIn(BaseModel):
    kind: Literal["investment", "distribution", "valuation"]
    amount: float = Field(ge=0)
    on_date: date
    reference: str | None = Field(default=None, max_length=80)


async def metrics_as_known(db, known_at: datetime | None, company_id: uuid.UUID | None = None) -> list[Metric]:
    """For each company, metric and date: the newest value the firm had recorded at known_at."""
    statement = select(Metric).order_by(Metric.created_at)
    if company_id:
        statement = statement.where(Metric.company_id == company_id)
    if known_at:
        if known_at.tzinfo:
            known_at = known_at.astimezone(UTC)
        statement = statement.where(Metric.created_at <= known_at)
    latest = {(m.company_id, m.name, m.as_of): m for m in (await db.execute(statement)).scalars()}
    return sorted(latest.values(), key=lambda m: (m.as_of, m.name))


def current_values(metrics: list[Metric]) -> dict[uuid.UUID, dict[str, float]]:
    values: dict = {}
    for metric in sorted(metrics, key=lambda m: m.as_of):
        values.setdefault(metric.company_id, {})[metric.name] = metric.value
    return values


def runway_months(values: dict) -> float | None:
    burn, cash = values.get("monthly_burn"), values.get("cash")
    return round(cash / burn, 1) if burn and cash is not None else None


@router.get("/companies/{company_id}/metrics")
async def company_metrics(company_id: uuid.UUID, context: Auth, db: DB, known_at: datetime | None = None):
    await find(db, Company, company_id)
    metrics = await metrics_as_known(db, known_at, company_id)
    values = current_values(metrics).get(company_id, {})
    return {
        "history": [{"name": m.name, "value": m.value, "as_of": m.as_of, "recorded_at": m.created_at}
                    for m in metrics],
        "latest": values, "runway_months": runway_months(values),
    }


@router.post("/companies/{company_id}/metrics", status_code=201)
async def record_metric(company_id: uuid.UUID, body: MetricIn, context: Writer, db: DB):
    await find(db, Company, company_id)
    db.add(Metric(company_id=company_id, **body.model_dump()))
    await db.commit()
    return body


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
