"""Execution engine — orchestrates plan step execution.

Takes a resolution plan and executes each step sequentially,
logging results and handling failures with checkpoint mode.
"""

import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import config
from models.ticket import Ticket, TicketAction, ResolutionPlan, Approval, AuditLog
from engine.policy_engine import check_policy
from engine.connectors.ad_connector import ADConnector
from engine.connectors.exchange_connector import ExchangeConnector
from engine.connectors.fortimail_connector import FortiMailConnector
from engine.connectors.goto_connector import GoToConnector
from engine.connectors.winrm_connector import WinRMConnector
from engine.connectors.screenconnect_connector import ScreenConnectConnector

log = logging.getLogger("maven.executor")

# Connector instances
_connectors = {}


def get_connector(connector_type: str):
    """Get or create a connector instance."""
    if connector_type not in _connectors:
        _connectors[connector_type] = {
            "ad": ADConnector,
            "exchange": ExchangeConnector,
            "fortimail": FortiMailConnector,
            "goto": GoToConnector,
            "winrm": WinRMConnector,
            "screenconnect": ScreenConnectConnector,
        }.get(connector_type, lambda: None)()
    return _connectors[connector_type]


async def execute_plan(ticket_id: int, plan_id: int, db: AsyncSession,
                       actor: str = "MAVEN") -> dict:
    """Execute a resolution plan step by step.

    Checkpoint mode: if a step fails, PAUSE and alert tech.
    Does NOT auto-rollback (tech decides).

    Returns: {"status": "completed|paused|failed", "steps_executed": int, "error": str|None}
    """
    # Load ticket and plan
    ticket = (await db.execute(
        select(Ticket).where(Ticket.id == ticket_id)
    )).scalar_one_or_none()
    if not ticket:
        return {"status": "failed", "steps_executed": 0, "error": "Ticket not found"}

    plan = (await db.execute(
        select(ResolutionPlan).where(ResolutionPlan.id == plan_id)
    )).scalar_one_or_none()
    if not plan:
        return {"status": "failed", "steps_executed": 0, "error": "Plan not found"}

    steps = plan.plan_json
    if not isinstance(steps, list):
        return {"status": "failed", "steps_executed": 0, "error": "Invalid plan format"}

    ticket.status = "executing"
    plan.status = "executing"
    executed = 0

    for step in steps:
        step_num = step.get("step", executed + 1)
        action_name = step.get("action", "unknown")
        connector_type = step.get("connector", "internal")
        description = step.get("description", action_name)
        target = step.get("target", "")

        # Policy check before each step
        policy = check_policy(
            action=action_name,
            target_user=target,
            target_email=ticket.request_email,
            domain=ticket.domain or "MDLAB",
            actor=actor,
        )

        if not policy.allowed:
            # Log blocked action
            db.add(TicketAction(
                ticket_id=ticket_id,
                action_type=action_name,
                actor=actor,
                description=f"Step {step_num}: {description}",
                result=f"BLOCKED by policy: {policy.reason}",
                status="blocked",
                dry_run=config.DRY_RUN,
            ))
            # If blocked, pause execution
            ticket.status = "pending_approval"
            plan.status = "paused"
            await db.commit()
            return {
                "status": "paused",
                "steps_executed": executed,
                "error": f"Step {step_num} blocked: {policy.reason}",
                "escalate_to": policy.escalate_to,
            }

        # Check if approval is needed
        if policy.requires_approval and policy.requires_approval != "none":
            # Create approval request
            action_record = TicketAction(
                ticket_id=ticket_id,
                action_type=action_name,
                actor=actor,
                description=f"Step {step_num}: {description}",
                status="pending_approval",
                requires_approval=True,
                dry_run=config.DRY_RUN,
            )
            db.add(action_record)
            await db.flush()

            db.add(Approval(
                ticket_id=ticket_id,
                action_id=action_record.id,
                plan_id=plan_id,
                tier=policy.requires_approval,
                description=f"Step {step_num}: {description} (Risk: {policy.risk_level})",
                status="pending",
            ))

            ticket.status = "pending_approval"
            plan.status = "awaiting_approval"
            await db.commit()
            return {
                "status": "pending_approval",
                "steps_executed": executed,
                "error": None,
                "approval_tier": policy.requires_approval,
            }

        # Execute the step
        result = await _execute_step(step, ticket, connector_type)

        # Log the action
        db.add(TicketAction(
            ticket_id=ticket_id,
            action_type=action_name,
            actor=actor,
            description=f"Step {step_num}: {description}",
            command=f"{connector_type}.{action_name}({target})",
            result=result.get("details", ""),
            status="executed" if result["success"] else "failed",
            dry_run=result.get("dry_run", config.DRY_RUN),
            executed_at=datetime.now(timezone.utc),
        ))

        if not result["success"]:
            # Checkpoint: pause on failure
            ticket.status = "paused"
            plan.status = "paused"
            await db.commit()
            log.warning(f"Ticket #{ticket_id} paused at step {step_num}: {result.get('details')}")
            return {
                "status": "paused",
                "steps_executed": executed,
                "error": f"Step {step_num} failed: {result.get('details')}",
            }

        executed += 1

    # All steps completed
    ticket.status = "resolved"
    ticket.resolved_at = datetime.now(timezone.utc)
    ticket.resolution = f"Resolved by MAVEN — {executed} steps executed ({plan.approval_tier} approval)"
    plan.status = "completed"

    db.add(AuditLog(
        entity_type="ticket", entity_id=ticket_id,
        action="resolved", actor=actor,
        details={"plan_id": plan_id, "steps_executed": executed},
    ))

    await db.commit()
    log.info(f"Ticket #{ticket_id} resolved — {executed} steps executed")
    return {"status": "completed", "steps_executed": executed, "error": None}


