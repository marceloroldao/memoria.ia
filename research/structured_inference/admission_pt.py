"""Experimental claim admission for a bounded Portuguese grammar."""

import re
from collections import defaultdict
from dataclasses import dataclass

from .benchmark import Answer, answer
from .raw_pt_benchmark import NAME, VERB_IDS, WHEN, address, engine, normalize, parse_fact

DATE_PREFIX = re.compile(rf"em ({WHEN}), (.+)")
RELATIVE_PREFIX = re.compile(
    r"(?:ontem|hoje|na última (?:segunda|terça|quarta|quinta|sexta)-feira), (.+)"
)
CLAUSE = re.compile(rf"(?P<subject>{NAME}) (?P<verb>{'|'.join(VERB_IDS)}) (?P<object>{NAME})\.")
HEDGE_PREFIX = re.compile(r"^(?:talvez|supostamente) ")
HEDGE_SUFFIX = re.compile(r" (?:segundo boatos|ao que parece|possivelmente)$")
NEGATED = frozenset({"não", "nunca", "jamais"})


@dataclass(frozen=True)
class Claim:
    witness: str
    stance: str
    subject: int | None = None
    relation: int | None = None
    value: int | None = None
    day: int | None = None
    negative: bool = False

    @property
    def label(self):
        return "undated" if self.stance == "asserted" and self.day is None else self.stance


def classify(text, witness):
    normalized = normalize(text)
    if normalized.endswith("?"):
        return Claim(witness, "question")
    if any(quote in normalized for quote in ('"', "“", "”", "«", "»")):
        return Claim(witness, "quoted")

    stamp = None
    clause = normalized
    dated = DATE_PREFIX.fullmatch(clause)
    relative = RELATIVE_PREFIX.fullmatch(clause)
    if dated:
        stamp, clause = dated.groups()
    elif relative:
        clause = relative[1]

    match = CLAUSE.fullmatch(clause)
    if not match:
        return Claim(witness, "unsupported")
    subject, verb, value = match["subject"], match["verb"], match["object"]
    uncertain = bool(HEDGE_PREFIX.search(subject) or HEDGE_SUFFIX.search(value))
    subject = HEDGE_PREFIX.sub("", subject, count=1)
    value = HEDGE_SUFFIX.sub("", value, count=1)
    words = subject.split()
    negated = words[-1] in NEGATED
    if negated:
        subject = " ".join(words[:-1])
    if not subject or not value:
        return Claim(witness, "unsupported")

    if stamp is not None:
        dated_fact = parse_fact(f"em {stamp}, {subject} {verb} {value}.", witness)
        if dated_fact is None:
            return Claim(witness, "unsupported")
        left, relation, right, day, _ = dated_fact
    else:
        left, relation, right, day = address(subject), VERB_IDS[verb], address(value), None

    stance = "uncertain" if uncertain else ("negated" if negated else "asserted")
    return Claim(witness, stance, left, relation, right, day, negative=negated)


class AdmissionView:
    def __init__(self, claims):
        confirmed = []
        self.latest = {}
        self.pending = defaultdict(list)
        for claim in claims:
            if claim.stance == "asserted" and claim.day is not None:
                key = (claim.subject, claim.relation)
                self.latest[key] = max(claim.day, self.latest.get(key, claim.day))
                confirmed.append((*key, claim.value, claim.day, claim.witness))
            elif claim.subject is not None:
                self.pending[claim.subject, claim.relation].append(claim)
        self.confirmed = engine(confirmed)

    def hop(self, node, relation):
        active = self.confirmed.hop(node, relation)
        newest = self.latest.get((node, relation))
        blocking = set()
        for claim in self.pending.get((node, relation), ()):
            if newest is None or (claim.day is not None and claim.day < newest):
                continue
            competes = (claim.value in active if claim.negative
                        else len(active) != 1 or claim.value not in active)
            if competes:
                blocking.add(claim.witness)
        return active, blocking

    def resolve(self, node, predicates):
        frontier = {node: set()}
        for predicate in predicates:
            following = defaultdict(set)
            blockers = set()
            for node, prior in frontier.items():
                values, blocking = self.hop(node, predicate)
                blockers.update(blocking)
                for value, witnesses in values.items():
                    following[value].update(prior)
                    following[value].update(witnesses)
            if blockers:
                return Answer("uncertain", (), tuple(sorted(blockers)))
            frontier = following
        return answer(frontier, (item for path in frontier.values() for item in path))
