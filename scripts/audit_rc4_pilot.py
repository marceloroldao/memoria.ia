"""Audit the RC4 pilot artifacts without emitting per-question data."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path


DATASETS = {"longmemeval_s": (47, 44), "locomo": (275, 211)}
NEGATIVE_CASES = {"pred": 20, "roles": 20, "neg": 19, "data": 20}
_MONTHS = {
    name: i for i, name in enumerate(
        "January February March April May June July August September October November December".split(), 1
    )
}


def jsonl(data: bytes, field: str) -> dict[str, dict]:
    rows = [json.loads(line) for line in data.splitlines() if line.strip()]
    indexed = {row[field]: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError(f"duplicate identifiers for {field}")
    return indexed


def partition(row: dict) -> str:
    complete_history = row["prova_haystack"] == "completa"
    complete_top8 = row["prova_top8"] == "completa"
    if complete_top8 and not complete_history:
        raise ValueError("complete top-eight proof missing from full history")
    if not complete_history:
        return "absent_or_incomplete"
    if row["representabilidade"] != "representavel":
        return "complete_not_representable"
    return "representable_top8" if complete_top8 else "representable_history_only"


def _calendar_date(value: str) -> date | None:
    parts = value.replace(",", "").rsplit(maxsplit=3)[-3:]
    if len(parts) != 3:
        return None
    first, second, year = parts
    month, day = (first, second) if first in _MONTHS else (second, first)
    try:
        return date(int(year), _MONTHS[month], int(day))
    except (KeyError, ValueError):
        return None


def audit_session_dates(dataset_directory: Path, manifest: dict, annotations: dict) -> dict:
    """Check role, session provenance, and date type of the six frozen cases."""
    checked: dict[str, dict] = {}
    counts: Counter[str] = Counter()
    for key, row in annotations.items():
        if row["dataset"] != "locomo" or row["regra_em_falta"] != "resolucao-de-data-da-sessao":
            continue
        sample = key.partition("::")[0]
        source = (dataset_directory / "locomo" / "conversations" / f"{sample}.json").read_bytes()
        if hashlib.sha256(source).hexdigest() != manifest[key]["question_file_sha256"]:
            raise ValueError("session-date dataset does not match the frozen manifest")
        if sample not in checked:
            checked[sample] = json.loads(source)
        record = checked[sample]
        conversation = record["conversation"]
        question, = (q for q in record["qa"] if q["question"] == manifest[key]["question_text"])
        evidence_ids = set(question.get("evidence", []))
        evidence = [
            (int(name.removeprefix("session_")) - 1, conversation.get(f"{name}_date_time", ""), turn)
            for name, turns in conversation.items()
            if name.startswith("session_") and isinstance(turns, list)
            for turn in turns if turn.get("dia_id") in evidence_ids
        ]
        counts["cases"] += 1
        if not evidence_ids or {turn["dia_id"] for _, _, turn in evidence} != evidence_ids:
            counts["missing_labelled_turn"] += 1
            continue
        if any(index not in manifest[key]["session_indices"] for index, _, _ in evidence):
            counts["labelled_session_outside_top8"] += 1
        if any(_calendar_date(timestamp) is None for _, timestamp, _ in evidence):
            counts["missing_or_invalid_session_timestamp"] += 1
            continue
        subject = {name.casefold() for name in row["pedido"]["papeis"]["S"]}
        if subject and any(turn["speaker"].casefold() not in subject for _, _, turn in evidence):
            counts["labelled_speaker_mismatch"] += 1
            continue
        if row["pedido"]["variavel"] == "quando":
            counts["event_time_needs_separate_proof"] += 1
            continue
        requested = _calendar_date(row["pedido"].get("escopo_temporal") or "")
        if requested is None or any(_calendar_date(timestamp) != requested for _, timestamp, _ in evidence):
            counts["session_date_mismatch"] += 1
            continue
        if any(turn.get("blip_caption") or turn.get("img_url") for _, _, turn in evidence):
            counts["dated_media_turn_with_matching_speaker"] += 1
            same_session_media = {
                turn["dia_id"] for index, _, labelled in evidence
                for turn in conversation[f"session_{index + 1}"]
                if turn["speaker"] == labelled["speaker"] and (turn.get("blip_caption") or turn.get("img_url"))
            }
            if same_session_media - evidence_ids:
                counts["other_media_from_same_speaker_and_session"] += 1
        else:
            counts["dated_turn_with_matching_speaker"] += 1
    return dict(counts)


def audit(directory: Path, dataset_directory: Path | None = None) -> dict:
    digests: dict[str, str] = {}

    def read(name: str) -> bytes:
        data = (directory / name).read_bytes()
        digests[name] = hashlib.sha256(data).hexdigest()
        return data

    questions = json.loads(read("teto-manifesto.json"))["questions"]
    manifest = {row["key"]: row for row in questions}
    annotations = jsonl(read("teto-anotacoes-completo.jsonl"), "key")
    requests = jsonl(read("compreensao_requests.jsonl"), "question_key")
    first_run = read("run-compreensao-fix.jsonl")
    second_run = read("run-compreensao-fix-2.jsonl")
    run = jsonl(first_run, "question_key")
    if len(questions) != 407 or len(manifest) != 407:
        raise ValueError("expected exactly 407 unique questions in the manifest")
    if not manifest.keys() == annotations.keys() == requests.keys() == run.keys():
        raise ValueError("manifest, annotations, requests and run disagree on coverage")
    for key, record in manifest.items():
        if any(rows[key]["dataset"] != record["dataset"] for rows in (annotations, requests, run)):
            raise ValueError("dataset disagrees with the manifest")
        if run[key]["answerable"] != record["answerable"]:
            raise ValueError("run answerability disagrees with the manifest")

    matches = {key for key, row in run.items() if not row["abstained"]}
    answerable = {key for key, row in manifest.items() if row["answerable"]}
    if len(answerable) != 322:
        raise ValueError("expected exactly 322 answerable questions")
    by_dataset = {}
    for dataset, (denominator, gate_minimum) in DATASETS.items():
        keys = {key for key in answerable if manifest[key]["dataset"] == dataset}
        if len(keys) != denominator:
            raise ValueError(f"incorrect answerable denominator for {dataset}")
        counts = Counter(partition(annotations[key]) for key in keys)
        ceiling = counts["representable_top8"] + counts["representable_history_only"]
        by_dataset[dataset] = {
            "answerable": denominator,
            "partition": dict(counts),
            "history_ceiling": ceiling,
            "g2_minimum": gate_minimum,
            "history_ceiling_meets_g2": ceiling >= gate_minimum,
            "emissions": len(matches & keys),
        }

    negative_cases = {}
    for variant, expected in NEGATIVE_CASES.items():
        rows = jsonl(read(f"run-teto-vazio2-{variant}.jsonl"), "question_key")
        if len(rows) != expected or not rows.keys() <= manifest.keys():
            raise ValueError(f"incorrect counter-test coverage for {variant}")
        paths = sorted((directory / f"teto-vazio2-{variant}").glob("compreensao_*.json"))
        contexts = [json.loads(path.read_bytes()) for path in paths]
        by_key = {context["question_key"]: context for context in contexts}
        if len(contexts) != expected or by_key.keys() != rows.keys():
            raise ValueError(f"run and context identifiers disagree for {variant}")
        for key, row in rows.items():
            items = by_key[key]["items"]
            if not isinstance(items, list) or bool(items) == row["abstained"]:
                raise ValueError(f"run and context output disagree for {variant}")
        negative_cases[variant] = {
            "cases": expected,
            "emissions": sum(not row["abstained"] for row in rows.values()),
        }
    report = {
        "questions": len(manifest),
        "by_dataset": by_dataset,
        "raw_g1_emissions": len(matches - answerable),
        "raw_g1_denominator": len(manifest) - len(answerable),
        "g5_abstentions": len(answerable - matches),
        "g5_denominator": len(answerable),
        "recorded_runs_byte_identical": first_run == second_run,
        "recorded_counter_tests": negative_cases,
        "sha256": digests,
    }
    if dataset_directory is not None:
        report["annotated_session_date_diagnostic"] = audit_session_dates(dataset_directory, manifest, annotations)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab-directory", required=True, type=Path)
    parser.add_argument("--dataset-directory", type=Path, help="Original split dataset for the session-date diagnostic")
    args = parser.parse_args()
    print(json.dumps(audit(args.lab_directory, args.dataset_directory), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
