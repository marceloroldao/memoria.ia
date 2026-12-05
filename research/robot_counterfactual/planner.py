"""Bounded planning over a partially observed two-gate navigation model."""

from collections import defaultdict
from dataclasses import dataclass
from enum import IntEnum
from typing import NamedTuple


class Action(IntEnum):
    NORTH = 1
    SOUTH = 2
    BYPASS = 3
    LOOK = 4
    STOP = 5


class Event(IntEnum):
    GOAL = 1
    TIMEOUT = 2
    BLOCKED = 3
    SAW_NORTH_BLOCKED = 4
    SAW_SOUTH_BLOCKED = 5
    STOPPED = 6


GATES = (Action.NORTH, Action.SOUTH)
FAILURE_COST = 12
BLOCK_COST = 4


@dataclass(frozen=True)
class Layout:
    north: int
    south: int
    bypass: int
    look: int
    budget: int

    def duration(self, action: Action) -> int:
        return {
            Action.NORTH: self.north,
            Action.SOUTH: self.south,
            Action.BYPASS: self.bypass,
            Action.LOOK: self.look,
            Action.STOP: 0,
        }[action]


@dataclass(frozen=True)
class State:
    remaining: int
    looked: bool = False
    encountered: Action | None = None


class Outcome(NamedTuple):
    event: Event
    spent: int
    next_state: State | None

    @property
    def cost(self) -> int:
        return self.spent + (
            BLOCK_COST if self.event == Event.BLOCKED else 0
        ) + (
            FAILURE_COST if self.next_state is None and self.event != Event.GOAL else 0
        )


def reported_gate(event: Event) -> Action | None:
    if event == Event.SAW_NORTH_BLOCKED:
        return Action.NORTH
    if event == Event.SAW_SOUTH_BLOCKED:
        return Action.SOUTH
    return None


def available(layout: Layout, state: State) -> tuple[Action, ...]:
    return tuple(
        action for action in Action
        if action != state.encountered
        and (
            action != Action.LOOK
            or (not state.looked and state.remaining > layout.look)
        )
    )


def transition(layout: Layout, state: State, action: Action, blocked: Action) -> Outcome:
    """Predict one observable result given a hypothesized gate configuration."""
    duration = layout.duration(action)
    if action == Action.STOP:
        return Outcome(Event.STOPPED, 0, None)
    if action == Action.LOOK:
        event = Event.SAW_NORTH_BLOCKED if blocked == Action.NORTH else Event.SAW_SOUTH_BLOCKED
        return Outcome(event, duration, State(state.remaining - duration, looked=True))
    if action == blocked:
        spent = min(2, state.remaining)
        remaining = state.remaining - spent
        next_state = State(remaining, looked=True, encountered=action) if remaining else None
        return Outcome(Event.BLOCKED, spent, next_state)
    if duration > state.remaining:
        return Outcome(Event.TIMEOUT, state.remaining, None)
    return Outcome(Event.GOAL, duration, None)


def updated_belief(action: Action, event: Event, north_blocked: float) -> float:
    gate = action if event == Event.BLOCKED else reported_gate(event)
    return north_blocked if gate is None else float(gate == Action.NORTH)


class Decision(NamedTuple):
    action: Action
    expected_cost: float | None
    transitions: int


def plan(layout: Layout, state: State, north_blocked: float, horizon: int) -> Decision:
    """Compare actions under both possible worlds, with contingent future moves.

    An action is shared by scenarios until the predicted observation splits them.
    The root uses only public geometry, current observations and the prior.
    """
    if horizon < 1 or not 0 <= north_blocked <= 1:
        raise ValueError("invalid search horizon or belief")
    transitions = 0

    def search(state: State, north_blocked: float, depth: int) -> tuple[float, Action]:
        nonlocal transitions
        scored = []
        for action in available(layout, state):
            groups: dict[Outcome, list[float]] = defaultdict(lambda: [0.0, 0.0])
            for gate, mass in zip(GATES, (north_blocked, 1 - north_blocked)):
                if mass:
                    outcome = transition(layout, state, action, gate)
                    transitions += 1
                    groups[outcome][int(gate) - 1] += mass
            score = 0.0
            for outcome, (north, south) in groups.items():
                probability = north + south
                cost = outcome.cost
                if outcome.next_state is not None:
                    if depth > 1:
                        continuation, _ = search(outcome.next_state, north / probability, depth - 1)
                        cost += continuation
                    else:
                        cost += FAILURE_COST
                score += probability * cost
            scored.append((score, action))
        return min(scored)

    cost, action = search(state, north_blocked, horizon)
    return Decision(action, cost, transitions)


def probe_rule(layout: Layout, state: State, north_blocked: float) -> Decision:
    """Hand-coded information rule using the same public geometry and sensor."""
    shortest = min(layout.north, layout.south)
    if (
        Action.LOOK in available(layout, state)
        and layout.look + shortest <= state.remaining
        and (layout.look + shortest <= layout.bypass or layout.bypass > state.remaining)
    ):
        return Decision(Action.LOOK, None, 0)
    return plan(layout, state, north_blocked, horizon=1)
