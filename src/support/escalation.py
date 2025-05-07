from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum, auto
from typing import List, Optional

from .ticket import Ticket, TicketPriority, TicketStatus


class EscalationLevel(Enum):
    NONE = auto()
    MANAGER = auto()
    SENIOR_MANAGER = auto()
    DIRECTOR = auto()


@dataclass
class EscalationPolicy:
    critical_unassigned_minutes: int = 30
    high_unresolved_hours: int = 4
    auto_escalate_hours: int = 24
    escalation_level: EscalationLevel = EscalationLevel.MANAGER

    def should_escalate_priority(
        self, ticket: Ticket, now: datetime | None = None
    ) -> tuple[bool, str]:
        now = now or datetime.now(timezone.utc)
        age = now - ticket.created_at

        if ticket.priority == TicketPriority.CRITICAL and not ticket.assignee_id:
            cutoff = timedelta(minutes=self.critical_unassigned_minutes)
            if age >= cutoff:
                return True, (
                    f"CRITICAL ticket {ticket.id} unassigned for "
                    f"{int(age.total_seconds() // 60)} min (threshold: "
                    f"{self.critical_unassigned_minutes} min)"
                )

        if ticket.priority == TicketPriority.HIGH and (
            ticket.status
            in (
                TicketStatus.OPEN,
                TicketStatus.IN_PROGRESS,
                TicketStatus.WAITING_ON_CUSTOMER,
            )
        ):
            cutoff = timedelta(hours=self.high_unresolved_hours)
            if age >= cutoff:
                return True, (
                    f"HIGH ticket {ticket.id} unresolved for "
                    f"{int(age.total_seconds() // 3600)}h (threshold: "
                    f"{self.high_unresolved_hours}h)"
                )

        if ticket.status not in (TicketStatus.RESOLVED, TicketStatus.CLOSED):
            cutoff = timedelta(hours=self.auto_escalate_hours)
            if age >= cutoff:
                return True, (
                    f"Ticket {ticket.id} unresolved for "
                    f"{int(age.total_seconds() // 3600)}h (threshold: "
                    f"{self.auto_escalate_hours}h)"
                )

        return False, ""


@dataclass
class EscalationLogEntry:
    ticket_id: str
    escalation_level: EscalationLevel
    reason: str
    escalated_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    resolved: bool = False
    resolved_at: Optional[datetime] = None


@dataclass
class EscalationLog:
    entries: List[EscalationLogEntry] = field(default_factory=list)

    def add_entry(self, entry: EscalationLogEntry) -> None:
        self.entries.append(entry)

    def get_entries_for_ticket(self, ticket_id: str) -> List[EscalationLogEntry]:
        return [e for e in self.entries if e.ticket_id == ticket_id]

    def get_active_escalations(self) -> List[EscalationLogEntry]:
        return [e for e in self.entries if not e.resolved]

    def resolve_escalation(self, ticket_id: str) -> bool:
        resolved_any = False
        now = datetime.now(timezone.utc)
        for entry in self.entries:
            if entry.ticket_id == ticket_id and not entry.resolved:
                entry.resolved = True
                entry.resolved_at = now
                resolved_any = True
        return resolved_any

    def escalation_count(self, escalation_level: EscalationLevel) -> int:
        return sum(
            1 for e in self.entries if e.escalation_level == escalation_level
        )


class EscalationEngine:
    def __init__(
        self, policy: EscalationPolicy | None = None
    ) -> None:
        self.policy = policy or EscalationPolicy()
        self.log = EscalationLog()

    def check_escalation_rules(
        self, ticket: Ticket, now: datetime | None = None
    ) -> bool:
        should, reason = self.policy.should_escalate_priority(ticket, now)
        if should:
            entry = EscalationLogEntry(
                ticket_id=ticket.id,
                escalation_level=self.policy.escalation_level,
                reason=reason,
            )
            self.log.add_entry(entry)
            return True
        return False

    def evaluate_ticket(self, ticket: Ticket) -> EscalationLogEntry | None:
        now = datetime.now(timezone.utc)
        should, reason = self.policy.should_escalate_priority(ticket, now)
        if not should:
            return None

        entry = EscalationLogEntry(
            ticket_id=ticket.id,
            escalation_level=self.policy.escalation_level,
            reason=reason,
            escalated_at=now,
        )
        self.log.add_entry(entry)
        return entry

    def evaluate_tickets(
        self, tickets: List[Ticket]
    ) -> List[EscalationLogEntry]:
        results: List[EscalationLogEntry] = []
        for ticket in tickets:
            entry = self.evaluate_ticket(ticket)
            if entry is not None:
                results.append(entry)
        return results

    def get_unresolved_count(self) -> int:
        return len(self.log.get_active_escalations())

    def resolve_all_for_ticket(self, ticket_id: str) -> bool:
        return self.log.resolve_escalation(ticket_id)


def check_escalation_rules(
    ticket: Ticket,
    policy: EscalationPolicy | None = None,
    log: EscalationLog | None = None,
) -> tuple[bool, Optional[EscalationLogEntry]]:
    effective_policy = policy or EscalationPolicy()
    effective_log = log or EscalationLog()

    should, reason = effective_policy.should_escalate_priority(ticket)
    if should:
        level = effective_policy.escalation_level
        entry = EscalationLogEntry(
            ticket_id=ticket.id,
            escalation_level=level,
            reason=reason,
        )
        effective_log.add_entry(entry)
        return True, entry
    return False, None
