"""Pipeline, diligence checklist, investment committee and tasks."""

import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text

from ..core.database import engine
from ..deps import DB, Auth, Limit, Offset, Writer, apply_patch, check_refs, find
from ..engine.scoring import committee_decision
from ..models import DEAL_STAGES, MAX_AMOUNT, Company, Deal, DiligenceItem, Task, User, Vote, now

router = APIRouter()

Stage = Literal[DEAL_STAGES]
ItemStatus = Literal["Open", "In review", "Passed", "Flagged", "Waived"]
Severity = Literal["Low", "Medium", "High", "Critical"]
Priority = Literal["Low", "Medium", "High"]
TaskStatus = Literal["todo", "in_progress", "done"]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID


# Deals


class DealIn(BaseModel):
    company_id: uuid.UUID
    stage: Stage = "Lead"
    amount: float = Field(default=0, ge=0, le=MAX_AMOUNT, allow_inf_nan=False)


class DealPatch(BaseModel):
    stage: Stage | None = None
    amount: float | None = Field(default=None, ge=0, le=MAX_AMOUNT, allow_inf_nan=False)
    version: int


async def current_round(db, company_id: uuid.UUID) -> int:
    closed = await db.execute(select(Deal.id).where(Deal.company_id == company_id, Deal.stage == "Closed"))
    return len(closed.all())


async def decision_for(db, company_id: uuid.UUID, quorum: int, round_: int) -> str:
    votes = (await db.execute(
        select(Vote.vote).where(Vote.company_id == company_id, Vote.round == round_))).scalars().all()
    return committee_decision(list(votes), quorum)


def quorum_of(context) -> int:
    return (context.tenant.settings or {}).get("quorum", 3)


async def require_approval(db, context, company_id: uuid.UUID) -> None:
    """Call before closing a deal. Holds a lock on the company until the transaction ends."""
    # Otherwise two deals closing at once would both count the same round's votes. An advisory
    # lock, not a row lock, so it cannot deadlock with the audit chain. SQLite is development only.
    if engine.dialect.name == "postgresql":
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 2))"), {"key": str(company_id)})
    decision = await decision_for(db, company_id, quorum_of(context), await current_round(db, company_id))
    if decision not in ("Approved", "Conditional"):
        raise HTTPException(409, f"The investment committee has not approved this deal ({decision.lower()}).")


def deal_out(deal: Deal, company: str) -> dict:
    return {"id": str(deal.id), "company_id": str(deal.company_id), "company_name": company,
            "stage": deal.stage, "amount": deal.amount, "version": deal.version}


@router.get("/deals", tags=["deals"])
async def list_deals(context: Auth, db: DB, limit: Limit = 500, offset: Offset = 0):
    rows = await db.execute(select(Deal, Company.name).join(Company, Company.id == Deal.company_id)
                            .order_by(Deal.created_at.desc()).limit(limit).offset(offset))
    return [deal_out(d, name) for d, name in rows.all()]


@router.post("/deals", status_code=201, tags=["deals"])
async def create_deal(body: DealIn, context: Writer, db: DB):
    company = await find(db, Company, body.company_id)
    if body.stage == "Closed":
        await require_approval(db, context, company.id)
    deal = Deal(**body.model_dump())
    db.add(deal)
    await db.commit()
    return deal_out(deal, company.name)


@router.patch("/deals/{deal_id}", tags=["deals"])
async def update_deal(deal_id: uuid.UUID, body: DealPatch, context: Writer, db: DB):
    deal = await find(db, Deal, deal_id)
    if deal.stage == "Closed":
        raise HTTPException(409, "A closed deal is final. Add a new deal for a follow-on round.")
    if body.stage == "Closed":
        await require_approval(db, context, deal.company_id)
    apply_patch(deal, body, required=("stage", "amount"))
    await db.commit()
    return deal_out(deal, (await find(db, Company, deal.company_id)).name)


