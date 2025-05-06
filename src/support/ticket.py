from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum, auto
from typing import List, Optional


class TicketStatus(Enum):
    OPEN = auto()
    IN_PROGRESS = auto()
    WAITING_ON_CUSTOMER = auto()
    RESOLVED = auto()
    CLOSED = auto()


class TicketPriority(Enum):
    LOW = auto()
    MEDIUM = auto()
    HIGH = auto()
    CRITICAL = auto()


VALID_TRANSITIONS: dict[TicketStatus, list[TicketStatus]] = {
    TicketStatus.OPEN: [TicketStatus.IN_PROGRESS, TicketStatus.CLOSED],
    TicketStatus.IN_PROGRESS: [
        TicketStatus.WAITING_ON_CUSTOMER,
        TicketStatus.RESOLVED,
        TicketStatus.CLOSED,
    ],
    TicketStatus.WAITING_ON_CUSTOMER: [
        TicketStatus.IN_PROGRESS,
        TicketStatus.CLOSED,
    ],
    TicketStatus.RESOLVED: [TicketStatus.CLOSED],
    TicketStatus.CLOSED: [],
}


@dataclass
class Ticket:
    id: str
    tenant_id: str
    subject: str
    description: str
    status: TicketStatus = TicketStatus.OPEN
    priority: TicketPriority = TicketPriority.MEDIUM
    assignee_id: Optional[str] = None
    category: Optional[str] = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    resolution_notes: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)


def create_ticket(
    ticket_id: str,
    tenant_id: str,
    subject: str,
    description: str,
    status: TicketStatus = TicketStatus.OPEN,
    priority: TicketPriority = TicketPriority.MEDIUM,
) -> Ticket:
    if not subject or not subject.strip():
        raise ValueError("subject is required and cannot be empty")
    if not description or len(description.strip()) < 10:
        raise ValueError("description must be at least 10 characters long")
    if not isinstance(status, TicketStatus):
        raise ValueError("status must be a valid TicketStatus enum value")
    if not isinstance(priority, TicketPriority):
        raise ValueError("priority must be a valid TicketPriority enum value")

    return Ticket(
        id=ticket_id,
        tenant_id=tenant_id,
        subject=subject.strip(),
        description=description.strip(),
        status=status,
        priority=priority,
    )


def assign_ticket(ticket: Ticket, assignee_id: str, existing_assignees: set[str]) -> Ticket:
    if not assignee_id or not assignee_id.strip():
        raise ValueError("assignee_id is required")
    if assignee_id not in existing_assignees:
        raise ValueError(f"assignee '{assignee_id}' does not exist")

    ticket.assignee_id = assignee_id
    if ticket.status == TicketStatus.OPEN:
        ticket.status = TicketStatus.IN_PROGRESS
    ticket.updated_at = datetime.now(timezone.utc)
    return ticket


def update_ticket_status(ticket: Ticket, new_status: TicketStatus) -> Ticket:
    if not isinstance(new_status, TicketStatus):
        raise ValueError("new_status must be a valid TicketStatus enum value")

    allowed = VALID_TRANSITIONS.get(ticket.status, [])
    if new_status not in allowed:
        raise ValueError(
            f"invalid transition from {ticket.status.name} to {new_status.name}"
        )

    ticket.status = new_status
    ticket.updated_at = datetime.now(timezone.utc)
    return ticket


def add_resolution_note(ticket: Ticket, note: str) -> Ticket:
    if not note or not note.strip():
        raise ValueError("resolution note cannot be empty")
    ticket.resolution_notes.append(note.strip())
    ticket.updated_at = datetime.now(timezone.utc)
    return ticket


CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "billing": ["invoice", "payment", "charge", "refund", "billing", "subscription"],
    "technical": ["bug", "error", "crash", "broken", "not working", "failed", "500"],
    "account": ["login", "password", "reset", "account", "sign in", "auth"],
    "feature_request": ["feature", "request", "would like", "wish", "suggestion"],
    "security": ["breach", "hack", "phishing", "vulnerability", "unauthorized"],
    "general": ["help", "question", "how to", "guide", "documentation"],
}


def categorize_ticket(ticket: Ticket) -> Ticket:
    subject_lower = ticket.subject.lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            if re.search(r"\b" + re.escape(kw) + r"\b", subject_lower):
                ticket.category = category
                return ticket
    ticket.category = "uncategorized"
    return ticket


def get_ticket_summary(ticket: Ticket) -> str:
    created = ticket.created_at.strftime("%Y-%m-%d %H:%M:%S UTC")
    updated = ticket.updated_at.strftime("%Y-%m-%d %H:%M:%S UTC")
    notes_count = len(ticket.resolution_notes)
    notes_preview = (
        ticket.resolution_notes[-1][:60] + "..."
        if notes_count > 0
        else "None"
    )
    return (
        f"[{ticket.id}] {ticket.subject} | "
        f"Status: {ticket.status.name} | "
        f"Priority: {ticket.priority.name} | "
        f"Category: {ticket.category or 'N/A'} | "
        f"Assignee: {ticket.assignee_id or 'Unassigned'} | "
        f"Created: {created} | "
        f"Updated: {updated} | "
        f"Resolution notes ({notes_count}): {notes_preview}"
    )
