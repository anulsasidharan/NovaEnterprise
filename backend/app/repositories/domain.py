"""Read access to the structured enterprise records (customers, services, incidents, decisions...)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Customer,
    CustomerService,
    Decision,
    DecisionIncident,
    Document,
    Employee,
    Incident,
    IncidentCustomer,
    Project,
    Service,
    Team,
    Ticket,
)


async def list_customers(db: AsyncSession, search: str = "") -> list[Customer]:
    stmt = select(Customer)
    if search:
        stmt = stmt.where(func.lower(Customer.name).like(f"%{search.lower()}%"))
    return list((await db.execute(stmt.order_by(Customer.name))).scalars())


async def get_customer(db: AsyncSession, customer_id: str) -> Customer | None:
    return await db.get(Customer, customer_id)


async def customer_services(db: AsyncSession, customer_id: str) -> list[Service]:
    stmt = (
        select(Service)
        .join(CustomerService, CustomerService.service_id == Service.id)
        .where(CustomerService.customer_id == customer_id)
    )
    return list((await db.execute(stmt)).scalars())


async def customer_incidents(db: AsyncSession, customer_id: str) -> list[Incident]:
    stmt = (
        select(Incident)
        .join(IncidentCustomer, IncidentCustomer.incident_id == Incident.id)
        .where(IncidentCustomer.customer_id == customer_id)
        .order_by(Incident.started_at.desc())
    )
    return list((await db.execute(stmt)).scalars())


async def customer_tickets(db: AsyncSession, customer_id: str) -> list[Ticket]:
    stmt = select(Ticket).where(Ticket.customer_id == customer_id).order_by(Ticket.created_at.desc())
    return list((await db.execute(stmt)).scalars())


async def documents_mentioning(db: AsyncSession, name: str) -> list[Document]:
    like = f"%{name.lower()}%"
    stmt = select(Document).where(func.lower(Document.content).like(like)).order_by(Document.title)
    return list((await db.execute(stmt)).scalars())


async def list_services(db: AsyncSession) -> list[Service]:
    return list((await db.execute(select(Service).order_by(Service.name))).scalars())


async def get_service(db: AsyncSession, service_id: str) -> Service | None:
    svc = await db.get(Service, service_id)
    if svc:
        return svc
    res = await db.execute(select(Service).where(Service.slug == service_id))
    return res.scalar_one_or_none()


async def list_teams(db: AsyncSession) -> list[Team]:
    return list((await db.execute(select(Team).order_by(Team.name))).scalars())


async def list_employees(db: AsyncSession) -> list[Employee]:
    return list((await db.execute(select(Employee).order_by(Employee.name))).scalars())


async def list_projects(db: AsyncSession) -> list[Project]:
    return list((await db.execute(select(Project).order_by(Project.name))).scalars())


async def list_incidents(
    db: AsyncSession,
    severity: str | None = None,
    service_id: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> list[Incident]:
    stmt = select(Incident)
    if severity:
        stmt = stmt.where(Incident.severity == severity)
    if service_id:
        stmt = stmt.where(Incident.service_id == service_id)
    if date_from:
        stmt = stmt.where(Incident.started_at >= date_from)
    if date_to:
        stmt = stmt.where(Incident.started_at <= date_to)
    return list((await db.execute(stmt.order_by(Incident.started_at.desc()))).scalars())


async def get_incident(db: AsyncSession, incident_id: str) -> Incident | None:
    inc = await db.get(Incident, incident_id)
    if inc:
        return inc
    res = await db.execute(select(Incident).where(Incident.incident_number == incident_id.upper()))
    return res.scalar_one_or_none()


async def incident_customers(db: AsyncSession, incident_id: str) -> list[Customer]:
    stmt = (
        select(Customer)
        .join(IncidentCustomer, IncidentCustomer.customer_id == Customer.id)
        .where(IncidentCustomer.incident_id == incident_id)
    )
    return list((await db.execute(stmt)).scalars())


async def incident_decisions(db: AsyncSession, incident_id: str) -> list[Decision]:
    stmt = (
        select(Decision)
        .join(DecisionIncident, DecisionIncident.decision_id == Decision.id)
        .where(DecisionIncident.incident_id == incident_id)
    )
    return list((await db.execute(stmt)).scalars())


async def list_decisions(db: AsyncSession, status: str | None = None) -> list[Decision]:
    stmt = select(Decision)
    if status:
        stmt = stmt.where(Decision.status == status)
    return list((await db.execute(stmt.order_by(Decision.decision_number))).scalars())


async def get_decision(db: AsyncSession, decision_id: str) -> Decision | None:
    dec = await db.get(Decision, decision_id)
    if dec:
        return dec
    res = await db.execute(select(Decision).where(Decision.decision_number == decision_id.upper()))
    return res.scalar_one_or_none()


async def decision_incidents(db: AsyncSession, decision_id: str) -> list[Incident]:
    stmt = (
        select(Incident)
        .join(DecisionIncident, DecisionIncident.incident_id == Incident.id)
        .where(DecisionIncident.decision_id == decision_id)
    )
    return list((await db.execute(stmt)).scalars())


async def open_incident_count(db: AsyncSession) -> int:
    return (
        await db.execute(select(func.count()).select_from(Incident).where(Incident.status != "resolved"))
    ).scalar_one()


async def entity_dictionary(db: AsyncSession) -> dict[str, list[tuple[str, str]]]:
    """Known entity names by type - used by deterministic entity extraction and query analysis."""
    out: dict[str, list[tuple[str, str]]] = {}
    out["Customer"] = [(c.id, c.name) for c in await list_customers(db)]
    out["Service"] = [(s.id, s.name) for s in await list_services(db)]
    out["Team"] = [(t.id, t.name) for t in await list_teams(db)]
    out["Employee"] = [(e.id, e.name) for e in await list_employees(db)]
    out["Incident"] = [(i.id, i.incident_number) for i in await list_incidents(db)]
    out["Decision"] = [(d.id, d.decision_number) for d in await list_decisions(db)]
    out["Project"] = [(p.id, p.name) for p in await list_projects(db)]
    return out
