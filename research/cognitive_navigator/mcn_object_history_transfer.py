"""Research-only reconciliation of structured interval reports. No automatic writes."""
from collections import Counter
from dataclasses import dataclass,replace
from .mcn_object_history import checked,clock
from .mcn_object_history_continuity import propose

@dataclass(frozen=True,order=True)
class Exchange:
    # The only references allowed are earlier observation handles.
    field: str
    left: str
    right: str

    def canonical(self):
        if self.field not in ("keeper","feature") or checked(self.left)==checked(self.right):
            raise ValueError("invalid exchange")
        return Exchange(self.field,*sorted((self.left,self.right)))


@dataclass(frozen=True)
class Report:
    scope: str
    before: int
    after: int
    origin: str
    receipt: str
    complete: bool
    exchanges: tuple[Exchange,...]


def reconcile(rows,reports,scope,before,after,origins):
    """Precondition: the host authenticates receipts and independent lineages.
    Complete reports describe disjoint pairwise swaps, including explicit no-change.
    """
    rows = tuple(rows)
    baseline = propose(rows,scope,before,after)
    def blocked(reason):
        return [dict(observation=d["observation"],status=reason,automatic_admission=False)
                for d in baseline]
    origins = frozenset(checked(o) for o in origins)
    if len(origins)<2:
        raise ValueError("two independent origins required")
    selected = [r for r in rows if r.scope==scope and r.source_role=="user"
                and r.sequence in (before,after)]
    old = {r.source:r for r in selected if r.sequence==before}
    new = {r.source:r for r in selected if r.sequence==after}
    if len(old)!=len(new) or any(r.interruption for r in selected):
        return blocked("population_uncertain")
    if any(r.model is None or r.keeper is None or r.feature is None for r in selected):
        return blocked("missing_attribute")
    receipts,plans = {},{}
    for report in reports:
        if report.scope!=scope or report.origin not in origins:
            continue
        if (clock(report.before),clock(report.after))!=(before,after):
            continue
        if report.complete is not True:
            return blocked("incomplete_report")
        receipt = checked(report.receipt)
        if receipt in receipts and receipts[receipt]!=report.origin:
            return blocked("reused_receipt")
        receipts[receipt]=report.origin
        try:
            plan = tuple(sorted(x.canonical() for x in report.exchanges))
        except (ValueError,TypeError,AttributeError):
            return blocked("invalid_exchange")
        if plans.setdefault(report.origin,plan)!=plan:
            return blocked("conflicting_origin")
    if set(plans)!=origins:
        return blocked("missing_report")
    if len(set(plans.values()))!=1:
        return blocked("conflicting_reports")
    plan = next(iter(plans.values()))
    occupied = set()
    projected = dict(old)
    for event in plan:
        x,y,field = event.left,event.right,event.field
        if x not in old or y not in old or old[x].kind!=old[y].kind:
            return blocked("invalid_endpoints")
        slots = {(x,field),(y,field)}
        if occupied & slots:
            return blocked("overlap")
        occupied.update(slots)
        projected[x] = replace(projected[x],**{field:getattr(old[y],field)})
        projected[y] = replace(projected[y],**{field:getattr(old[x],field)})
    def inventory(batch):
        return Counter((r.kind,r.model,r.feature,r.keeper) for r in batch)
    if inventory(projected.values())!=inventory(new.values()):
        return blocked("inconsistent_projection")
    decisions = propose([*projected.values(),*new.values()],scope,before,after)
    if any(d["status"]=="no_candidate" for d in decisions):
        return blocked("inconsistent_projection")
    for d in decisions:
        d["receipts"]=sorted(receipts.items())
        if d["status"]=="proposed_only":
            prior = old[d["prior"]]
            d["before_fields"] = dict(keeper=prior.keeper,feature=prior.feature)
            d["projected_fields"] = d.pop("witnesses")
            d["exchange_fields"] = [e.field for e in plan if prior.source in (e.left,e.right)]
    return decisions
