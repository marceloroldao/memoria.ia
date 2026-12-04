"""An exact, read-only projection of explicitly admitted relation trajectories."""

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable

from .structural_trajectory_v2 import StructuralTrajectory


@dataclass(frozen=True, slots=True)
class FactualLinkCandidateV2:
    address: int
    provenance_ids: tuple[str, ...]
    source_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FactualHopV2:
    candidates: tuple[FactualLinkCandidateV2, ...]

    @property
    def status(self) -> str:
        return ("unresolved", "resolved", "ambiguous")[min(len(self.candidates), 2)]


class FactualTrajectoryLinksV2:
    """The caller supplies an admitted set of (subject, predicate, value) occurrences.

    Generic trajectories and projections of possible futures do not belong in
    this input. A sequence defines a simultaneous set of observed claims.
    """

    def __init__(self, admitted: Iterable[StructuralTrajectory]) -> None:
        grouped = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
        witnesses = {}
        for item in admitted:
            witness = item.observation_id
            if len(item.addresses) != 3 or witness is None or not witness.strip():
                raise ValueError("a factual link needs three addresses and an observation ID")
            subject, predicate, value = item.addresses
            signature = (item.addresses, item.sequence, item.source_id)
            known = witnesses.setdefault((item.hierarchy_id, witness), signature)
            if known != signature:
                raise ValueError("an observation ID cannot support distinct factual occurrences")
            key = (item.hierarchy_id, subject, predicate)
            grouped[key][item.sequence][value].add((item.source_id, witness))

        self._timeline = {}
        for key, revisions in grouped.items():
            sequences = tuple(sorted(revisions))
            snapshots = []
            for sequence in sequences:
                candidates = [
                    FactualLinkCandidateV2(value,
                                           tuple(sorted({witness for _, witness in evidence})),
                                           tuple(sorted({source for source, _ in evidence})))
                    for value, evidence in revisions[sequence].items()
                ]
                candidates.sort(key=lambda candidate: (-len(candidate.source_ids), candidate.address))
                snapshots.append(FactualHopV2(tuple(candidates)))
            self._timeline[key] = (sequences, tuple(snapshots))

    def resolve(
        self, subject: int, predicate: int, *, hierarchy_id: str, cutoff: int | None = None
    ) -> FactualHopV2:
        history = self._timeline.get((hierarchy_id, subject, predicate))
        if history is None:
            return FactualHopV2(())
        sequences, snapshots = history
        end = len(sequences) if cutoff is None else bisect_right(sequences, cutoff)
        return snapshots[end - 1] if end else FactualHopV2(())
