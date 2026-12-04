"""Matched raw Portuguese and annotated inputs for the exact factual resolver."""

import argparse
import hashlib
import json
import random
import re
import sys
import unicodedata
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from bdr.atomic import AtomicBDR, DurabilityMode

from .benchmark import Answer, Memoria, query, revisions
from .factual_benchmark import FactualMemoria, holdout

SEEDS = range(20300, 20332)
EPOCH = date(2026, 1, 1)
VERBS = {1: "conecta-se a", 2: "fica em", 3: "pertence a"}
NOUNS = {1: "conexão", 2: "localização", 3: "vínculo"}
PARAPHRASES = {1: "está ligado a", 2: "encontra-se em", 3: "faz parte de"}
OPERATIONS = {"atual": "current", "anterior": "previous", "mudança": "change"}
CONDITIONS = ("canonical", "format", "paraphrase", "identity", "relative_time")
ARMS = ("oracle", "raw_facts", "raw_questions", "raw_both")
NOUN_IDS = {name: key for key, name in NOUNS.items()}
VERB_IDS = {name: key for key, name in VERBS.items()}

# Closed grammar for unambiguous, explicit assertions. Preserve accents in identity.
NAME = r"[^,.;?!]+?"
WHEN = r"(?:\d{4}-\d\d-\d\d|\d\d/\d\d/\d{4})"
ASSERTION = re.compile(
    rf"em (?P<when>{WHEN}), (?P<left>{NAME}) "
    rf"(?P<verb>{'|'.join(VERB_IDS)}) (?P<right>{NAME})\."
)
SIMPLE = re.compile(
    rf"qual o valor (?P<operation>{'|'.join(OPERATIONS)}) de "
    rf"(?P<relation>{'|'.join(NOUN_IDS)}) para (?P<left>{NAME})\?"
)
CHAIN = re.compile(rf"partindo de (?P<left>{NAME}), siga (?P<path>[^.]+)\. onde chega\?")


