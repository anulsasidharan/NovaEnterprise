"""Browse endpoints for the structured enterprise records."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user
from app.models import Service as ServiceModel
from app.models import Team as TeamModel
from app.repositories import documents as doc_repo
from app.repositories import domain as repo
from app.schemas import (
    Customer,
    CustomerDetail,
    Decision,
    DecisionDetail,
    Document,
    Incident,
    IncidentDetail,
    Project,
    Service,
    Team,
    Ticket,
)

router = APIRouter(tags=["domain"])


@router.get("/customers", response_model=list[Customer])
async def customers(
    search: str = "", db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)
):
    return await repo.list_customers(db, search)


@router.get("/customers/{customer_id}", response_model=CustomerDetail)
async def customer(
    customer_id: str, db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)
):
    row = await repo.get_customer(db, customer_id)
    if row is None:
        raise HTTPException(404, "customer not found")
    return CustomerDetail(
        **Customer.model_validate(row).model_dump(),
        services=[Service.model_validate(s) for s in await repo.customer_services(db, row.id)],
        incidents=[Incident.model_validate(i) for i in await repo.customer_incidents(db, row.id)],
        tickets=[Ticket.model_validate(t) for t in await repo.customer_tickets(db, row.id)],
        documents=[Document.model_validate(d) for d in await repo.documents_mentioning(db, row.name)],
    )


@router.get("/incidents", response_model=list[Incident])
async def incidents(
    severity: str | None = None,
    service_id: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    db: AsyncSession = Depends(get_db),
    _: CurrentUser = Depends(get_current_user),
):
    return await repo.list_incidents(db, severity, service_id, date_from, date_to)


@router.get("/incidents/{incident_id}", response_model=IncidentDetail)
async def incident(
    incident_id: str, db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)
):
    row = await repo.get_incident(db, incident_id)
    if row is None:
        raise HTTPException(404, "incident not found")
    service = await db.get(ServiceModel, row.service_id)
    team = await db.get(TeamModel, service.owning_team_id) if service and service.owning_team_id else None
    return IncidentDetail(
        **Incident.model_validate(row).model_dump(),
        service=Service.model_validate(service) if service else None,
        impacted_customers=[Customer.model_validate(c) for c in await repo.incident_customers(db, row.id)],
        decisions=[Decision.model_validate(d) for d in await repo.incident_decisions(db, row.id)],
        owning_team=Team.model_validate(team) if team else None,
    )


@router.get("/decisions", response_model=list[Decision])
async def decisions(
    status: str | None = None, db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)
):
    return await repo.list_decisions(db, status)


@router.get("/decisions/{decision_id}", response_model=DecisionDetail)
async def decision(
    decision_id: str, db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)
):
    row = await repo.get_decision(db, decision_id)
    if row is None:
        raise HTTPException(404, "decision not found")
    services = [await db.get(ServiceModel, sid) for sid in row.service_ids or []]
    document = await doc_repo.get_document(db, row.document_slug) if row.document_slug else None
    return DecisionDetail(
        **Decision.model_validate(row).model_dump(),
        incidents=[Incident.model_validate(i) for i in await repo.decision_incidents(db, row.id)],
        services=[Service.model_validate(s) for s in services if s],
        document=Document.model_validate(document) if document else None,
    )


@router.get("/services", response_model=list[Service])
async def services(db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)):
    return await repo.list_services(db)


@router.get("/teams", response_model=list[Team])
async def teams(db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)):
    return await repo.list_teams(db)


@router.get("/projects", response_model=list[Project])
async def projects(db: AsyncSession = Depends(get_db), _: CurrentUser = Depends(get_current_user)):
    return await repo.list_projects(db)
