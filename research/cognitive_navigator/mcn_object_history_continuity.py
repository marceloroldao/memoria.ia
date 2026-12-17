"""Shadow-only continuity between two structured observation batches.

A source handle identifies a single observation, never the underlying object.
No registry, journal, model or raw-text writes.
"""
from collections import defaultdict
from dataclasses import dataclass

from .mcn_object_history import checked, clock


@dataclass(frozen=True)
class Observation:
    source: str
    scope: str
    sequence: int
    kind: str
    model: str | None
    feature: str | None
    keeper: str | None
    color: str | None
    source_role: str = "user"
    interruption: bool = False

    def __post_init__(self):
        for field in (self.source,self.scope,self.kind,self.source_role):
            checked(field)
        for field in (self.model,self.feature,self.keeper,self.color):
            if field is not None:
                checked(field)
        clock(self.sequence)
        if type(self.interruption) is not bool:
            raise ValueError("invalid interruption flag")


FIELDS = ("model","feature","keeper")


def compare(a,b):
    """Contradictions exclude an edge. Missing attributes cannot exclude a rival."""
    if a.kind!=b.kind:
        return None
    known = []
    for key in FIELDS:
        x,y = getattr(a,key),getattr(b,key)
        if x is not None and y is not None:
            if x!=y:
                return None
            known.append(key)
    return tuple(known)


def propose(rows,scope,before,after):
    checked(scope)
    if clock(before)>=clock(after):
        raise ValueError("expected increasing admission sequences")
    scoped = {}
    for row in rows:
        if row.scope!=scope or row.source_role!="user" or not before<=row.sequence<=after:
            continue
        if scoped.setdefault(row.source,row)!=row:
            raise ValueError("conflicting observation handle")
    if any(before<r.sequence<after for r in scoped.values()):
        raise ValueError("intermediate observations require separate comparisons")
    earlier = sorted((r for r in scoped.values() if r.sequence==before),key=lambda r:r.source)
    later = sorted((r for r in scoped.values() if r.sequence==after),key=lambda r:r.source)
    incoming,outgoing = defaultdict(list),defaultdict(list)
    for a in earlier:
        for b in later:
            support = compare(a,b)
            if support is not None:
                incoming[b.source].append((a,support))
                outgoing[a.source].append(b.source)
    results = []
    for b in later:
        choices = incoming[b.source]
        item = dict(observation=b.source,prior_candidates=[a.source for a,_ in choices],
                    automatic_admission=False)
        if b.interruption:
            status = "interrupted"
        elif not choices:
            status = "no_candidate"
        elif len(choices)>1:
            status = "ambiguous_predecessor"
        else:
            a,support = choices[0]
            item.update(matched=list(support),possible_successors=outgoing[a.source])
            if a.interruption:
                status = "interrupted"
            elif len(outgoing[a.source])!=1:
                status = "ambiguous_successor"
            elif len(support)!=len(FIELDS):
                status = "incomplete"
            else:
                status = "proposed_only"
                item.update(prior=a.source,witnesses={k:getattr(a,k) for k in support},
                            sequences=[before,after],colors=[a.color,b.color])
        item["status"] = status
        results.append(item)
    return results
