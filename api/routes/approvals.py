"""Approval queue routes."""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.ticket import Approval, Ticket, TicketAction, AuditLog, User
from api.routes.auth import get_current_user

router = APIRouter(tags=["approvals"])


class ApprovalResponse(BaseModel):
    id: int
    ticket_id: int
    tier: Optional[str]
    description: Optional[str]
    status: str
    requested_at: datetime
    responded_at: Optional[datetime]
    responded_by: Optional[str]
    response: Optional[str]

    class Config:
        from_attributes = True


class ApprovalAction(BaseModel):
    response: str  # approved, denied
    note: Optional[str] = None


@router.get("/", response_model=list[ApprovalResponse])
async def list_pending_approvals(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Get all pending approvals."""
    result = await db.execute(
        select(Approval).where(Approval.status == "pending").order_by(Approval.requested_at)
    )
    return result.scalars().all()


@router.post("/{approval_id}/respond", response_model=ApprovalResponse)
async def respond_to_approval(
    approval_id: int, req: ApprovalAction, db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Approve or deny a pending approval."""
    if req.response not in ("approved", "denied"):
        raise HTTPException(status_code=400, detail="Response must be 'approved' or 'denied'")

    result = await db.execute(select(Approval).where(Approval.id == approval_id))
    approval = result.scalar_one_or_none()
    if not approval:
        raise HTTPException(status_code=404, detail="Approval not found")
    if approval.status != "pending":
        raise HTTPException(status_code=409, detail=f"Approval already {approval.status}")

    # Use authenticated user identity — not user-supplied value
    approval.status = req.response
    approval.responded_by = user.username
    approval.responded_at = datetime.now(timezone.utc)
    approval.response = req.response

    # Audit
    db.add(AuditLog(
        entity_type="approval", entity_id=approval.id,
        action=req.response, actor=user.username,
        details={"ticket_id": approval.ticket_id, "note": req.note},
    ))

    # If approved, trigger execution (in dry-run mode for now)
    if req.response == "approved" and approval.action_id:
        action_result = await db.execute(
            select(TicketAction).where(TicketAction.id == approval.action_id)
        )
        action = action_result.scalar_one_or_none()
        if action:
            action.approved_by = user.username
            action.approved_at = datetime.now(timezone.utc)
            action.status = "approved"

    return approval
