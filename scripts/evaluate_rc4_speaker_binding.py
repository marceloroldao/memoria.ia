"""Replay the LoCoMo pilot with speaker binding and a swapped-speaker control."""

from __future__ import annotations

import argparse
from collections import Counter
from functools import lru_cache
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import sys
from unittest.mock import patch

from audit_rc4_pilot import jsonl
from diagnose_rc4_request_matching import _ENGINE_FILES, _bind_speaker


_FILES = {
    **_ENGINE_FILES,
    "compreensao_worker.py": "85424d103d1a2f27e06fb0e57be15681625221fa7b0a81e8784b83620013e94b",
    "assembly.py": "811bb2f4749710077d50cc567fff6b1eb0b329d9e5ea28e4836239681db94e3f",
    "coref_verify.py": "a9f039bf4ae19d667f9a8f8eea65f6c20f0fe7bec1fa018b100ae19011e57305",
    "compreensao_requests.jsonl": "d1a8d57d8f8658e4391cf34f57129e0b91099605b059db2c081f0489811ff5b3",
    "run-compreensao-fix.jsonl": "ce2075b074445df593ac168e82760392bf9c841c9fbdf481b7c0b9ead72bda7a",
    "teto-manifesto.json": "a0131510c78bf1dc1a57e3066642cc12ec55fbaa35721dd1c72cf2c7b217701f",
}
_ARMS = ("baseline", "source_speaker", "swapped_speaker")


def _record_result(result: dict, sessions: list, turns: list) -> dict:
    witness = result["witness"]
    return {
        "reason": result["reason"],
        "witness_session": witness["session"] if witness else None,
        "items": [
            (item["session_index"], turns[item["session_index"]][
                sessions[item["session_index"]][item["phrase"]]["turno"]
            ]["dia_id"])
            for item in result["items"]
        ],
    }


def _score(rows: dict, labels: dict) -> dict:
    counts = Counter(emissions_unanswerable=0, answerable_abstentions=0, witness_session_hits=0,
                     labelled_turn_hits=0, answerable_emitted_items=0, items_in_labelled_sessions=0)
    for key, row in rows.items():
        label = labels[key]
        if not label["answerable"]:
            counts["emissions_unanswerable"] += bool(row["items"])
            continue
        turns = set(label["evidence"])
        sessions = {int(match[1]) - 1 for turn in turns if (match := re.match(r"D(\d+):", turn))}
        counts["answerable_abstentions"] += not row["items"]
        counts["witness_session_hits"] += row["witness_session"] in sessions
        counts["labelled_turn_hits"] += any(turn in turns for _, turn in row["items"])
        counts["answerable_emitted_items"] += len(row["items"])
        counts["items_in_labelled_sessions"] += sum(session in sessions for session, _ in row["items"])
    return dict(counts)


def evaluate(lab: Path, dataset: Path) -> dict:
    for name, expected in _FILES.items():
        if hashlib.sha256((lab / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"frozen input changed: {name}")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(lab.resolve()))
    import compreensao_common as common

    common.stem = lru_cache(maxsize=16384)(common.stem)
    import triple_extractor as extractor

    extractor.verb_base = lru_cache(maxsize=16384)(extractor.verb_base)
    extractor.head_verb = lru_cache(maxsize=16384)(extractor.head_verb)
    import compreensao_worker as worker

    manifest = {
        row["key"]: row for row in json.loads((lab / "teto-manifesto.json").read_bytes())["questions"]
        if row["dataset"] == "locomo"
    }
    requests = jsonl((lab / "compreensao_requests.jsonl").read_bytes(), "question_key")
    frozen = jsonl((lab / "run-compreensao-fix.jsonl").read_bytes(), "question_key")
    keys_by_sample: dict[str, list[str]] = {}
    for key in manifest:
        keys_by_sample.setdefault(key.partition("::")[0], []).append(key)
    outputs: dict[str, dict] = {arm: {} for arm in _ARMS}
    labels = {}
    data_hashes = {}
    original_coreference = worker.resolve_pronouns_in_triples

    for sample, keys in sorted(keys_by_sample.items()):
        data = (dataset / "locomo" / "conversations" / f"{sample}.json").read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if any(digest != manifest[key]["question_file_sha256"] for key in keys):
            raise ValueError("conversation does not match the frozen manifest")
        data_hashes[sample] = digest
        record = json.loads(data)
        conversation = record["conversation"]
        sessions = worker.load_locomo_sessions(record)
        turns = [conversation[f"session_{i + 1}"] for i in range(len(sessions))]
        label_by_key = {f"{sample}::{row['question']}": row for row in record["qa"]}
        if set(label_by_key) != set(keys):
            raise ValueError("conversation questions do not match the frozen manifest")
        cache_keys = [(sample, i) for i in range(len(sessions))]
        a, b = conversation["speaker_a"], conversation["speaker_b"]
        token_maps = {
            "source_speaker": {a: common.tokenize(a), b: common.tokenize(b)},
            "swapped_speaker": {a: common.tokenize(b), b: common.tokenize(a)},
        }

        def bind(triples: list, links: list) -> list:
            bound = []
            for triple in original_coreference(triples, links):
                turn = turns[triple["session"]][triple["turn"]]
                tokens = names.get(turn["speaker"])
                if tokens and not any(mark in turn["text"] for mark in ('"', '“', '”')):
                    triple = _bind_speaker(triple, tokens)
                bound.append(triple)
            return bound

        for arm in _ARMS:
            names = token_maps.get(arm, {})
            resolver = bind if names else original_coreference
            with patch.object(worker, "resolve_pronouns_in_triples", resolver):
                for key in sorted(keys):
                    row = requests[key]
                    result = worker.verify_question(
                        manifest[key]["question_text"], sessions, row["request"],
                        coref_by_session=row.get("coref_by_session"), cache_keys=cache_keys,
                    )
                    outputs[arm][key] = _record_result(result, sessions, turns)

        for key, label in label_by_key.items():
            answerable = label["category"] != 5
            if answerable != manifest[key]["answerable"]:
                raise ValueError("label answerability disagrees with the manifest")
            labels[key] = {"answerable": answerable, "evidence": label.get("evidence", [])}

    baseline = outputs["baseline"]
    if len(labels) != 357 or sum(label["answerable"] for label in labels.values()) != 275:
        raise ValueError("incorrect LoCoMo pilot coverage")
    if any(frozen[key]["abstained"] == bool(row["items"]) or frozen[key]["reason"] != row["reason"]
           for key, row in baseline.items()):
        raise ValueError("baseline does not reproduce frozen LoCoMo abstentions and reasons")
    results = {}
    for arm, output in outputs.items():
        digest = hashlib.sha256(json.dumps(output, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        results[arm] = {
            **_score(output, labels),
            "gained_emissions": sum(bool(row["items"]) and not baseline[key]["items"] for key, row in output.items()),
            "lost_emissions": sum(not row["items"] and bool(baseline[key]["items"]) for key, row in output.items()),
            "selected_evidence_sha256": digest,
        }
    return {"questions": 357, "answerable": 275, "unanswerable": 82,
            "nltk_version": version("nltk"), "dataset_sha256": data_hashes, "arms": results}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab-directory", required=True, type=Path)
    parser.add_argument("--dataset-directory", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.lab_directory, args.dataset_directory), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
