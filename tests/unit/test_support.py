import pytest
from datetime import datetime, timedelta, timezone
from src.support.ticket import (
    Ticket, TicketStatus, TicketPriority,
    create_ticket,
    assign_ticket,
    update_ticket_status,
    add_resolution_note,
    categorize_ticket,
    get_ticket_summary,
    VALID_TRANSITIONS,
)
from src.support.escalation import EscalationEngine, EscalationPolicy, EscalationLevel, EscalationLog, EscalationLogEntry, check_escalation_rules


class TestCreateTicket:
    def test_create_valid_ticket(self):
        ticket = create_ticket(
            ticket_id="TKT-001",
            tenant_id="tenant-1",
            subject="Payment failed",
            description="Transaction 12345 failed to process",
            priority=TicketPriority.HIGH,
        )
        assert ticket.id == "TKT-001"
        assert ticket.status == TicketStatus.OPEN
        assert ticket.priority == TicketPriority.HIGH

    def test_missing_subject(self):
        with pytest.raises(ValueError, match="subject is required"):
            create_ticket(ticket_id="T-1", tenant_id="t1", subject="", description="desc", priority=TicketPriority.LOW)

    def test_description_too_short(self):
        with pytest.raises(ValueError, match="at least 10 characters"):
            create_ticket(ticket_id="T-1", tenant_id="t1", subject="Issue", description="short", priority=TicketPriority.LOW)

    def test_invalid_priority(self):
        with pytest.raises(ValueError, match="valid TicketPriority"):
            create_ticket(ticket_id="T-1", tenant_id="t1", subject="Issue here", description="A long enough description", priority="URGENT")

    def test_default_priority_is_medium(self):
        ticket = create_ticket(ticket_id="T-1", tenant_id="t1", subject="Issue here", description="A long enough description")
        assert ticket.priority == TicketPriority.MEDIUM


class TestAssignTicket:
    def test_assign_sets_in_progress(self):
        ticket = create_ticket(ticket_id="T-1", tenant_id="t1", subject="Issue", description="A very long description here", priority=TicketPriority.MEDIUM)
        assign_ticket(ticket, "agent-1", existing_assignees={"agent-1"})
        assert ticket.assignee_id == "agent-1"
        assert ticket.status == TicketStatus.IN_PROGRESS

    def test_missing_assignee(self):
        ticket = create_ticket(ticket_id="T-1", tenant_id="t1", subject="Issue", description="A very long description here", priority=TicketPriority.LOW)
        with pytest.raises(ValueError, match="assignee_id is required"):
            assign_ticket(ticket, "", existing_assignees=set())

    def test_unknown_assignee(self):
        ticket = create_ticket(ticket_id="T-1", tenant_id="t1", subject="Issue", description="A very long description here", priority=TicketPriority.LOW)
        with pytest.raises(ValueError, match="does not exist"):
            assign_ticket(ticket, "ghost", existing_assignees={"agent-1", "agent-2"})


class TestUpdateTicketStatus:
    def test_valid_transition(self):
        ticket = create_ticket(ticket_id="T-1", tenant_id="t1", subject="Issue", description="A very long description here", priority=TicketPriority.LOW)
        update_ticket_status(ticket, TicketStatus.IN_PROGRESS)
        assert ticket.status == TicketStatus.IN_PROGRESS

    def test_invalid_transition(self):
        ticket = create_ticket(ticket_id="T-1", tenant_id="t1", subject="Issue", description="A very long description here", priority=TicketPriority.LOW)
        with pytest.raises(ValueError, match="invalid transition"):
            update_ticket_status(ticket, TicketStatus.RESOLVED)

    def test_resolved_to_closed(self):
        ticket = create_ticket(ticket_id="T-1", tenant_id="t1", subject="Issue", description="A very long description here", priority=TicketPriority.LOW)
        update_ticket_status(ticket, TicketStatus.IN_PROGRESS)
        update_ticket_status(ticket, TicketStatus.RESOLVED)
        update_ticket_status(ticket, TicketStatus.CLOSED)
        assert ticket.status == TicketStatus.CLOSED


class TestCategorizeTicket:
    def test_payment_categorization(self):
        ticket = Ticket(id="T-1", tenant_id="t1", subject="Payment failed for invoice INV-001", description="desc")
        categorize_ticket(ticket)
        assert ticket.category == "billing"

    def test_login_categorization(self):
        ticket = Ticket(id="T-1", tenant_id="t1", subject="Cannot login to the portal", description="desc")
        categorize_ticket(ticket)
        assert ticket.category == "account"

    def test_unknown_category(self):
        ticket = Ticket(id="T-1", tenant_id="t1", subject="Random inquiry about weather", description="desc")
        categorize_ticket(ticket)
        assert ticket.category == "uncategorized"


