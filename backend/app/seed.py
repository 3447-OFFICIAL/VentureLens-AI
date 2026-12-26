"""Optional demo firm (SEED_DEMO=true). Every company here is fictional."""

import hashlib
import os
import uuid
from datetime import date, timedelta

from sqlalchemy import select

from .core.config import settings
from .core.database import SessionLocal, bind_tenant
from .core.security import hash_password
from .engine.jobs import INDEX, enqueue
from .models import CashFlow, Company, Deal, Document, Membership, Metric, Task, Tenant, User

DEMO_EMAIL = "demo@venturelens.example.com"

DATA_ROOM = """Northwind Robotics, Seed round data room (fictional demo document).

Team. The two founders previously led warehouse automation engineering for six years. The company
has nine employees and no open departures. The chief technology officer holds most of the system
knowledge, which is a key person risk until the second platform engineer joins.

Market. Warehouse operators in North America spend heavily on manual picking. Management estimates
a serviceable market of 4 billion dollars growing about 12 percent a year.

Traction. Annual recurring revenue reached 840,000 dollars with 11 paying customers. Net revenue
retention over the last twelve months was 117 percent. The largest customer is 34 percent of revenue.

Financials. Gross margin is 58 percent. Monthly burn is 145,000 dollars and cash is 1.1 million
dollars. Management plans to raise 2 million dollars to reach 24 months of runway.

Competition. Two large incumbents sell fixed automation that takes months to install. Northwind
installs in nine days, which customers cite as the main reason for choosing it.

Legal. All founders and employees have signed IP assignment agreements. One former contractor has
not signed, and counsel is following up. There is no pending litigation.
"""


async def seed_demo() -> None:
    async with SessionLocal() as db:
        if (await db.execute(select(User.id).where(User.email == DEMO_EMAIL))).first():
            return
        tenant = Tenant(name="Demo Ventures", settings={
            "sectors": ["Robotics", "Fintech"], "stages": ["Pre-Seed", "Seed"],
            "min_check": 250000, "max_check": 1500000, "quorum": 1})
        user = User(email=DEMO_EMAIL, full_name="Demo Partner",
                    password_hash=await hash_password(settings.DEMO_PASSWORD))
        db.add_all([tenant, user])
        await db.flush()
        db.add(Membership(user_id=user.id, tenant_id=tenant.id, role="owner"))
        await db.commit()
        await bind_tenant(db, tenant.id, user.id)

        companies = [
            Company(name="Northwind Robotics", sector="Robotics", stage="Seed",
                    description="Mobile picking robots for mid-size warehouses."),
            Company(name="Ledgerline", sector="Fintech", stage="Series A",
                    description="Reconciliation software for marketplaces."),
            Company(name="Fernway Health", sector="Health", stage="Pre-Seed",
                    description="Scheduling for community clinics."),
        ]
        db.add_all(companies)
        await db.flush()
        robot, ledger, fern = companies
        today = date.today()
        db.add_all([
            Deal(company_id=robot.id, stage="Diligence", amount=750000),
            Deal(company_id=ledger.id, stage="Screen", amount=1200000),
            Deal(company_id=fern.id, stage="Lead", amount=250000),
            CashFlow(company_id=ledger.id, kind="investment", amount=500000, on_date=today - timedelta(days=540)),
            CashFlow(company_id=ledger.id, kind="valuation", amount=900000, on_date=today - timedelta(days=30)),
            Metric(company_id=ledger.id, name="arr", value=2100000, as_of=today - timedelta(days=30)),
            Metric(company_id=ledger.id, name="cash", value=1400000, as_of=today - timedelta(days=30)),
            Metric(company_id=ledger.id, name="monthly_burn", value=200000, as_of=today - timedelta(days=30)),
            Task(company_id=robot.id, title="Call two customer references", priority="High",
                 due=today + timedelta(days=5), assignee_id=user.id),
        ])

        folder = os.path.join(settings.STORAGE_DIR, str(tenant.id))
        os.makedirs(folder, exist_ok=True)
        document_id = uuid.uuid4()
        path = os.path.join(folder, f"{document_id}.txt")
        with open(path, "w", encoding="utf-8") as handle:  # noqa: ASYNC230 (one-off at startup)
            handle.write(DATA_ROOM)
        db.add(Document(id=document_id, company_id=robot.id, filename="northwind-data-room.txt", path=path,
                        sha256=hashlib.sha256(DATA_ROOM.encode()).hexdigest(), size=len(DATA_ROOM)))
        enqueue(db, tenant.id, user.id, INDEX, {"document_id": str(document_id)})
        await db.commit()
