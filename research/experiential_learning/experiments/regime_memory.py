"""Observation-only change tracking with a separately ablatable recall rule."""

from collections import Counter, deque

CONFIRM_VOTES = 3
RECALL_WITNESSES = 2


class RegimeMemory:
    """Use prior confirmed modes to lower the evidence threshold on recurrence."""

    def __init__(self, window: int):
        self._recent: deque[int] = deque(maxlen=window)
        self._confirmed: set[int] = set()
        self._active: int | None = None

    def admit(self, outcome: int) -> None:
        self._recent.append(outcome)
        address, count = Counter(self._recent).most_common(1)[0]
        if count >= CONFIRM_VOTES and count * 2 > len(self._recent):
            self._active = address
            self._confirmed.add(address)

    def predict(self, *, recall: bool) -> int | None:
        if recall and len(self._recent) >= RECALL_WITNESSES:
            candidate = self._recent[-1]
            votes = list(self._recent)[-RECALL_WITNESSES:]
            if candidate in self._confirmed and all(vote == candidate for vote in votes):
                return candidate
        return self._active
