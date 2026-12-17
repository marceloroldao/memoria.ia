"""Read-only veto on transfer proposals. Host supplies trusted, independent readings."""
from collections import Counter
from dataclasses import dataclass
from .mcn_object_history import checked, clock
from .mcn_object_history_transfer import reconcile


@dataclass(frozen=True)
class Reading:
    scope: str
    sequence: int
    source: str
    origin: str
    receipt: str
    mark: str

    def __post_init__(self):
        clock(self.sequence)
        for value in (self.scope, self.source, self.origin, self.receipt, self.mark):
            checked(value)


def verify(rows, reports, scope, before, after, origins, sensor, lookup, *, isolate=False):
    """lookup(scope, sequence, source, sensor) returns all matching readings or [].
    A mark is stable within this interval. Never use it to invent a new edge.
    """
    rows, reports, origins = tuple(rows), tuple(reports), frozenset(origins)
    if checked(sensor) in origins:
        raise ValueError("sensor must be separate from exchange reporters")
    proposals = reconcile(rows, reports, scope, before, after, origins)
    if not any(p["status"] == "proposed_only" for p in proposals):
        return proposals
    receipts = {r.receipt for r in reports if r.scope == scope and r.origin in origins
                and (r.before, r.after) == (before, after)}
    keys = sorted({(r.sequence, r.source) for r in rows if r.scope == scope
                   and r.source_role == "user" and r.sequence in (before, after)})

    def veto(reason, request=()):
        return [dict(observation=p["observation"], status=reason,
                     automatic_admission=False, requested=list(request)) for p in proposals]

    readings, missing = {}, []
    for seq, source in keys:
        key = (scope, seq, source, sensor)
        found = set(lookup(*key))
        if not found:
            missing.append(key)
            continue
        if len(found) != 1:
            return veto("conflicting_readings")
        reading = found.pop()
        if (reading.scope, reading.sequence, reading.source, reading.origin) != key:
            return veto("unbound_reading")
        if reading.receipt in receipts:
            return veto("shared_receipt")
        receipts.add(reading.receipt)
        readings[source] = reading
    if missing:
        return veto("missing_reading", missing)
    counts = Counter((r.sequence, r.mark) for r in readings.values())
    if any(n != 1 for n in counts.values()):
        return veto("ambiguous_mark")
    if {r.mark for r in readings.values() if r.sequence == before} != {
            r.mark for r in readings.values() if r.sequence == after}:
        return veto("changed_inventory")
    for p in proposals:
        if p["status"] != "proposed_only":
            continue
        old, new = readings[p["prior"]], readings[p["observation"]]
        if old.mark != new.mark:
            if not isolate:
                return veto("identity_conflict")
            source = p["observation"]
            p.clear()
            p.update(observation=source, status="identity_conflict", automatic_admission=False)
            continue
        p["sensor"] = sensor
        p["reading_receipts"] = [old.receipt, new.receipt]
    return proposals
