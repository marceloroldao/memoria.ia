"""Compare predicate and role projections against the same frozen witness triples."""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import sys

from audit_rc4_pilot import DATASETS, jsonl, partition


_ENGINE_FILES = {
    "compreensao_common.py": "7c28d5a817109c4403c3557f0709c6670ab9f0ab44a58808c6a16bbc44e366eb",
    "compreensao_schema.json": "b343d024c841d2b972dc818fef359e59157717bdba2e00a85a3fa65754964891",
    "paraphrase_verify.py": "a351d6b38ef23bd3c86b56bca0ce5faba995df99b5169f9fee88f4660c313ddc",
    "triple_extractor.py": "0e3a7a68faedbeb7bd1cb3446c3dff674e18f4bd91215845b57b7ab888528b27",
    "verb_lexicon.json": "3b44bcbe6ccc6b7e0357597b75a600c27549dfda35f8bdbd21dba04600be792c",
}
_ARMS = ("automatic", "annotated_predicate", "annotated_roles", "annotated_both")


def _annotated_relation(annotation: dict) -> dict | None:
    roles = annotation["papeis"]
    if (set(roles) != {"S", "O"} or annotation["escopo_temporal"] is not None
            or annotation["condicao"] is not None or annotation["exclusao"]):
        return None
    predicate = annotation["predicado_superficie"] or annotation["predicado"].replace("-", " ")
    return {"S": roles["S"], "P": predicate, "O": roles["O"]}


def diagnose(directory: Path) -> dict:
    for filename, expected in _ENGINE_FILES.items():
        if hashlib.sha256((directory / filename).read_bytes()).hexdigest() != expected:
            raise ValueError(f"frozen matcher file changed: {filename}")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(directory.resolve()))
    from compreensao_common import validate_request
    from paraphrase_verify import match_triple, predicate_heads
    from triple_extractor import extract_passages

    digests = {}

    def read(filename: str) -> bytes:
        data = (directory / filename).read_bytes()
        digests[filename] = hashlib.sha256(data).hexdigest()
        return data

    records = json.loads(read("teto-manifesto.json"))["questions"]
    manifest = {row["key"]: row for row in records}
    annotations = jsonl(read("teto-anotacoes-completo.jsonl"), "key")
    requests = jsonl(read("compreensao_requests.jsonl"), "question_key")
    if len(records) != 407 or len(manifest) != 407 or not manifest.keys() == annotations.keys() == requests.keys():
        raise ValueError("unexpected frozen manifest coverage")

    totals = {dataset: Counter({arm: 0 for arm in _ARMS}) for dataset in DATASETS}
    for key, row in manifest.items():
        annotation, request_row = annotations[key], requests[key]
        if not row["dataset"] == annotation["dataset"] == request_row["dataset"]:
            raise ValueError("dataset differs from the frozen manifest")
        if not row["answerable"] or not partition(annotation).startswith("representable_"):
            continue
        counts = totals[row["dataset"]]
        counts["complete_representable"] += 1
        automatic = request_row["request"]
        reference = _annotated_relation(annotation["pedido"])
        if reference is None or not validate_request(automatic)[0]:
            counts["excluded_from_pairing"] += 1
            continue
        if not validate_request({"relation": reference})[0]:
            counts["excluded_from_pairing"] += 1
            continue
        counts["paired"] += 1
        passages = [dict(witness, turno=witness["frase"], papel_turno="unresolved")
                    for witness in annotation["testemunhas"]]
        triples = extract_passages(passages)["triples"]
        counts["any_extracted_triple"] += bool(triples)
        base = automatic["relation"]
        paraphrases = automatic.get("paraphrases") or {}
        for name, relation in (("automatic", base), ("annotated", reference)):
            head, variants = predicate_heads(relation, paraphrases)
            counts[f"{name}_verb_head_overlap"] += any(
                (verb := triple["p"].split(" ")[0]) == head or verb in variants for triple in triples
            )
            request = dict(automatic, relation=relation)
            counts[f"{name}_roles_and_polarity_only"] += any(
                match_triple(request, triple, paraphrases, ablate="no-predicate")["matched"]
                for triple in triples
            )
        relations = (
            base,
            dict(base, P=reference["P"]),
            dict(base, S=reference["S"], O=reference["O"]),
            reference,
        )
        matches = []
        for arm, relation in zip(_ARMS, relations, strict=True):
            request = dict(automatic, relation=relation)
            matched = any(match_triple(request, triple, paraphrases)["matched"] for triple in triples)
            counts[arm] += matched
            matches.append(matched)
        counts["any_arm"] += any(matches)
        counts["only_after_request_swap"] += not matches[0] and any(matches[1:])
        counts["baseline_lost_after_both_swaps"] += matches[0] and not matches[-1]
    return {
        "datasets": totals,
        "input_sha256": digests,
        "engine_sha256": _ENGINE_FILES,
        "nltk_version": version("nltk"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab-directory", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(diagnose(args.lab_directory), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