@router.delete("/deals/{deal_id}", status_code=204, tags=["deals"])
async def delete_deal(deal_id: uuid.UUID, context: Writer, db: DB):
    deal = await find(db, Deal, deal_id)
    if deal.stage == "Closed":
        raise HTTPException(409, "A closed deal is part of the record and cannot be removed.")
    deal.deleted_at = now()
    await db.commit()


# Diligence checklist

STANDARD_CHECKLIST = (
    ("Financial", "Financial statements and tax filings", "Critical"),
    ("Financial", "Revenue retention and cohort analysis", "High"),
    ("Legal", "IP assignment from all founders, employees and contractors", "Critical"),
    ("Legal", "Cap table, SAFEs and convertible notes reconciled", "High"),
    ("Technical", "Architecture, code quality and dependency licences", "High"),
    ("Security", "Security posture, incidents and data protection", "High"),
    ("Market", "Customer reference calls", "Medium"),
    ("Team", "Founder references and background checks", "High"),
)


class ItemIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    category: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=300)
    severity: Severity = "Medium"


class ItemPatch(BaseModel):
    status: ItemStatus | None = None
    severity: Severity | None = None
    assignee_id: uuid.UUID | None = None
    notes: str | None = Field(default=None, max_length=4000)
    version: int


class ItemOut(Out):
    company_id: uuid.UUID
    category: str
    title: str
    status: str
    severity: str
    assignee_id: uuid.UUID | None
    notes: str | None
    version: int


@router.get("/companies/{company_id}/diligence", response_model=list[ItemOut], tags=["diligence"])
async def list_items(company_id: uuid.UUID, context: Auth, db: DB):
    await find(db, Company, company_id)
    return (await db.execute(select(DiligenceItem).where(DiligenceItem.company_id == company_id)
                             .order_by(DiligenceItem.category, DiligenceItem.created_at))).scalars().all()


@router.post("/companies/{company_id}/diligence", response_model=ItemOut, status_code=201, tags=["diligence"])
async def create_item(company_id: uuid.UUID, body: ItemIn, context: Writer, db: DB):
    await find(db, Company, company_id)
    item = DiligenceItem(company_id=company_id, **body.model_dump())
    db.add(item)
    await db.commit()
    return item


@router.post("/companies/{company_id}/diligence/template", status_code=201, tags=["diligence"])
async def apply_template(company_id: uuid.UUID, context: Writer, db: DB):
    await find(db, Company, company_id)
    if engine.dialect.name == "postgresql":
        # Two clicks must not both see an empty list. Held until the commit.
        await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 3))"), {"key": str(company_id)})
    existing = set((await db.execute(
        select(DiligenceItem.title).where(DiligenceItem.company_id == company_id))).scalars())
    added = [DiligenceItem(company_id=company_id, category=c, title=t, severity=s)
             for c, t, s in STANDARD_CHECKLIST if t not in existing]
    db.add_all(added)
    await db.commit()
    return {"added": len(added)}


@router.patch("/diligence/{item_id}", response_model=ItemOut, tags=["diligence"])
async def update_item(item_id: uuid.UUID, body: ItemPatch, context: Writer, db: DB):
    item = await find(db, DiligenceItem, item_id)
    await check_refs(db, context, assignee_id=body.assignee_id)
    apply_patch(item, body, required=("status", "severity"))
    await db.commit()
    return item


@router.delete("/diligence/{item_id}", status_code=204, tags=["diligence"])
async def delete_item(item_id: uuid.UUID, context: Writer, db: DB):
    item = await find(db, DiligenceItem, item_id)
    item.deleted_at = now()
    await db.commit()


# Investment committee. A vote belongs to the signed-in person; no one can vote for a colleague.


class VoteIn(BaseModel):
    vote: Literal["YES", "NO", "CONDITIONAL", "ABSTAIN"]
    conviction: int = Field(ge=1, le=10)
    notes: str | None = Field(default=None, max_length=4000)


