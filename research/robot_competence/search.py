"""Bounded beam search over caller-provided actions, states and predictions."""

from dataclasses import dataclass
from typing import Callable, TypeVar


State = TypeVar("State")
Action = TypeVar("Action")


@dataclass(frozen=True)
class Assessment:
    value: float
    terminal: bool


def choose(
    state: State, actions: tuple[Action, ...],
    predict: Callable[[State, Action], State],
    assess: Callable[[State], Assessment],
    horizon: int, width: int = 8,
) -> tuple[Action, int]:
    frontier = [(0.0, state, (), False)]
    expansions = 0
    for _ in range(horizon):
        candidates = []
        for value, initial, path, terminal in frontier:
            if terminal:
                candidates.append((value, initial, path, terminal))
                continue
            for action in actions:
                projected = predict(initial, action)
                quality = assess(projected)
                sequence = (*path, action)
                candidates.append(
                    (quality.value - 0.06 * len(sequence), projected, sequence, quality.terminal)
                )
                expansions += 1
        frontier = sorted(candidates, key=lambda node: node[0], reverse=True)[:width]
        if all(node[3] for node in frontier):
            break
    return frontier[0][2][0], expansions
