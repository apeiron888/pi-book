import pytest
from enum import Enum

from src.lifecycle.state_machine import StateMachine, TransitionNotAllowed


class TestState(Enum):
    A = "a"
    B = "b"
    C = "c"


@pytest.fixture
def machine():
    sm = StateMachine(initial_state=TestState.A, states=list(TestState))
    sm.allow_transition(TestState.A, TestState.B)
    sm.allow_transition(TestState.B, TestState.C)
    sm.allow_transition(TestState.A, TestState.C)
    return sm


class TestStateMachine:
    def test_allow_transition(self, machine):
        assert machine.can_transition(TestState.A, TestState.B) is True
        assert machine.can_transition(TestState.B, TestState.A) is False

    def test_transition_success(self, machine):
        entity = FakeEntity(TestState.A.value)
        result = machine.transition(entity, TestState.A, TestState.B)
        assert result.status == "b"

    def test_transition_not_allowed(self, machine):
        entity = FakeEntity(TestState.B.value)
        with pytest.raises(TransitionNotAllowed):
            machine.transition(entity, TestState.B, TestState.A)

    def test_guard_fails(self):
        sm = StateMachine(initial_state=TestState.A, states=list(TestState))
        def guard(entity, ctx):
            return ctx.get("allowed", False)
        sm.allow_transition(TestState.A, TestState.B, guards=[guard])

        entity = FakeEntity(TestState.A.value)
        with pytest.raises(TransitionNotAllowed) as exc:
            sm.transition(entity, TestState.A, TestState.B, {"allowed": False})
        assert len(exc.value.failed_guards) == 1

    def test_before_transition_hook(self, machine):
        calls = []
        machine.before_transition(lambda e, f, t, c: calls.append(("before", f, t)))
        entity = FakeEntity(TestState.A.value)
        machine.transition(entity, TestState.A, TestState.B)
        assert len(calls) == 1
        assert calls[0][0] == "before"

    def test_after_transition_hook(self, machine):
        calls = []
        machine.after_transition(lambda e, f, t, c: calls.append(("after", f, t)))
        entity = FakeEntity(TestState.A.value)
        machine.transition(entity, TestState.A, TestState.B)
        assert len(calls) == 1

    def test_history_tracks_transitions(self, machine):
        entity = FakeEntity(TestState.A.value)
        machine.transition(entity, TestState.A, TestState.B)
        machine.transition(entity, TestState.B, TestState.C)
        assert len(machine.history) == 2
        assert machine.history[0]["from_state"] == TestState.A
        assert machine.history[1]["to_state"] == TestState.C

    def test_get_allowed_transitions(self, machine):
        allowed = machine.get_allowed_transitions(TestState.A)
        assert TestState.B in allowed
        assert TestState.C in allowed
        assert TestState.A not in allowed

    def test_is_valid_state(self, machine):
        assert machine.is_valid_state(TestState.A) is True
        assert machine.is_valid_state("invalid") is False

    def test_entry_action(self):
        sm = StateMachine(initial_state=TestState.A, states=list(TestState))
        sm.allow_transition(TestState.A, TestState.B)
        calls = []
        sm.add_entry_action(TestState.B, lambda e, f, t, c: calls.append("entered"))
        entity = FakeEntity(TestState.A.value)
        sm.transition(entity, TestState.A, TestState.B)
        assert "entered" in calls

    def test_exit_action(self):
        sm = StateMachine(initial_state=TestState.A, states=list(TestState))
        sm.allow_transition(TestState.A, TestState.B)
        calls = []
        sm.add_exit_action(TestState.A, lambda e, f, t, c: calls.append("exited"))
        entity = FakeEntity(TestState.A.value)
        sm.transition(entity, TestState.A, TestState.B)
        assert "exited" in calls

    def test_transition_action(self):
        sm = StateMachine(initial_state=TestState.A, states=list(TestState))
        sm.allow_transition(TestState.A, TestState.B)
        calls = []
        sm.add_action(TestState.A, TestState.B, lambda e, f, t, c: calls.append("action"))
        entity = FakeEntity(TestState.A.value)
        sm.transition(entity, TestState.A, TestState.B)
        assert "action" in calls


class FakeEntity:
    def __init__(self, status):
        self.id = "test-id"
        self.status = status
