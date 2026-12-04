"""Test catalog-backed admission and ambiguity with reserved Portuguese inputs."""

import argparse
import hashlib
import json
import random
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from bdr.atomic import AtomicBDR, DurabilityMode

from .admission_pt import AdmissionView, classify
from .benchmark import Answer, answer
from .identity_pt import IdentityCatalog, prepare, resolve_view
from .raw_pt_benchmark import address, parse_question

SEEDS = range(20500, 20564)


def fixture(seed):
    rng = random.Random(seed)
    tags = rng.sample(range(1000, 9999), 6)
    a, b, c, d = (f"Nó Íris {tag}" for tag in tags[:4])
    x, y = f"Sabiá {tags[4]}", f"Sabia {tags[4]}"
    registry = [(name, f"equip-{tags[i]}") for i, name in enumerate((a, b, c, d, x, y))]
    code = dict(registry)
    key = {name: address(value) for name, value in registry}
    then = date(2026, 1, 2) + timedelta(days=rng.randrange(250))
    later = then + timedelta(days=rng.randrange(1, 20))
    direct = f"Qual o valor atual de localização para {a}?"
    observed = ("old", f"Em {then}, {a} fica em {b}.", "asserted")
    resolved = answer([key[b]], ["old"])
    pending = Answer("uncertain", (), ("new",))
    identity = Answer("identity_pending", (), ())
    cases = {
        "canonical": ([observed], direct, resolved),
        "unicode": ([(observed[0], unicodedata.normalize("NFD", observed[1].upper()), "asserted")],
                    direct, resolved),
        "assertion_paraphrase": ([("old", f"Em {then}, {a} encontra-se em {b}.", "asserted")],
                                 direct, resolved),
        "question_paraphrase": ([observed], f"Pode me informar o valor atual de localização para {a}?", resolved),
        "probable": ([observed, ("new", f"Em {later}, provavelmente {a} fica em {c}.", "uncertain")],
                     direct, pending),
        "unrecognized_modifier": ([observed, ("new", f"Em {later}, aparentemente {a} fica em {c}.",
                                               "identity_pending")], direct, resolved),
        "unregistered_value": ([observed, ("new", f"Em {later}, {a} fica em Local Novo.", "identity_pending")],
                               direct, pending),
        "unknown_question": ([observed], "Qual o valor atual de localização para Local Novo?", identity),
        "access_by_code": ([("old", f"Em {then}, {code[x]} fica em {code[b]}.", "asserted")],
                           f"Qual o valor atual de localização para {code[x]}?", resolved),
        "bare_ambiguous_name": ([("old", f"Em {then}, {code[x]} fica em {b}.", "asserted")],
                                f"Qual o valor atual de localização para {x}?", identity),
        "bare_ambiguous_update": (
            [("old", f"Em {then}, {code[x]} fica em {b}.", "asserted"),
             ("new", f"Em {later}, {y} fica em {c}.", "identity_pending")],
            f"Qual o valor atual de localização para {code[x]}?", pending),
        "unique_accent_damage": ([observed, ("new", f"Em {later}, {a.replace('Í', 'I')} fica em {c}.",
                                             "identity_pending")], direct, pending),
        "dated_conflict": ([observed, ("new", f"Em {then}, {a} fica em {c}.", "asserted")],
                           direct, answer([key[b], key[c]], ["old", "new"])),
        "older_negation": ([observed, ("new", f"Em {then - timedelta(days=1)}, {a} não fica em {b}.", "negated")],
                           direct, resolved),
        "pending_chain": (
            [("ac", f"Em {then}, {a} está ligado a {c}.", "asserted"),
             ("ad", f"Em {then}, {a} está ligado a {d}.", "asserted"),
             ("cb", f"Em {then}, {c} encontra-se em {b}.", "asserted"),
             ("db", f"Em {then}, {d} encontra-se em {b}.", "asserted"),
             ("new", f"Ontem, {d} fica em {x}.", "identity_pending")],
            f"Se eu acompanhar conexão e localização a partir de {a}, aonde vou parar?", pending),
        "unsupported_question": ([observed], f"Diga onde fica {a} de qualquer maneira.", Answer("unsupported", (), ())),
    }
    for rows, _, _ in cases.values():
        rng.shuffle(rows)
    return registry, cases


def canonical_values(prior, registry):
    name_ids = {address(name): address(code) for name, code in registry}
    values = tuple(sorted({name_ids.get(value, value) for value in prior.values}))
    return Answer(prior.status, values, prior.witnesses)


def evaluate(worlds, read):
    scores = {arm: defaultdict(Counter) for arm in ("previous", "catalog")}
    trace = hashlib.sha256()
    for seed, (_, expected_cases) in worlds.items():
        payload = json.loads(read(str(seed)))
        registry = payload["registry"]
        catalog = IdentityCatalog(registry)
        for case, (gold_rows, _, gold) in expected_cases.items():
            rows, question = payload["cases"][case]
            expected = {witness: label for witness, _, label in gold_rows}
            previous_claims = [classify(text, witness) for witness, text in rows]
            parsed = parse_question(question)
            prior = Answer("unsupported", (), ())
            if parsed:
                _, left, links = parsed
                prior = AdmissionView(previous_claims).resolve(left, (links,) if isinstance(links, int) else links)
                prior = canonical_values(prior, registry)
            view, labels = prepare(catalog, rows)
            candidate = resolve_view(view, question, catalog)
            trace.update(repr((case, labels, prior, candidate)).encode())
            for arm, actual, observed in (
                ("previous", prior, [claim.label for claim in previous_claims]),
                ("catalog", candidate, labels),
            ):
                stats = scores[arm][case]
                stats["total"] += 1
                stats["exact"] += actual == gold
                stats["wrong_singleton"] += actual.status == "resolved" and actual != gold
                for (witness, _), label in zip(rows, observed, strict=True):
                    stats["events"] += 1
                    stats["label_exact"] += label == expected[witness]
                    stats["false_admissions"] += label == "asserted" and expected[witness] != "asserted"
    return {"scores": scores, "trace_sha256": trace.hexdigest()}


def run(library):
    worlds = {seed: fixture(seed) for seed in SEEDS}
    envelopes = {
        str(seed): json.dumps({"registry": registry,
                             "cases": {name: ([(witness, text) for witness, text, _ in rows], question)
                                       for name, (rows, question, _) in cases.items()}},
                              ensure_ascii=False, sort_keys=True).encode()
        for seed, (registry, cases) in worlds.items()
    }
    baseline = evaluate(worlds, envelopes.__getitem__)
    with TemporaryDirectory() as folder:
        db = AtomicBDR.open(Path(folder), library_path=library)
        try:
            if not db.put_many(envelopes, durability=DurabilityMode.BATCH_SYNC).durable:
                raise RuntimeError("BDR did not acknowledge the catalog and input log")
        finally:
            db.close()
        db = AtomicBDR.open(Path(folder), library_path=library)
        try:
            if any(db.get(key) != expected for key, expected in envelopes.items()):
                raise RuntimeError("catalog or input changed after BDR reopen")
            if evaluate(worlds, db.get) != baseline:
                raise RuntimeError("classification or response changed after BDR reopen")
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
