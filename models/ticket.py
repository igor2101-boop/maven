"""SQLAlchemy models for MAVEN."""

from datetime import datetime
from sqlalchemy import (
    Column, Integer, String, Text, Boolean, DateTime, ForeignKey, Numeric, JSON,
    ARRAY, Index, func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import relationship

from database import Base


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True)
    external_id = Column(String(20))
    source = Column(String(50))
    domain = Column(String(50), default="MDLAB")
    department = Column(String(100))
    category = Column(String(50))
    subcategory = Column(String(100))
    title = Column(Text, nullable=False)
    description = Column(Text)
    description_sanitized = Column(Text)
    status = Column(String(20), default="new")
    priority = Column(String(10), default="medium")
    risk_level = Column(String(10), default="LOW")
    confidence = Column(Numeric(3, 2))
    classification_method = Column(String(20))
    request_user = Column(String(100))
    request_email = Column(String(200))
    assigned_to = Column(String(100), default="MAVEN-AUTO")
    process_manager = Column(String(100))
    resolution = Column(Text)
    counter = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    resolved_at = Column(DateTime(timezone=True))
    closed_at = Column(DateTime(timezone=True))

    actions = relationship("TicketAction", back_populates="ticket", order_by="TicketAction.created_at", lazy="noload")
    plans = relationship("ResolutionPlan", back_populates="ticket", lazy="noload")
    approvals = relationship("Approval", back_populates="ticket", lazy="noload")

    __table_args__ = (
        Index("ix_tickets_status", "status"),
        Index("ix_tickets_category", "category"),
        Index("ix_tickets_created_at", "created_at"),
        Index("ix_tickets_domain", "domain"),
    )


class TicketAction(Base):
    __tablename__ = "ticket_actions"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id", ondelete="CASCADE"))
    action_type = Column(String(50))
    actor = Column(String(100))
    description = Column(Text, nullable=False)
    command = Column(Text)
    result = Column(Text)
    status = Column(String(20), default="pending")
    dry_run = Column(Boolean, default=True)
    requires_approval = Column(Boolean, default=False)
    approved_by = Column(String(100))
    approved_at = Column(DateTime(timezone=True))
    executed_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    ticket = relationship("Ticket", back_populates="actions")

    __table_args__ = (
        Index("ix_ticket_actions_ticket_id", "ticket_id"),
        Index("ix_ticket_actions_status", "status"),
    )


class ResolutionPlan(Base):
    __tablename__ = "resolution_plans"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id", ondelete="CASCADE"))
    plan_json = Column(JSONB, nullable=False)
    ai_reasoning = Column(Text)
    approval_tier = Column(String(20))
    risk_level = Column(String(10))
    status = Column(String(20), default="draft")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    ticket = relationship("Ticket", back_populates="plans")

    __table_args__ = (
        Index("ix_resolution_plans_ticket_id", "ticket_id"),
        Index("ix_resolution_plans_status", "status"),
    )


class KBArticle(Base):
    __tablename__ = "kb_articles"

    id = Column(Integer, primary_key=True)
    title = Column(String(500))
    category = Column(String(100))
    content = Column(Text, nullable=False)
    tags = Column(ARRAY(Text))
    source = Column(String(50))
    search_vector = Column(TSVECTOR)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())


class IdentityVerification(Base):
    __tablename__ = "identity_verifications"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id", ondelete="CASCADE"))
    user_claimed = Column(String(100))
    employee_id = Column(String(50))
    verified = Column(Boolean)
    method = Column(String(50))
    verified_at = Column(DateTime(timezone=True), server_default=func.now())


class Approval(Base):
    __tablename__ = "approvals"

    id = Column(Integer, primary_key=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id", ondelete="CASCADE"))
    action_id = Column(Integer, ForeignKey("ticket_actions.id"))
    plan_id = Column(Integer, ForeignKey("resolution_plans.id"))
    tier = Column(String(20))
    description = Column(Text)
    status = Column(String(20), default="pending")
    requested_at = Column(DateTime(timezone=True), server_default=func.now())
    responded_at = Column(DateTime(timezone=True))
    responded_by = Column(String(100))
    response = Column(String(20))

    ticket = relationship("Ticket", back_populates="approvals")

    __table_args__ = (
        Index("ix_approvals_ticket_id", "ticket_id"),
        Index("ix_approvals_status", "status"),
    )


class SystemRule(Base):
    __tablename__ = "system_rules"

    id = Column(Integer, primary_key=True)
    rule_type = Column(String(50))
    scope = Column(String(200))
    rule = Column(Text, nullable=False)
    reason = Column(Text)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(100), unique=True, nullable=False)
    email = Column(String(200))
    password_hash = Column(String(200))
    role = Column(String(20), default="tech")
    active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    last_login = Column(DateTime(timezone=True))


class EmailIntake(Base):
    __tablename__ = "email_intake"

    id = Column(Integer, primary_key=True)
    message_id = Column(String(500), unique=True)
    from_address = Column(String(200))
    to_address = Column(String(200))
    subject = Column(Text)
    body_text = Column(Text)
    body_html = Column(Text)
    ticket_id = Column(Integer, ForeignKey("tickets.id"))
    processed = Column(Boolean, default=False)
    processed_at = Column(DateTime(timezone=True))
    error = Column(Text)
    received_at = Column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        Index("ix_email_intake_message_id", "message_id"),
        Index("ix_email_intake_processed", "processed"),
    )


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True)
    entity_type = Column(String(50))
    entity_id = Column(Integer)
    action = Column(String(50))
    actor = Column(String(100))
    details = Column(JSONB)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
