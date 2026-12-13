"""Loads sample_data/*.json into the database (idempotent), builds the graph and indexes documents."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

from sqlalchemy import func, select

from app.core.config import settings
from app.core.database import session_scope
from app.core.security import DEMO_USERS
from app.models import (
    Customer,
    CustomerService,
    Decision,
    DecisionIncident,
    Employee,
    Incident,
    IncidentCustomer,
    OrganizationalMemory,
    Profile,
    Project,
    Service,
    Team,
    Ticket,
)

logger = logging.getLogger(__name__)


def _load(name: str) -> list[dict]:
    path = Path(settings.sample_data_dir) / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


async def database_is_empty() -> bool:
    async with session_scope() as db:
        return (await db.execute(select(func.count()).select_from(Customer))).scalar_one() == 0


async def seed_database(force: bool = False) -> dict[str, int]:
    counts: dict[str, int] = {}
    async with session_scope() as db:
        existing = (await db.execute(select(func.count()).select_from(Customer))).scalar_one()
        if existing and not force:
            logger.info("database already seeded (%d customers)", existing)
            return {"skipped": existing}

        for user in DEMO_USERS.values():
            if await db.get(Profile, user.id) is None:
                db.add(
                    Profile(
                        id=user.id,
                        email=user.email,
                        full_name=user.full_name,
                        role=user.role,
                        department=user.department,
                    )
                )
        counts["profiles"] = len(DEMO_USERS)

        teams = _load("teams.json")
        for t in teams:
            if await db.get(Team, t["id"]) is None:
                db.add(Team(**t))
        counts["teams"] = len(teams)
        employees = _load("employees.json")
        for e in employees:
            if await db.get(Employee, e["id"]) is None:
                db.add(Employee(**e))
        counts["employees"] = len(employees)
        services = _load("services.json")
        for s in services:
            if await db.get(Service, s["id"]) is None:
                db.add(Service(**s))
        counts["services"] = len(services)
        await db.flush()

        customers = _load("customers.json")
        for c in customers:
            service_ids = c.pop("service_ids", [])
            if await db.get(Customer, c["id"]) is None:
                db.add(Customer(**{**c, "since": _dt(c.get("since"))}))
                for sid in service_ids:
                    db.add(CustomerService(customer_id=c["id"], service_id=sid))
        counts["customers"] = len(customers)
        await db.flush()

        incidents = _load("incidents.json")
        for i in incidents:
            impacted = i.pop("impacted_customer_ids", [])
            if await db.get(Incident, i["id"]) is None:
                db.add(
                    Incident(
                        **{**i, "started_at": _dt(i["started_at"]), "resolved_at": _dt(i.get("resolved_at"))}
                    )
                )
                for cid in impacted:
                    db.add(IncidentCustomer(incident_id=i["id"], customer_id=cid, impact_minutes=90))
        counts["incidents"] = len(incidents)
        await db.flush()

        decisions = _load("decisions.json")
        for d in decisions:
            incident_ids = d.pop("incident_ids", [])
            if await db.get(Decision, d["id"]) is None:
                db.add(Decision(**{**d, "decided_at": _dt(d.get("decided_at"))}))
                for iid in incident_ids:
                    db.add(DecisionIncident(decision_id=d["id"], incident_id=iid))
        counts["decisions"] = len(decisions)

        projects = _load("projects.json")
        for p in projects:
            if await db.get(Project, p["id"]) is None:
                db.add(
                    Project(
                        **{
                            **p,
                            "start_date": _dt(p.get("start_date")),
                            "target_date": _dt(p.get("target_date")),
                        }
                    )
                )
        counts["projects"] = len(projects)

        tickets = _load("tickets.json")
        for t in tickets:
            if await db.get(Ticket, t["id"]) is None:
                created = _dt(t.pop("created_at", None))
                row = Ticket(**t)
                if created:
                    row.created_at = created
                    row.updated_at = created
                db.add(row)
        counts["tickets"] = len(tickets)

        facts = _load("organizational_memory.json")
        existing_topics = {r.topic for r in (await db.execute(select(OrganizationalMemory))).scalars()}
        for f in facts:
            if f["topic"] not in existing_topics:
                db.add(OrganizationalMemory(**f))
        counts["organizational_memory"] = len(facts)
    logger.info("seeded demo data: %s", counts)
    return counts


async def bootstrap_demo_data() -> None:
    """Called from the FastAPI lifespan (and tests): create tables, seed, build graph, index documents."""
    from app.core.database import create_tables
    from rag.graph_seed import seed_graph
    from rag.ingest import ingest_documents

    await create_tables()
    if settings.demo_mode and settings.auto_seed:
        await seed_database()
        try:
            await seed_graph()
        except Exception:  # pragma: no cover - Neo4j unreachable: keep the API up, /health/ready reports it
            logger.exception("graph seeding failed (is Neo4j running?)")
        await ingest_documents()
