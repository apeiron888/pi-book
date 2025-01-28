from enum import Enum
from typing import Any, Callable


class TransitionNotAllowed(Exception):
    def __init__(self, state: Any, target: Any, guards: list[str] | None = None):
        self.current_state = state
        self.target_state = target
        self.failed_guards = guards or []
        msg = f"Transition from {state} to {target} is not allowed"
        if guards:
            msg += f" (failed guards: {', '.join(guards)})"
        super().__init__(msg)


GuardFn = Callable[[Any, dict], bool]
ActionFn = Callable[[Any, Any, Any, dict], None]


class StateMachine:
    def __init__(self, initial_state: Any, states: list[Any] | None = None):
        self._initial_state = initial_state
        self._states: set[Any] = set(states) if states else set()
        self._transitions: dict[tuple[Any, Any], list[GuardFn]] = {}
        self._actions: dict[tuple[Any, Any], list[ActionFn]] = {}
        self._entry_actions: dict[Any, list[ActionFn]] = {}
        self._exit_actions: dict[Any, list[ActionFn]] = {}
        self._before_transition_hooks: list[Callable] = []
        self._after_transition_hooks: list[Callable] = []
        self._history: list[dict] = []

    def add_state(self, state: Any) -> "StateMachine":
        self._states.add(state)
        return self

    def allow_transition(self, from_state: Any, to_state: Any, guards: list[GuardFn] | None = None) -> "StateMachine":
        self._transitions[(from_state, to_state)] = guards or []
        return self

    def add_action(self, from_state: Any, to_state: Any, action: ActionFn) -> "StateMachine":
        key = (from_state, to_state)
        if key not in self._actions:
            self._actions[key] = []
        self._actions[key].append(action)
        return self

    def add_entry_action(self, state: Any, action: ActionFn) -> "StateMachine":
        if state not in self._entry_actions:
            self._entry_actions[state] = []
        self._entry_actions[state].append(action)
        return self

    def add_exit_action(self, state: Any, action: ActionFn) -> "StateMachine":
        if state not in self._exit_actions:
            self._exit_actions[state] = []
        self._exit_actions[state].append(action)
        return self

    def before_transition(self, hook: Callable) -> "StateMachine":
        self._before_transition_hooks.append(hook)
        return self

    def after_transition(self, hook: Callable) -> "StateMachine":
        self._after_transition_hooks.append(hook)
        return self

    def transition(self, entity: Any, from_state: Any, to_state: Any, context: dict | None = None) -> Any:
        if context is None:
            context = {}

        key = (from_state, to_state)
        if key not in self._transitions:
            allowed = self._get_allowed(from_state)
            raise TransitionNotAllowed(from_state, to_state)

        for hook in self._before_transition_hooks:
            hook(entity, from_state, to_state, context)

        failed_guards = []
        for guard in self._transitions[key]:
            if not guard(entity, context):
                failed_guards.append(guard.__name__ if hasattr(guard, "__name__") else str(guard))

        if failed_guards:
            raise TransitionNotAllowed(from_state, to_state, failed_guards)

        if from_state in self._exit_actions:
            for action in self._exit_actions[from_state]:
                action(entity, from_state, to_state, context)

        if hasattr(entity, "status"):
            entity.status = to_state.value if isinstance(to_state, Enum) else to_state

        if key in self._actions:
            for action in self._actions[key]:
                action(entity, from_state, to_state, context)

        if to_state in self._entry_actions:
            for action in self._entry_actions[to_state]:
                action(entity, from_state, to_state, context)

        record = {
            "entity_id": getattr(entity, "id", None),
            "from_state": from_state,
            "to_state": to_state,
            "context": context,
        }
        self._history.append(record)

        for hook in self._after_transition_hooks:
            hook(entity, from_state, to_state, context)

        return entity

    def can_transition(self, from_state: Any, to_state: Any) -> bool:
        key = (from_state, to_state)
        return key in self._transitions

    def get_allowed_transitions(self, from_state: Any) -> list[Any]:
        return [to for (f, to) in self._transitions if f == from_state]

    def _get_allowed(self, from_state: Any) -> list[Any]:
        return self.get_allowed_transitions(from_state)

    def is_valid_state(self, state: Any) -> bool:
        return state in self._states

    @property
    def history(self) -> list[dict]:
        return list(self._history)

    def clear_history(self) -> None:
        self._history.clear()
