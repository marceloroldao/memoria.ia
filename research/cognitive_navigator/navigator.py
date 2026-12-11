"""Experimental read-only navigator. Trusted host selects a hierarchy.
No ingestion, model calls, persistence writes or semantic grammar."""
from dataclasses import asdict
from time import monotonic
from memoria_resolutiva.structural_trajectory_v2 import StructuralTrajectoryIndex
from memoria_resolutiva.structural_branch_state_v2 import DynamicStructuralBranchResolverV2
from memoria_resolutiva.resolutive_inference_v2 import ResolutiveInferenceEngineV2
from memoria_resolutiva.context_compiler_v2 import ContextCompilerV2


class NavigationLimit(RuntimeError):
    pass


class Navigator:
    def __init__(self, index, *, hierarchy_id, state_reader=None,
                 max_calls=32, max_depth=8, max_rows=64, max_seconds=10):
        if not isinstance(hierarchy_id, str) or not hierarchy_id or hierarchy_id.strip() != hierarchy_id:
            raise ValueError("trusted hierarchy required")
        if not (1 <= max_calls <= 256 and 1 <= max_depth <= 32
                and 1 <= max_rows <= 256 and 0 < max_seconds <= 120):
            raise ValueError("invalid limits")
        self._hierarchy = hierarchy_id
        rows = tuple(t for t in index.snapshot() if t.hierarchy_id == hierarchy_id)
        self._index = StructuralTrajectoryIndex.restore(rows)
        self._rows = {t.trajectory_id: t for t in rows}
        self._state_reader = state_reader
        self._engine = ResolutiveInferenceEngineV2(self._index, state_reader=state_reader)
        self._branches = DynamicStructuralBranchResolverV2(self._index)
        self._max_calls, self._max_depth, self._max_rows = max_calls, max_depth, max_rows
        self._deadline = monotonic() + max_seconds
        self._calls = []
        self._cursor = None
        self._path = []
        self._visited = set()

    @property
    def audit(self):
        return tuple(self._calls)

    def _charge(self, name):
        if len(self._calls) >= self._max_calls or monotonic() >= self._deadline:
            raise NavigationLimit("session budget exhausted")
        self._calls.append(name)

    def _addresses(self, addresses):
        if not isinstance(addresses, (list, tuple)) or not 1 <= len(addresses) <= self._max_depth:
            raise ValueError("invalid address sequence")
        if any(type(a) is not int or a < 0 for a in addresses):
            raise ValueError("opaque nonnegative integer addresses required")
        return tuple(addresses)

    def locate(self, addresses):
        self._charge("locate")
        matches = self._index.resolve_addresses(self._addresses(addresses),
                    hierarchy_id=self._hierarchy, limit=self._max_rows + 1)
        if len(matches) > self._max_rows:
            return {"status": "bounded", "matches": []}
        return {"status": "candidates" if matches else "unresolved",
                "matches": [asdict(m) for m in matches]}

    def _occurrence(self, trajectory_id):
        try:
            return self._rows[trajectory_id]
        except KeyError:
            raise ValueError("unknown or unauthorized occurrence") from None

    def _position(self):
        tid, offset = self._cursor
        row = self._occurrence(tid)
        return {"trajectory_id": tid, "offset": offset, "address": row.addresses[offset],
                "source_id": row.source_id, "sequence": row.sequence,
                "observation_id": row.observation_id,
                "evidence_kind": "observed_occurrence"}

    def inspect(self, trajectory_id, offset=0):
        self._charge("inspect")
        row = self._occurrence(trajectory_id)
        if type(offset) is not int or not 0 <= offset < len(row.addresses):
            raise ValueError("invalid offset")
        self._cursor = (trajectory_id, offset)
        self._path = [self._cursor]
        self._visited = {self._cursor}
        return self._position()

    def neighbors(self):
        self._charge("neighbors")
        if self._cursor is None:
            raise ValueError("inspect an occurrence first")
        tid, offset = self._cursor
        row = self._occurrence(tid)
        return {"previous": row.addresses[offset-1] if offset else None,
                "next": row.addresses[offset+1] if offset+1 < len(row.addresses) else None,
                "position": self._position()}

    def follow(self, direction="forward"):
        self._charge("follow")
        if self._cursor is None or direction not in ("forward", "reverse"):
            raise ValueError("invalid navigation")
        tid, offset = self._cursor
        row = self._occurrence(tid)
        target = (tid, offset + (1 if direction == "forward" else -1))
        if not 0 <= target[1] < len(row.addresses):
            return {"status": "terminal", "position": self._position()}
        if target in self._visited:
            return {"status": "visited", "position": self._position()}
        if len(self._path) >= self._max_depth:
            raise NavigationLimit("depth exhausted")
        self._cursor = target
        self._path.append(target)
        self._visited.add(target)
        return {"status": "observed", "position": self._position()}

    def backtrack(self):
        self._charge("backtrack")
        if len(self._path) < 2:
            return {"status": "boundary"}
        self._path.pop()
        self._cursor = self._path[-1]
        return {"status": "observed", "position": self._position()}

    def branches(self, addresses):
        self._charge("branches")
        result = self._branches.begin_addresses(self._addresses(addresses),
                    hierarchy_id=self._hierarchy, max_steps=self._max_depth,
                    candidate_limit=self._max_rows, branch_limit=self._max_rows)
        return {"evidence_kind": "possible_continuations_not_world_facts",
                "result": asdict(result)}

    def resolve(self, addresses):
        self._charge("resolve")
        result = self._engine.infer_structural(self._addresses(addresses),
                    hierarchy_id=self._hierarchy, candidate_limit=self._max_rows,
                    branch_limit=self._max_rows)
        return {"evidence_kind": "structural_inference_not_truth",
                "result": asdict(result),
                "context": asdict(ContextCompilerV2.compile_structural(result))}

    def temporal(self, address, operation, anchor_revision_id=None):
        self._charge("temporal")
        self._addresses([address])
        if self._state_reader is None:
            raise ValueError("authorized state reader unavailable")
        if operation not in ("current", "previous", "history", "change", "forward", "reverse"):
            raise ValueError("invalid temporal operation")
        if anchor_revision_id is not None:
            history = self._state_reader.history(address, hierarchy_id=self._hierarchy)
            if not any(r.revision_id == anchor_revision_id for r in history):
                raise ValueError("unknown or unauthorized revision")
        result = self._engine.infer_temporal_state(address, hierarchy_id=self._hierarchy,
                    operation=operation, anchor_revision_id=anchor_revision_id)
        return {"evidence_kind": "admitted_state_not_truth",
                "result": asdict(result),
                "context": asdict(ContextCompilerV2.compile_temporal(result))}
