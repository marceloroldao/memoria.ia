"""Compare admission states and response exactness on raw Portuguese cases."""

import argparse
import hashlib
import json
import random
import sys
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from bdr.atomic import AtomicBDR, DurabilityMode

from .admission_pt import AdmissionView, classify
from .benchmark import Answer, answer, query
from .raw_pt_benchmark import address, engine, parse_fact, parse_question

SEEDS = range(20400, 20464)


def fixture(seed):
    rng = random.Random(seed)
    a, b, c, d, e = [f"Nó Íris {tag}" for tag in rng.sample(range(1000, 9999), 5)]
    old = date(2026, 1, 1) + timedelta(days=rng.randrange(250))
    day_before = old - timedelta(days=1)
    new = old + timedelta(days=rng.randrange(1, 20))
    direct = f"Qual o valor atual de localização para {a}?"
    chain = f"Partindo de {a}, siga conexão e localização. Onde chega?"
    observed = ("old", f"Em {old}, {a} fica em {b}.", "asserted")
    resolved = answer([address(b)], ["old"])
    none = answer([], [])
    pending = Answer("uncertain", (), ("update",))
    cases = {
        "canonical": ([observed], direct, resolved),
        "new_negation": ([observed, ("update", f"Em {new}, {a} não fica em {b}.", "negated")],
                         direct, pending),
        "old_negation": ([observed, ("update", f"Em {day_before}, {a} não fica em {b}.", "negated")],
                         direct, resolved),
        "prefix_hedge": ([observed, ("update", f"Em {new}, talvez {a} fica em {c}.", "uncertain")],
                         direct, pending),
        "suffix_hedge": ([observed, ("update", f"Em {new}, {a} fica em {c} segundo boatos.", "uncertain")],
                         direct, pending),
        "question": ([observed, ("update", f"Em {new}, {a} fica em {c}?", "question")],
                     direct, resolved),
        "quotation": ([observed, ("update", f'Em {new}, alguém disse “{a} fica em {c}”.', "quoted")],
                      direct, resolved),
        "relative_conflict": ([observed, ("update", f"Na última segunda-feira, {a} fica em {c}.", "undated")],
                              direct, pending),
        "relative_agreement": ([observed, ("update", f"Ontem, {a} fica em {b}.", "undated")],
                               direct, resolved),
        "dated_conflict": ([observed, ("update", f"Em {old}, {a} fica em {c}.", "asserted")],
                           direct, answer([address(b), address(c)], ["old", "update"])),
        "negation_other_value": ([observed, ("update", f"Em {new}, {a} não fica em {c}.", "negated")],
                                 direct, resolved),
        "invalid_date": ([observed, ("update", f"Em 31/02/2026, {a} fica em {c}.", "unsupported")],
                         direct, resolved),
        "hypothesis_only": ([("update", f"Em {new}, supostamente {a} fica em {c}.", "uncertain")],
                            direct, none),
        "pending_chain": (
            [("ab", f"Em {old}, {a} conecta-se a {b}.", "asserted"),
             ("ac", f"Em {old}, {a} conecta-se a {c}.", "asserted"),
             ("bd", f"Em {old}, {b} fica em {d}.", "asserted"),
             ("cd", f"Em {old}, {c} fica em {d}.", "asserted"),
             ("update", f"Ontem, {c} fica em {e}.", "undated")],
            chain, pending,
        ),
    }
    for rows, _, _ in cases.values():
        rng.shuffle(rows)
    return cases


def evaluate(worlds, read):
    scores = {arm: defaultdict(Counter) for arm in ("previous", "admission")}
    classifications = Counter()
    trace = hashlib.sha256()
    for seed, cases in worlds.items():
        payload = json.loads(read(str(seed)))
        for name, (rows, _, expected) in cases.items():
            labels = {witness: label for witness, _, label in rows}
            records, question = payload[name]
            claims = [classify(text, witness) for witness, text in records]
            classified = AdmissionView(claims)
            previous = [(fact, labels[witness]) for witness, text in records
                        if (fact := parse_fact(text, witness)) is not None]
            kind, subject, selector = parse_question(question)
            prior_answer = query(engine([fact for fact, _ in previous]), kind, subject, selector)
            current_answer = classified.resolve(subject, (selector,) if isinstance(selector, int) else selector)
            for claim in claims:
                classifications["correct"] += claim.label == labels[claim.witness]
                classifications["total"] += 1
            for arm, actual in (("previous", prior_answer), ("admission", current_answer)):
                row = scores[arm][name]
                row["total"] += 1
                row["exact"] += actual == expected
                row["wrong_singleton"] += actual.status == "resolved" and actual != expected
            scores["previous"][name]["false_admissions"] += sum(label != "asserted" for _, label in previous)
            scores["admission"][name]["false_admissions"] += sum(
                claim.label == "asserted" and labels[claim.witness] != "asserted" for claim in claims
            )
            trace.update(repr((name, claims, prior_answer, current_answer)).encode())
    return {"classification": classifications, "scores": scores, "trace_sha256": trace.hexdigest()}


def run(library):
    worlds = {seed: fixture(seed) for seed in SEEDS}
    envelopes = {
        str(seed): json.dumps({name: ([(witness, text) for witness, text, _ in rows], question)
                              for name, (rows, question, _) in cases.items()},
                             ensure_ascii=False, sort_keys=True).encode()
        for seed, cases in worlds.items()
    }
    baseline = evaluate(worlds, envelopes.__getitem__)
    with TemporaryDirectory() as directory:
        db = AtomicBDR.open(Path(directory), library_path=library)
        try:
            if not db.put_many(envelopes, durability=DurabilityMode.BATCH_SYNC).durable:
                raise RuntimeError("BDR did not acknowledge the raw envelope log")
        finally:
            db.close()
        db = AtomicBDR.open(Path(directory), library_path=library)
        try:
            if any(db.get(key) != expected for key, expected in envelopes.items()):
                raise RuntimeError("raw input changed after BDR reopen")
            if evaluate(worlds, db.get) != baseline:
                raise RuntimeError("admission or resolution changed after BDR reopen")
        finally:
            db.close()
    return {"seeds": list(SEEDS), "bdr_reopen_verified": True, **baseline}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--library", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    def block_socket(event, _args):
        if event.startswith("socket."):
            raise RuntimeError("network access is disabled during the benchmark")

    sys.addaudithook(block_socket)
    args.output.write_text(json.dumps(run(args.library.resolve()), indent=2) + "\n",
                           encoding="utf-8")


if __name__ == "__main__":
    main()
