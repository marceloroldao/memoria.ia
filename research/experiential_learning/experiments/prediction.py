"""Online continuation predictions from explicitly admitted structural observations."""

from dataclasses import dataclass
from math import fsum, isfinite
from typing import NamedTuple


@dataclass(frozen=True)
class Observation:
    step: int
    prefix: tuple[int, ...]
    outcome: int
    lineage: str

    def __post_init__(self):
        addresses = (*self.prefix, self.outcome)
        if (
            type(self.step) is not int
            or self.step < 0
            or type(self.prefix) is not tuple
            or not self.prefix
            or any(type(address) is not int or address < 0 for address in addresses)
            or type(self.lineage) is not str
            or not self.lineage.strip()
        ):
            raise ValueError("invalid structural observation")


class Candidate(NamedTuple):
    address: int
    lineages: tuple[str, ...]
    mass: float


@dataclass(frozen=True)
class Prediction:
    address: int | None
    candidates: tuple[Candidate, ...]
    reason: str

    def compare(self, observed: int) -> str:
        if self.address is None:
            return "abstained"
        if self.address == observed:
            return "correct"
        if any(candidate.address == observed for candidate in self.candidates):
            return "competing-continuation"
        return "unseen-continuation"


class TrajectoryCompetition:
    """Project exact episode prefixes into competing, time-weighted continuations.

    Each lineage has at most one unit of evidence at its latest observed time.
    Replays do not add support. Distinct outcomes from that lineage share its mass.
    """

    def __init__(self, *, half_life: float | None = 6, min_share: float = 0.58):
        if half_life is not None and (not isfinite(half_life) or half_life <= 0):
            raise ValueError("half_life must be positive and finite")
        if not 0.5 < min_share <= 1:
            raise ValueError("min_share must be in (0.5, 1]")
        self.half_life = half_life
        self.min_share = min_share
        self.cursor = 0
        self._prefixes: dict[tuple[int, ...], dict[str, dict[int, int]]] = {}

    def admit(self, observation: Observation) -> None:
        if observation.step != self.cursor:
            raise ValueError("observation is outside the next admission slot")
        lineages = self._prefixes.setdefault(observation.prefix, {})
        outcomes = lineages.setdefault(observation.lineage, {})
        outcomes[observation.outcome] = observation.step
        self.cursor += 1

    def _weight(self, age: int) -> float:
        return 1.0 if self.half_life is None else 2 ** (-age / self.half_life)

    def predict(self, prefix: tuple[int, ...]) -> Prediction:
        lineages = self._prefixes.get(prefix)
        if not lineages:
            return Prediction(None, (), "unseen-prefix")
        # Normalize relative to the latest actual occurrence of this prefix.
        # Query calls and unrelated observations cannot change the ranking.
        latest = max(max(outcomes.values()) for outcomes in lineages.values())
        support: dict[int, dict[str, float]] = {}
        for lineage, outcomes in lineages.items():
            weights = {
                address: self._weight(latest - step)
                for address, step in outcomes.items()
            }
            # The lineage budget equals its strongest witness. Scale conflicting
            # witnesses within that budget so correlated repetitions cannot pile up.
            budget = max(weights.values())
            divisor = fsum(weights.values()) or 1.0
            for address, weight in weights.items():
                support.setdefault(address, {})[lineage] = budget * (weight / divisor)

        candidates = tuple(sorted(
            (Candidate(address, tuple(sorted(witnesses)), fsum(witnesses.values()))
             for address, witnesses in support.items()),
            key=lambda candidate: (-candidate.mass, candidate.address),
        ))
        best = candidates[0]
        total = fsum(candidate.mass for candidate in candidates)
        if len(best.lineages) < 2:
            return Prediction(None, candidates, "insufficient-independent-support")
        if best.mass / total < self.min_share:
            return Prediction(None, candidates, "competing-evidence")
        return Prediction(best.address, candidates, "supported")
