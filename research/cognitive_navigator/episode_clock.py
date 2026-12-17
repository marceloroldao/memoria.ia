"""Shadow replay of one externally scoped timeline. No persistence or automatic admission."""
from dataclasses import dataclass
from datetime import date, timedelta
from .mcn_object_history import checked


@dataclass(frozen=True)
class Event:
    source: str
    scope: str
    actor: str
    activity: str
    episode: str
    action: str
    happened: date
    reported: date

    def __post_init__(self):
        for field in (self.source,self.scope,self.actor,self.activity,self.episode,self.action):
            checked(field)
        if type(self.happened) is not date or type(self.reported) is not date:
            raise ValueError("expected calendar dates")

    @property
    def key(self):
        return self.scope,self.actor,self.activity,self.episode


NEXT = {("new","start"):"running", ("running","continue"):"running",
        ("running","pause"):"paused", ("paused","resume"):"running",
        ("running","finish"):"finished"}


def replay(events, key, as_of, *, complete=False):
    """Caller must establish episode identity and attest full transition coverage.
    Calendar days use half-open intervals. Unrecorded gaps are never inferred.
    """
    if type(as_of) is not date or type(complete) is not bool or len(key)!=4:
        raise ValueError("invalid replay parameters")
    key = tuple(checked(x) for x in key)
    def stop(reason):
        return dict(status=reason,automatic_admission=False)
    seen = {}
    for e in events:
        if e.scope != key[0] or e.reported > as_of:
            continue
        if seen.setdefault(e.source,e) != e:
            return stop("source_conflict")
    selected = sorted((e for e in seen.values() if e.key==key),key=lambda e:e.happened)
    state, prev, running, paused = "new", None, 0, 0
    for e in selected:
        if e.happened > e.reported:
            return stop("future_event")
        if prev is not None:
            if prev==e.happened:
                return stop("ambiguous_order")
            delta = (e.happened-prev).days
            if state=="running":
                running += delta
            elif state=="paused":
                paused += delta
        state = NEXT.get((state,e.action))
        if state is None:
            return stop("invalid_transition")
        prev = e.happened
    if state!="finished":
        return stop(state if selected else "no_evidence")
    elapsed = (prev-selected[0].happened).days
    assert elapsed==running+paused
    return dict(status="proposal",automatic_admission=False,elapsed_days=elapsed,
                running_days=running if complete else None,paused_days=paused if complete else None,
                sources=[e.source for e in selected])


VERBS = {"started":"start","continued":"continue","paused":"pause","resumed":"resume",
         "finished":"finish","iniciei":"start","continuei":"continue","pausei":"pause",
         "retomei":"resume","terminei":"finish"}


def read_line(text, reported, source, key):
    """Controlled first-person input. A failed parse must block this replay."""
    parts = text.strip().removesuffix(".").split('"')
    if len(parts)!=3 or parts[1]!=key[2]:
        raise ValueError("unbound activity")
    prefix,_,suffix = parts
    actor, verb = prefix.strip().casefold().split()
    offsets = {"i":{"today":0,"yesterday":1},"eu":{"hoje":0,"ontem":1}}
    when = suffix.strip().casefold()
    if verb not in VERBS or when not in offsets.get(actor,{}):
        raise ValueError("unsupported statement")
    return Event(source,*key,VERBS[verb],reported-timedelta(days=offsets[actor][when]),reported)


def replay_lines(lines,key,as_of,*,complete=False):
    try:
        events = [read_line(body,d,source,key) for source,d,body in lines if d<=as_of]
    except ValueError:
        return dict(status="unparsed",automatic_admission=False)
    return replay(events,key,as_of,complete=complete)