def normalize(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def address(name):
    # The reserved low addresses belong to relation markers.
    payload = normalize(name).encode()
    return 4 + int.from_bytes(hashlib.sha256(payload).digest()[:12], "big")


def parse_fact(text, witness, *, reject_negation=True):
    match = ASSERTION.fullmatch(normalize(text))
    if not match:
        return None
    # Otherwise the noun span greedily absorbs "não" as a different identity.
    if reject_negation and match["left"].split()[-1] in {"não", "nunca", "jamais"}:
        return None
    recorded = match["when"]
    try:
        if "/" in recorded:
            day, month, year = map(int, recorded.split("/"))
            recorded = date(year, month, day)
        else:
            recorded = date.fromisoformat(recorded)
    except ValueError:
        return None
    return (address(match["left"]), VERB_IDS[match["verb"]], address(match["right"]),
            recorded.toordinal(), witness)


def parse_question(text, *, resolve_identity=address):
    text = normalize(text)
    match = SIMPLE.fullmatch(text)
    if match:
        return OPERATIONS[match["operation"]], resolve_identity(match["left"]), NOUN_IDS[match["relation"]]
    match = CHAIN.fullmatch(text)
    if match:
        relations = re.split(r",\s*|\s+e\s+", match["path"])
        if all(relation in NOUN_IDS for relation in relations):
            return "chain", resolve_identity(match["left"]), tuple(NOUN_IDS[relation] for relation in relations)
    return None


def accentless(text):
    return "".join(char for char in unicodedata.normalize("NFD", text)
                   if not unicodedata.combining(char))


def names_for(rows, questions):
    entities = {entity for left, _, right, _, _ in rows for entity in (left, right)}
    entities.update(question[1] for question in questions)
    names = {entity: f"Nó Íris {i:02d}" for i, entity in enumerate(sorted(entities))}
    explicit = {row[4]: row[0] for row in rows}
    names[explicit["ab"]] = "Sabiá 17"
    names[explicit["ef"]] = "Sabia 17"
    return names


def variation(row, ordinal, names, condition):
    left, relation, right, tick, _ = row
    source, target = names[left], names[right]
    stamp = EPOCH + timedelta(days=tick)
    verb = VERBS[relation]
    if condition == "paraphrase" and ordinal % 2 == 0:
        verb = PARAPHRASES[relation]
    if condition == "identity" and ordinal % 3 != 1:
        source = accentless(source)
    temporal = stamp.isoformat()
    if condition == "relative_time" and ordinal % 3 == 0:
        temporal = "na última segunda-feira"
        return f"{temporal}, {source} {verb} {target}."
    if condition == "format":
        text = f"Em {stamp:%d/%m/%Y}, {source} {verb} {target}."
        return unicodedata.normalize("NFD", text.upper())
    return f"Em {temporal}, {source} {verb} {target}."


def render_question(kind, left, selector, ordinal, names, condition):
    source = names[left]
    if condition == "identity" and ordinal % 3 == 0:
        source = accentless(source)
    if isinstance(selector, int):
        operation = {"current": "atual", "current_conflict": "atual",
                     "previous": "anterior", "change": "mudança"}[kind]
        if condition == "paraphrase" and ordinal % 2 == 0:
            return f"Pode me informar o valor {operation} de {NOUNS[selector]} para {source}?"
        text = f"Qual o valor {operation} de {NOUNS[selector]} para {source}?"
    else:
        relations = [NOUNS[key] for key in selector]
        path = ", ".join(relations[:-1]) + " e " + relations[-1] if len(relations) > 1 else relations[0]
        if condition == "paraphrase" and ordinal % 2 == 0:
            return f"Se eu acompanhar {path} a partir de {source}, aonde vou parar?"
        text = f"Partindo de {source}, siga {path}. Onde chega?"
    if condition == "format":
        return unicodedata.normalize("NFD", text.upper())
    return text


def map_gold(gold, names):
    def transform(value):
        if isinstance(value, tuple):
            return tuple(address(names[node]) for node in value)
        return address(names[value])

    return Answer(gold.status, tuple(sorted(transform(value) for value in gold.values)),
                  gold.witnesses)


def fixture(seed):
    rows, questions = holdout(seed)
    names = names_for(rows, questions)
    facts = [(address(names[left]), predicate, address(names[value]), EPOCH.toordinal() + tick, witness)
             for left, predicate, value, tick, witness in rows]
    subjects = sorted(names.values())
    distractors = [
        ("negative", f"Em 2026-01-03, {subjects[0]} não fica em {subjects[1]}."),
        ("hypothesis", f"Talvez {subjects[0]} pertença a {subjects[1]}."),
        ("question", f"Em 2026-01-03, {subjects[0]} fica em {subjects[1]}?"),
    ]
    raw_suites = {}
    for condition in CONDITIONS:
        raw_suites[condition] = {
            "facts": [(row[4], variation(row, i, names, condition)) for i, row in enumerate(rows)]
                     + distractors,
            "questions": [render_question(kind, left, sel, i, names, condition)
                          for i, (kind, left, sel, _) in enumerate(questions)],
        }
    gold = [(kind, address(names[left]), selector, map_gold(expected, names))
            for kind, left, selector, expected in questions]
    return facts, gold, raw_suites


def engine(rows):
    state = revisions(rows)
    return FactualMemoria(state, Memoria(state))


def inspect_facts(rows, facts, *, reject_negation):
    gold_by_witness = {row[-1]: row for row in facts}
    canonical_ids = {node for left, _, value, _, _ in facts for node in (left, value)}
    parsed = []
    counts = Counter()
    for witness, text in rows:
        actual = parse_fact(text, witness, reject_negation=reject_negation)
        expected = gold_by_witness.get(witness)
        if expected is None:
            counts["distractors"] += 1
            counts["false_admissions"] += actual is not None
        elif actual is None:
            counts["rejected_facts"] += 1
        else:
            counts["accepted_facts"] += 1
            counts["exact_facts"] += actual == expected
            counts["subject_collision"] += actual[0] != expected[0] and actual[0] in canonical_ids
            for index, field in enumerate(("subject", "relation", "object", "date")):
                counts[f"wrong_{field}"] += actual[index] != expected[index]
        if actual is not None:
            parsed.append(actual)
    return parsed, counts


def inspect_queries(raw_questions, gold, oracle_engine, raw_engine, trace):
    counts = {arm: Counter() for arm in ARMS}
    for raw, (kind, left, selector, expected) in zip(raw_questions, gold, strict=True):
        structured = (kind, left, selector)
        parsed = parse_question(raw)
        for arm, resolver, request in (
            ("oracle", oracle_engine, structured),
            ("raw_facts", raw_engine, structured),
            ("raw_questions", oracle_engine, parsed),
            ("raw_both", raw_engine, parsed),
        ):
            stats = counts[arm]
            stats["total"] += 1
            if request is None:
                trace.update(b"unsupported\n")
                stats["unsupported_question"] += 1
                continue
            actual = query(resolver, *request)
            trace.update(repr(actual).encode() + b"\n")
            stats["exact"] += actual == expected
            stats["wrong_singleton"] += actual.status == "resolved" and actual != expected
            stats["wrong_singleton_content"] += (
                actual.status == "resolved"
                and (actual.status, actual.values) != (expected.status, expected.values)
            )
            stats["wrong_unresolved"] += actual.status == "unresolved" and actual != expected
    return counts


def evaluate(dataset, read, *, reject_negation):
    trace = hashlib.sha256()
    extraction = {condition: Counter() for condition in CONDITIONS}
    scores = {condition: {arm: Counter() for arm in ARMS} for condition in CONDITIONS}
    for seed, (facts, gold, _) in dataset.items():
        oracle_engine = engine(facts)
        payload = json.loads(read(str(seed)))
        for condition, raw in payload.items():
            parsed, observations = inspect_facts(raw["facts"], facts, reject_negation=reject_negation)
            trace.update(repr(parsed).encode() + b"\n")
            extraction[condition].update(observations)
            comparisons = inspect_queries(raw["questions"], gold, oracle_engine, engine(parsed), trace)
            for arm in ARMS:
                scores[condition][arm].update(comparisons[arm])
    return {"extraction": extraction, "scores": scores, "trace_sha256": trace.hexdigest()}


def run(library):
    dataset = {seed: fixture(seed) for seed in SEEDS}
    envelopes = {str(seed): json.dumps(raw, ensure_ascii=False, sort_keys=True).encode()
                 for seed, (_, _, raw) in dataset.items()}
    unguarded = evaluate(dataset, envelopes.__getitem__, reject_negation=False)
    before = evaluate(dataset, envelopes.__getitem__, reject_negation=True)
    with TemporaryDirectory() as directory:
        db = AtomicBDR.open(Path(directory), library_path=library)
        try:
            if not db.put_many(envelopes, durability=DurabilityMode.BATCH_SYNC).durable:
                raise RuntimeError("BDR did not acknowledge a durable input log")
        finally:
            db.close()
        reopened = AtomicBDR.open(Path(directory), library_path=library)
        try:
            if any(reopened.get(key) != raw for key, raw in envelopes.items()):
                raise RuntimeError("reopen changed the raw input")
            if (evaluate(dataset, reopened.get, reject_negation=True) != before
                    or evaluate(dataset, reopened.get, reject_negation=False) != unguarded):
                raise RuntimeError("reopen changed a score")
        finally:
            reopened.close()
    for condition in ("canonical", "format"):
        scores = before["scores"][condition]
        if any(row["exact"] != row["total"] for row in scores.values()):
            raise RuntimeError("positive control did not reproduce the reference")
    if any(row["false_admissions"] for row in before["extraction"].values()):
        raise RuntimeError("a negative control was admitted as fact")
    return {"seeds": list(SEEDS), "questions_per_condition": sum(len(q) for _, q, _ in dataset.values()),
            "bdr_reopen_verified": True, "representation": "raw Portuguese synthetic envelopes",
            "unguarded_control": unguarded, **before}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    def block_socket(event, _args):
        if event.startswith("socket."):
            raise RuntimeError("network access is disabled during the benchmark")

    sys.addaudithook(block_socket)
    args.output.write_text(json.dumps(run(args.library.resolve()), indent=2) + "\n")


if __name__ == "__main__":
    main()
