"""Catalog-backed admission for an experimental Portuguese adapter."""

import re
from collections import defaultdict

from .admission_pt import AdmissionView, Claim, read_claim
from .benchmark import Answer
from .raw_pt_benchmark import (
    NAME, PARAPHRASES, VERB_IDS, accentless, address, normalize, parse_question,
)

VERBS = {**VERB_IDS, **{verb: relation for relation, verb in PARAPHRASES.items()}}
CLAUSE = re.compile(rf"(?P<subject>{NAME}) (?P<verb>{'|'.join(VERBS)}) (?P<object>{NAME})\.")
HEDGE = re.compile(r"^(?:talvez|supostamente|provavelmente|possivelmente) ")
ALTERNATE_CHAIN = re.compile(rf"se eu acompanhar (?P<path>[^.?]+) a partir de (?P<left>{NAME}), aonde vou parar\?")


class IdentityCatalog:
    def __init__(self, entries):
        self.names = defaultdict(set)
        self.folded = defaultdict(set)
        self.codes = {}
        for name, code in entries:
            label, code = normalize(name), normalize(code)
            if not label or not code or code in self.codes:
                raise ValueError("catalog requires nonempty names and unique identifiers")
            key = address(code)
            self.names[label].add(key)
            self.folded[accentless(label)].add(key)
            self.codes[code] = key
        if any(code in self.names for code in self.codes):
            raise ValueError("an explicit code cannot also be an entity name")

    def match(self, mention):
        label = normalize(mention)
        if label in self.codes:
            key = self.codes[label]
            return key, {key}
        possible = self.folded.get(accentless(label), set())
        if len(possible) == 1 and label in self.names:
            return next(iter(possible)), possible
        return None, possible

    def resolve(self, mention):
        key, _ = self.match(mention)
        return key


def project_claim(catalog, text, witness):
    parsed = read_claim(text, witness, grammar=CLAUSE, relations=VERBS, hedge_prefix=HEDGE)
    if parsed.subject is None:
        return parsed.stance, ()
    left, possible = catalog.match(parsed.subject)
    right = catalog.resolve(parsed.value)
    if left is None or right is None:
        return "identity_pending", tuple(
            Claim(witness, "identity_pending", candidate, parsed.relation, day=parsed.day)
            for candidate in possible
        )
    claim = Claim(witness, parsed.stance, left, parsed.relation, right, parsed.day,
                  negative=parsed.negative)
    return claim.label, (claim,)


def decode_question(text, catalog):
    text = normalize(text)
    if text.startswith("pode me informar o valor "):
        text = "qual o valor " + text.removeprefix("pode me informar o valor ")
    else:
        match = ALTERNATE_CHAIN.fullmatch(text)
        if match:
            text = f"partindo de {match['left']}, siga {match['path']}. onde chega?"
    return parse_question(text, resolve_identity=catalog.resolve)


def resolve_view(view, question, catalog):
    parsed = decode_question(question, catalog)
    if parsed is None or parsed[0] not in ("chain", "current"):
        return Answer("unsupported", (), ())
    _, left, predicates = parsed
    if left is None:
        return Answer("identity_pending", (), ())
    return view.resolve(left, (predicates,) if isinstance(predicates, int) else predicates)


def prepare(catalog, records):
    labels = []
    claims = []
    for witness, text in records:
        label, evidence = project_claim(catalog, text, witness)
        labels.append(label)
        claims.extend(evidence)
    return AdmissionView(claims), labels