class TestGetTicketSummary:
    def test_summary(self):
        ticket = create_ticket(ticket_id="T-1", tenant_id="t1", subject="Login broken", description="Cannot login to admin panel", priority=TicketPriority.HIGH)
        summary = get_ticket_summary(ticket)
        assert "T-1" in summary
        assert "Login broken" in summary

    def test_summary_with_notes(self):
        ticket = create_ticket(ticket_id="T-2", tenant_id="t1", subject="Bug", description="Application crashes on save", priority=TicketPriority.CRITICAL)
        add_resolution_note(ticket, "Found the root cause in validation module")
        add_resolution_note(ticket, "Deploying hotfix to production")
        summary = get_ticket_summary(ticket)
        assert "Deploying" in summary
        assert "2)" in summary


class TestEscalationEngine:
    def test_no_escalation_for_low_priority(self):
        policy = EscalationPolicy(critical_unassigned_minutes=30, high_unresolved_hours=4, auto_escalate_hours=24)
        engine = EscalationEngine(policy)
        ticket = create_ticket(ticket_id="T-1", tenant_id="t1", subject="Issue", description="A very long description here", priority=TicketPriority.LOW)
        entry = engine.evaluate_ticket(ticket)
        assert entry is None

    def test_escalates_unassigned_critical(self):
        policy = EscalationPolicy(critical_unassigned_minutes=0, high_unresolved_hours=4, auto_escalate_hours=24)
        engine = EscalationEngine(policy)
        ticket = create_ticket(ticket_id="T-1", tenant_id="t1", subject="Critical issue", description="A very long description here", priority=TicketPriority.CRITICAL)
        entry = engine.evaluate_ticket(ticket)
        assert entry is not None
        assert entry.escalation_level == EscalationLevel.MANAGER

    def test_evaluate_tickets_batch(self):
        policy = EscalationPolicy(critical_unassigned_minutes=0, high_unresolved_hours=4, auto_escalate_hours=24)
        engine = EscalationEngine(policy)
        t1 = create_ticket(ticket_id="T-1", tenant_id="t1", subject="Critical", description="A very long description here", priority=TicketPriority.CRITICAL)
        t2 = create_ticket(ticket_id="T-2", tenant_id="t1", subject="Low", description="A very long description here too", priority=TicketPriority.LOW)
        results = engine.evaluate_tickets([t1, t2])
        assert len(results) == 1


class TestEscalationLog:
    def test_add_and_query(self):
        log = EscalationLog()
        entry = EscalationLogEntry(ticket_id="T-1", escalation_level=EscalationLevel.MANAGER, reason="Test")
        log.add_entry(entry)
        assert len(log.get_entries_for_ticket("T-1")) == 1

    def test_resolve_escalation(self):
        log = EscalationLog()
        log.add_entry(EscalationLogEntry(ticket_id="T-1", escalation_level=EscalationLevel.MANAGER, reason="Test"))
        assert len(log.get_active_escalations()) == 1
        log.resolve_escalation("T-1")
        assert len(log.get_active_escalations()) == 0

    def test_escalation_count(self):
        log = EscalationLog()
        log.add_entry(EscalationLogEntry(ticket_id="T-1", escalation_level=EscalationLevel.MANAGER, reason="M1"))
        log.add_entry(EscalationLogEntry(ticket_id="T-2", escalation_level=EscalationLevel.MANAGER, reason="M2"))
        log.add_entry(EscalationLogEntry(ticket_id="T-3", escalation_level=EscalationLevel.SENIOR_MANAGER, reason="SM"))
        assert log.escalation_count(EscalationLevel.MANAGER) == 2
        assert log.escalation_count(EscalationLevel.SENIOR_MANAGER) == 1


class TestCheckEscalationRulesFn:
    def test_triggers_auto_escalation(self):
        ticket = create_ticket(ticket_id="T-1", tenant_id="t1", subject="Old issue", description="A very long description here", priority=TicketPriority.HIGH)
        policy = EscalationPolicy(critical_unassigned_minutes=30, high_unresolved_hours=0, auto_escalate_hours=24)
        escalated, entry = check_escalation_rules(ticket, policy=policy)
        assert escalated is True
        assert entry is not None
