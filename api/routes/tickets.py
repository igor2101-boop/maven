"""Ticket CRUD + classification trigger."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, field_validator
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

import config
from database import get_db
from models.ticket import Ticket, TicketAction, AuditLog, Approval, User
from engine.classifiers.rule_engine import classify_ticket
from engine.planners.plan_generator import generate_plan
from services.pii_service import scrub_text
from api.routes.auth import get_current_user

router = APIRouter(tags=["tickets"])

# Valid status transitions
VALID_STATUSES = {"new", "classified", "planned", "pending_approval", "executing", "paused", "resolved", "closed"}
VALID_DOMAINS = {"MDLAB", "CBI", "HOSPITALITY", "OFFSHORE"}


class TicketCreate(BaseModel):
    title: str
    description: Optional[str] = None
    source: str = "portal"
    request_user: Optional[str] = None
    request_email: Optional[str] = None
    department: Optional[str] = None
    domain: str = "MDLAB"

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Title cannot be empty")
        if len(v) > 500:
            raise ValueError("Title too long (max 500)")
        return v

    @field_validator("description")
    @classmethod
    def desc_max_length(cls, v: Optional[str]) -> Optional[str]:
        if v and len(v) > 50_000:
            raise ValueError("Description too long (max 50000)")
        return v

    @field_validator("domain")
    @classmethod
    def domain_valid(cls, v: str) -> str:
        if v not in VALID_DOMAINS:
            raise ValueError(f"Invalid domain, must be one of: {', '.join(VALID_DOMAINS)}")
        return v


class TicketUpdate(BaseModel):
    status: Optional[str] = None
    assigned_to: Optional[str] = None
    priority: Optional[str] = None
    resolution: Optional[str] = None

    @field_validator("status")
    @classmethod
    def status_valid(cls, v: Optional[str]) -> Optional[str]:
        if v and v not in VALID_STATUSES:
            raise ValueError(f"Invalid status, must be one of: {', '.join(VALID_STATUSES)}")
        return v


class TicketResponse(BaseModel):
    id: int
    title: str
    status: str
    category: Optional[str]
    subcategory: Optional[str]
    priority: Optional[str]
    risk_level: Optional[str]
    classification_method: Optional[str]
    confidence: Optional[float]
    request_user: Optional[str]
    request_email: Optional[str]
    domain: Optional[str]
    department: Optional[str]
    assigned_to: Optional[str]
    resolution: Optional[str]
    counter: int
    created_at: datetime
    updated_at: Optional[datetime]
    resolved_at: Optional[datetime]

    class Config:
        from_attributes = True


@router.post("/", response_model=TicketResponse, status_code=201)
async def create_ticket(req: TicketCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Create a new ticket — auto-classifies and generates plan."""
    # PII scrub description before storing sanitized version
    sanitized = scrub_text(req.description) if req.description else None

    ticket = Ticket(
        title=req.title,
        description=req.description,
        description_sanitized=sanitized,
        source=req.source,
        request_user=req.request_user,
        request_email=req.request_email,
        department=req.department,
        domain=req.domain,
    )
    db.add(ticket)
    await db.flush()

    # Classify
    classification = classify_ticket(ticket.title, ticket.description or "")
    ticket.category = classification["category"]
    ticket.subcategory = classification.get("subcategory")
    ticket.confidence = classification.get("confidence")
    ticket.classification_method = classification["method"]
    ticket.risk_level = classification.get("risk_level", "LOW")
    ticket.status = "classified"

    # Log classification action
    action = TicketAction(
        ticket_id=ticket.id,
        action_type="classify",
        actor="MAVEN",
        description=f"Classified as {ticket.category}/{ticket.subcategory} via {ticket.classification_method}",
        result=f"confidence={ticket.confidence}, risk={ticket.risk_level}",
        status="executed",
        dry_run=False,
    )
    db.add(action)

    # Generate resolution plan
    plan = generate_plan(ticket.category, ticket.subcategory, ticket.domain)
    if plan:
        from models.ticket import ResolutionPlan
        rp = ResolutionPlan(
            ticket_id=ticket.id,
            plan_json=plan["steps"],
            ai_reasoning=plan.get("reasoning"),
            approval_tier=plan.get("approval_tier", "none"),
            risk_level=plan.get("risk_level", ticket.risk_level),
            status="draft",
        )
        db.add(rp)
        ticket.status = "planned"

    # Audit
    db.add(AuditLog(
        entity_type="ticket", entity_id=ticket.id,
        action="create", actor="MAVEN",
        details={"source": req.source, "category": ticket.category},
    ))

    await db.flush()
    return ticket


@router.get("/", response_model=list[TicketResponse])
async def list_tickets(
    status: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """List tickets with optional filters."""
    q = select(Ticket).order_by(desc(Ticket.created_at)).limit(limit).offset(offset)
    if status:
        q = q.where(Ticket.status == status)
    if category:
        q = q.where(Ticket.category == category)
    result = await db.execute(q)
    return result.scalars().all()


@router.get("/stats")
async def ticket_stats(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Dashboard statistics."""
    total = (await db.execute(select(func.count(Ticket.id)))).scalar()
    by_status = (await db.execute(
        select(Ticket.status, func.count(Ticket.id)).group_by(Ticket.status)
    )).all()
    by_category = (await db.execute(
        select(Ticket.category, func.count(Ticket.id)).group_by(Ticket.category).order_by(desc(func.count(Ticket.id))).limit(10)
    )).all()
    pending_approvals = (await db.execute(
        select(func.count()).select_from(Approval).where(Approval.status == "pending")
    )).scalar()

    return {
        "total": total,
        "by_status": {s: c for s, c in by_status},
        "by_category": {cat: c for cat, c in by_category if cat},
        "pending_approvals": pending_approvals,
    }


@router.get("/{ticket_id}", response_model=TicketResponse)
async def get_ticket(ticket_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    return ticket


@router.get("/{ticket_id}/actions")
async def get_ticket_actions(ticket_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(
        select(TicketAction).where(TicketAction.ticket_id == ticket_id).order_by(TicketAction.created_at)
    )
    return result.scalars().all()


@router.patch("/{ticket_id}", response_model=TicketResponse)
async def update_ticket(ticket_id: int, req: TicketUpdate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    result = await db.execute(select(Ticket).where(Ticket.id == ticket_id))
    ticket = result.scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")
    # Explicit field assignment — no mass assignment
    updates = req.model_dump(exclude_none=True)
    if "status" in updates:
        ticket.status = updates["status"]
    if "assigned_to" in updates:
        ticket.assigned_to = updates["assigned_to"]
    if "priority" in updates:
        ticket.priority = updates["priority"]
    if "resolution" in updates:
        ticket.resolution = updates["resolution"]
    if req.status == "resolved":
        ticket.resolved_at = datetime.now(timezone.utc)
    if req.status == "closed":
        ticket.closed_at = datetime.now(timezone.utc)
    return ticket
