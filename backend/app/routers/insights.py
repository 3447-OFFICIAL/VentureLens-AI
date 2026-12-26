"""Views across every company: diligence queue, committee queue and analytics."""

import csv
import io
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Query, Response
from sqlalchemy import case, func, or_, select

from ..deps import DB, Auth, Limit, Offset
from ..engine.scoring import committee_decision
from ..models import Analysis, Company, Deal, DiligenceItem, Vote
from .companies import safe_cell
from .portfolio import current_values, metrics_as_known, runway_months
from .workflow import ItemStatus, current_round, quorum_of

router = APIRouter()

OPEN_STATUSES = ("Open", "In review", "Flagged")
DECIDING_STAGES = ("IC", "Term Sheet")


@router.get("/diligence", tags=["diligence"])
async def diligence_queue(context: Auth, db: DB, q: str = Query("", max_length=200),
                          status: ItemStatus | None = None, limit: Limit = 50, offset: Offset = 0):
    """Checklist items of all companies, most severe first. Without a status: the unfinished ones."""
    severity = case({"Critical": 0, "High": 1, "Medium": 2, "Low": 3}, value=DiligenceItem.severity, else_=4)
    statement = (select(DiligenceItem, Company.name).join(Company, Company.id == DiligenceItem.company_id)
                 .where(DiligenceItem.status == status if status else DiligenceItem.status.in_(OPEN_STATUSES))
                 .order_by(severity, DiligenceItem.created_at, DiligenceItem.id).limit(limit).offset(offset))
    if q:
        statement = statement.where(or_(func.lower(DiligenceItem.title).contains(q.lower(), autoescape=True),
                                        func.lower(Company.name).contains(q.lower(), autoescape=True)))
    return [{"id": str(i.id), "company_id": str(i.company_id), "company_name": name, "category": i.category,
             "title": i.title, "status": i.status, "severity": i.severity}
            for i, name in (await db.execute(statement)).all()]


@router.get("/committee", tags=["committee"])
async def committee_queue(context: Auth, db: DB):
    """Companies with a deal waiting on the committee, and where each vote stands."""
    rows = (await db.execute(
        select(Company.id, Company.name, Deal.stage, Deal.amount).join(Deal, Deal.company_id == Company.id)
        .where(Deal.stage.in_(DECIDING_STAGES)).order_by(Company.name))).all()
    quorum = quorum_of(context)
    queue = []
    for company_id, name, stage, amount in rows:
        round_ = await current_round(db, company_id)
        votes = (await db.execute(select(Vote.user_id, Vote.vote).where(
            Vote.company_id == company_id, Vote.round == round_))).all()
        queue.append({
            "company_id": str(company_id), "company_name": name, "stage": stage, "amount": amount,
            "quorum": quorum, "votes": sum(1 for _, vote in votes if vote != "ABSTAIN"),
            "decision": committee_decision([vote for _, vote in votes], quorum),
            "my_vote": next((vote for user_id, vote in votes if user_id == context.user.id), None),
        })
    return queue


async def company_rows(db, known_at: datetime | None) -> list[dict]:
    """One row per company: latest figures and score as the firm knew them at known_at."""
    if known_at and known_at.tzinfo:
        known_at = known_at.astimezone(UTC)
    values = current_values(await metrics_as_known(db, known_at))
    analyses = select(Analysis.company_id, Analysis.score, Analysis.coverage, Analysis.created_at)
    if known_at:
        analyses = analyses.where(Analysis.created_at <= known_at)
    latest = {a.company_id: a for a in (await db.execute(analyses.order_by(Analysis.created_at))).all()}
    # Deals keep no history, so the stage is always today's.
    stages: dict[uuid.UUID, list[str]] = {}
    for company_id, stage in (await db.execute(select(Deal.company_id, Deal.stage).order_by(Deal.created_at))).all():
        stages.setdefault(company_id, []).append(stage)
    rows = []
    for company in (await db.execute(select(Company).order_by(Company.name))).scalars():
        figures = values.get(company.id, {})
        analysis = latest.get(company.id)
        rows.append({
            "company_id": str(company.id), "name": company.name, "sector": company.sector or "Unclassified",
            "deal_stage": stages.get(company.id, [None])[-1], "deal_stages": stages.get(company.id, []),
            "arr": figures.get("arr"),
            "monthly_burn": figures.get("monthly_burn"), "cash": figures.get("cash"),
            "runway_months": runway_months(figures),
            "score": analysis.score if analysis else None, "coverage": analysis.coverage if analysis else None,
        })
    return rows


@router.get("/analytics", tags=["analytics"])
async def analytics(context: Auth, db: DB, known_at: datetime | None = None):
    return await company_rows(db, known_at)


EXPORT = ("name", "sector", "deal_stage", "score", "coverage", "arr", "monthly_burn", "cash", "runway_months")


@router.get("/analytics/export.csv", tags=["analytics"])
async def export_analytics(context: Auth, db: DB, known_at: datetime | None = None,
                           sector: str | None = Query(None, max_length=80)):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(EXPORT)
    for row in await company_rows(db, known_at):
        if not sector or row["sector"] == sector:
            writer.writerow([safe_cell(v) if isinstance(v, str) else v for v in (row[c] for c in EXPORT)])
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="analytics.csv"'})