@router.get("/companies/{company_id}/ic", tags=["committee"])
async def committee(company_id: uuid.UUID, context: Auth, db: DB):
    await find(db, Company, company_id)
    round_ = await current_round(db, company_id)
    every = (await db.execute(select(Vote, User.full_name).join(User, User.id == Vote.user_id)
                              .where(Vote.company_id == company_id).order_by(Vote.created_at))).all()
    # With no follow-on under way, keep showing the votes that approved the last closed round.
    open_deal = (await db.execute(select(Deal.id).where(
        Deal.company_id == company_id, Deal.stage.not_in(["Closed", "Passed"])))).first()
    if round_ and not open_deal and not any(v.round == round_ for v, _ in every):
        round_ -= 1
    rows = [(v, name) for v, name in every if v.round == round_]
    cast = [v for v, _ in rows if v.vote != "ABSTAIN"]
    return {
        "decision": committee_decision([v.vote for v, _ in rows], quorum_of(context)),
        "quorum": quorum_of(context),
        "average_conviction": round(sum(v.conviction for v in cast) / len(cast), 1) if cast else None,
        "votes": [{"user_id": str(v.user_id), "name": name, "vote": v.vote, "conviction": v.conviction,
                   "notes": v.notes} for v, name in rows],
    }


@router.put("/companies/{company_id}/ic/vote", tags=["committee"])
async def cast_vote(company_id: uuid.UUID, body: VoteIn, context: Writer, db: DB):
    await find(db, Company, company_id)
    round_ = await current_round(db, company_id)
    vote = (await db.execute(select(Vote).where(
        Vote.company_id == company_id, Vote.user_id == context.user.id, Vote.round == round_))
    ).scalar_one_or_none()
    if vote is None:
        vote = Vote(company_id=company_id, user_id=context.user.id, round=round_)
        db.add(vote)
    for key, value in body.model_dump().items():
        setattr(vote, key, value)
    await db.commit()
    return {"decision": await decision_for(db, company_id, quorum_of(context), round_)}


# Tasks


class TaskIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=300)
    company_id: uuid.UUID | None = None
    priority: Priority = "Medium"
    status: TaskStatus = "todo"
    due: date | None = None
    assignee_id: uuid.UUID | None = None


class TaskPatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=300)
    priority: Priority | None = None
    status: TaskStatus | None = None
    due: date | None = None
    assignee_id: uuid.UUID | None = None
    version: int


class TaskOut(Out, TaskIn):
    # Stored rows are shown as they are, including any saved before trimming.
    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=False)

    version: int


@router.get("/tasks", response_model=list[TaskOut], tags=["tasks"])
async def list_tasks(context: Auth, db: DB, limit: Limit = 200, offset: Offset = 0):
    return (await db.execute(select(Task).order_by(Task.status == "done", Task.due.is_(None), Task.due, Task.created_at)
                             .limit(limit).offset(offset))).scalars().all()


@router.post("/tasks", response_model=TaskOut, status_code=201, tags=["tasks"])
async def create_task(body: TaskIn, context: Writer, db: DB):
    await check_refs(db, context, body.company_id, body.assignee_id)
    task = Task(**body.model_dump())
    db.add(task)
    await db.commit()
    return task


@router.patch("/tasks/{task_id}", response_model=TaskOut, tags=["tasks"])
async def update_task(task_id: uuid.UUID, body: TaskPatch, context: Writer, db: DB):
    task = await find(db, Task, task_id)
    await check_refs(db, context, assignee_id=body.assignee_id)
    apply_patch(task, body, required=("title", "priority", "status"))
    await db.commit()
    return task


@router.delete("/tasks/{task_id}", status_code=204, tags=["tasks"])
async def delete_task(task_id: uuid.UUID, context: Writer, db: DB):
    task = await find(db, Task, task_id)
    task.deleted_at = now()
    await db.commit()