async def _execute_step(step: dict, ticket: Ticket, connector_type: str) -> dict:
    """Execute a single plan step via the appropriate connector."""
    action = step.get("action", "")
    target = step.get("target", "")

    # Internal actions (no connector needed)
    if connector_type == "internal":
        return {"success": True, "details": f"Internal action: {action}", "dry_run": False}

    # Email actions
    if connector_type == "email":
        return {"success": True, "details": f"[DRY RUN] Would send email notification", "dry_run": True}

    # File server actions
    if connector_type == "file_server":
        return {"success": True, "details": f"[DRY RUN] Would access file server", "dry_run": True}

    # Custom app actions
    if connector_type == "custom_app":
        return {"success": True, "details": f"[DRY RUN] Would call custom app API: {action}", "dry_run": True}

    # Get connector
    connector = get_connector(connector_type)
    if not connector:
        return {"success": False, "details": f"Unknown connector: {connector_type}", "dry_run": True}

    # Map action to connector method
    method = getattr(connector, action.replace(f"{connector_type}_", ""), None)
    if not method:
        # Try the action name directly
        method = getattr(connector, action, None)
    if not method:
        log.warning(f"No method for action '{action}' on connector '{connector_type}'")
        return {
            "success": False,
            "details": f"Action '{action}' not implemented on connector '{connector_type}'",
            "dry_run": config.DRY_RUN,
        }

    # Call connector
    try:
        if connector_type == "ad":
            result = await method(target)
            return {"success": result.success, "details": result.details, "dry_run": result.dry_run}
        elif connector_type == "exchange":
            result = await method(target)
            return {"success": result.success, "details": result.details, "dry_run": result.dry_run}
        elif connector_type == "fortimail":
            result = await method(target)
            return {"success": result.success, "details": result.details, "dry_run": result.dry_run}
        elif connector_type == "goto":
            result = await method(target)
            return {"success": result.success, "details": result.details, "dry_run": result.dry_run}
        elif connector_type == "winrm":
            result = await method(target)
            return {"success": result.success, "details": result.details, "dry_run": result.dry_run}
        elif connector_type == "screenconnect":
            result = await method(target)
            return {"success": result.success, "details": result.details, "dry_run": result.dry_run}
        else:
            return {"success": True, "details": f"[DRY RUN] {action} on {target}", "dry_run": True}
    except Exception as e:
        log.error(f"Connector error: {connector_type}.{action}({target}): {e}")
        return {"success": False, "details": f"Error: {e}", "dry_run": config.DRY_RUN}
