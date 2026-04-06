"""Execution routes — trigger plan execution, view results."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.ticket import Ticket, ResolutionPlan, User
from engine.executor import execute_plan
from api.routes.auth import get_current_user

router = APIRouter(tags=["execute"])


class ExecuteRequest(BaseModel):
    actor: str = "MAVEN"


class ExecuteResponse(BaseModel):
    status: str
    steps_executed: int
    error: str | None = None
    approval_tier: str | None = None
    escalate_to: str | None = None


@router.post("/{ticket_id}", response_model=ExecuteResponse)
async def execute_ticket_plan(
    ticket_id: int,
    req: ExecuteRequest = ExecuteRequest(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Execute the latest plan for a ticket."""
    ticket = (await db.execute(
        select(Ticket).where(Ticket.id == ticket_id)
    )).scalar_one_or_none()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found")

    # Get latest plan
    plan = (await db.execute(
        select(ResolutionPlan)
        .where(ResolutionPlan.ticket_id == ticket_id)
        .order_by(ResolutionPlan.created_at.desc())
    )).scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="No plan found for this ticket")

    if plan.status in ("completed",):
        raise HTTPException(status_code=400, detail="Plan already completed")

    result = await execute_plan(ticket_id, plan.id, db, actor=req.actor)
    return ExecuteResponse(**result)


@router.get("/{ticket_id}/plan")
async def get_ticket_plan(ticket_id: int, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Get the execution plan for a ticket."""
    plan = (await db.execute(
        select(ResolutionPlan)
        .where(ResolutionPlan.ticket_id == ticket_id)
        .order_by(ResolutionPlan.created_at.desc())
    )).scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="No plan found")
    return {
        "id": plan.id,
        "ticket_id": plan.ticket_id,
        "steps": plan.plan_json,
        "reasoning": plan.ai_reasoning,
        "approval_tier": plan.approval_tier,
        "risk_level": plan.risk_level,
        "status": plan.status,
        "created_at": str(plan.created_at) if plan.created_at else None,
    }
