#!/usr/bin/env python3
"""LongMemEval evidence-recall pilot for Memoria.ia RC4 (not a QA score).

The memory receives only chronological dialogue turns and the question, never
answer/session/turn labels. Uses one fresh state per item. No LLM or answer
model is called. The official QA evaluator belongs to a separate later stage.
"""
import argparse
import hashlib
import json
import statistics
import subprocess
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace


def replay(item, memory):
    sessions = list(zip(item["haystack_session_ids"], item["haystack_dates"],
                        item["haystack_sessions"], strict=True))
    if len({sid for sid, _, _ in sessions}) != len(sessions):
        raise ValueError("duplicate session IDs")
    # The public formats use lexically sortable YYYY/MM/DD timestamps.
    sessions.sort(key=lambda row: row[1])
    origin = {}
    turns = edges = parsed_turns = 0
    t0 = time.perf_counter()
    for sid, date, messages in sessions:
        for index, message in enumerate(messages):
            turns += 1
            # Do not forward has_answer, expected answer, or question type.
            result = memory.ingest(role=message["role"], text=message["content"],
                                   session_id=sid, timestamp=date, order=turns)
            edges += len(result.relations)
            parsed_turns += bool(result.relations)
            for mid in result.memory_ids:
                loc = (sid, index)
                if mid in origin and origin[mid] != loc:
                    raise RuntimeError("memory ID collision between distinct turns")
                origin[mid] = loc
    ingest_ms = (time.perf_counter() - t0) * 1000
    t0 = time.perf_counter()
    result = memory.resolve(query=item["question"], session_id=None)
    resolve_ms = (time.perf_counter() - t0) * 1000
    # Audit only actual returned IDs; never expand context with gold labels.
    ids = set(result.memory_ids)
    for row in result.relations:
        if row.get("memory_id"):
            ids.add(row["memory_id"])
    for row in result.provenance:
        for key in ("memory_id", "ultimate_source_memory_id"):
            if row.get(key):
                ids.add(row[key])
    located = {origin[mid] for mid in ids if mid in origin}
    retrieved_sessions = {sid for sid, _ in located}
    # Gold is first accessed AFTER retrieval. Used only for scoring.
    gold_sessions = set(item["answer_session_ids"])
    gold_turns = {(sid, index) for sid, _, messages in sessions
                  for index, message in enumerate(messages) if message.get("has_answer") is True}
    gold_session_recall = (len(retrieved_sessions & gold_sessions) / len(gold_sessions)
                           if gold_sessions else None)
    gold_turn_recall = len(located & gold_turns) / len(gold_turns) if gold_turns else None
    return {
        "question_id": item["question_id"],
        "question_type": item["question_type"],
        "is_abstention": item["question_id"].endswith("_abs"),
        "question": item["question"],
        "question_date": item["question_date"],
        "status": result.status,
        "context": result.selected_context,
        "returned_ids": sorted(ids),
        "unmapped_id_count": len(ids - origin.keys()),
        "retrieved_sessions": sorted(retrieved_sessions),
        "retrieved_turns": sorted(located),
        "session_recall": gold_session_recall,
        "turn_recall": gold_turn_recall,
        "all_evidence_sessions": gold_session_recall == 1.0 if gold_sessions else None,
        "all_evidence_turns": gold_turn_recall == 1.0 if gold_turns else None,
        "turns_ingested": turns,
        "turns_with_relations": parsed_turns,
        "relations_ingested": edges,
        "context_utf8_bytes": len(result.selected_context.encode("utf-8")),
        "ingest_ms": ingest_ms,
        "resolve_ms": resolve_ms,
    }


def summarize(rows):
    def mean(key, selected):
        vals = [r[key] for r in selected if r.get(key) is not None]
        return statistics.mean(vals) if vals else None
    def group(selected):
        valid = [r for r in selected if "error" not in r]
        times = sorted(r["resolve_ms"] for r in valid)
        return {"n": len(selected), "errors": len(selected)-len(valid),
                "unresolved": sum(r["status"] == "UNRESOLVED" for r in valid),
                "session_recall": mean("session_recall", valid),
                "turn_recall": mean("turn_recall", valid),
                "all_evidence_sessions": mean("all_evidence_sessions", valid),
                "all_evidence_turns": mean("all_evidence_turns", valid),
                "mean_context_utf8_bytes": mean("context_utf8_bytes", valid),
                "mean_ingest_ms": mean("ingest_ms", valid),
                "resolve_p50_ms": statistics.median(times) if times else None,
                "resolve_p95_ms": times[max(0, (95*len(times)+99)//100-1)] if times else None}
    types = defaultdict(list)
    for r in rows:
        types["abstention" if r["is_abstention"] else r["question_type"]].append(r)
    return {"overall": group(rows), "by_type": {k: group(v) for k, v in sorted(types.items())}}


def self_test():
    class FakeMemory:
        def __init__(self):
            self.seen = []
        def ingest(self, **kwargs):
            assert set(kwargs) == {"role", "text", "session_id", "timestamp", "order"}
            self.seen.append(kwargs)
            return SimpleNamespace(memory_ids=(str(kwargs["order"]),), relations=())
        def resolve(self, **kwargs):
            assert kwargs == {"query": "What changed?", "session_id": None}
            assert [x["text"] for x in self.seen] == ["old", "new"]
            return SimpleNamespace(status="HIT", memory_ids=("2",), selected_context="new",
                                   relations=(), provenance=())
    item = {"question_id": "fixture", "question_type": "knowledge-update",
            "question": "What changed?", "question_date": "2025/01/03",
            "answer": "must not be used", "haystack_session_ids": ["new", "old"],
            "haystack_dates": ["2025/01/02", "2025/01/01"],
            "haystack_sessions": [[{"role": "user", "content": "new", "has_answer": True}],
                                  [{"role": "user", "content": "old"}]],
            "answer_session_ids": ["new"]}
    memory = FakeMemory()
    row = replay(item, memory)
    assert row["session_recall"] == row["turn_recall"] == 1.0
    assert row["all_evidence_turns"] is True
    # Changing annotations cannot affect replay/query. Scores must change only afterwards.
    item["answer_session_ids"] = ["old"]
    item["haystack_sessions"][0][0].pop("has_answer")
    item["haystack_sessions"][1][0]["has_answer"] = True
    again = replay(item, FakeMemory())
    assert again["returned_ids"] == row["returned_ids"]
    assert again["session_recall"] == again["turn_recall"] == 0.0
    assert summarize([row, again])["overall"]["turn_recall"] == 0.5
    print("PASS: chronological replay, gold-label isolation, ID mapping and aggregation")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--dataset", type=Path)
    p.add_argument("--native-lib", type=Path)
    p.add_argument("--output", type=Path)
    p.add_argument("--ids", type=Path, help="optional frozen newline-delimited pilot IDs")
    args = p.parse_args()
    if args.self_test:
        self_test()
        return
    if not (args.dataset and args.native_lib and args.output):
        p.error("--dataset, --native-lib and --output are required")
    from memoria_resolutiva.native_conversation import NativeConversationService
    raw = args.dataset.read_bytes()
    dataset = json.loads(raw)
    if len({i["question_id"] for i in dataset}) != len(dataset):
        raise ValueError("duplicate question IDs")
    if args.ids:
        selected = set(args.ids.read_text().split())
        dataset = [i for i in dataset if i["question_id"] in selected]
        if not selected or len(dataset) != len(selected):
            raise ValueError("pilot IDs not found or empty")
    if args.output.exists():
        raise FileExistsError(args.output)
    args.output.mkdir(parents=True)
    rows = []
    with (args.output / "retrieval.jsonl").open("x", encoding="utf-8") as f:
        for i, item in enumerate(dataset):
            try:
                with tempfile.TemporaryDirectory(prefix="memia-lme-") as tmp:
                    state = Path(tmp)
                    memory = NativeConversationService(library_path=args.native_lib.resolve(),
                                                        data_dir=state, organization_id="lme-isolated")
                    try:
                        row = replay(item, memory)
                        memory.flush()
                    finally:
                        memory.close()
                    row["state_bytes"] = sum(p.stat().st_size for p in state.rglob("*") if p.is_file())
            except Exception as exc:
                row = {"question_id": item["question_id"], "question_type": item["question_type"],
                       "is_abstention": item["question_id"].endswith("_abs"),
                       "error": type(exc).__name__ + ": " + str(exc)}
            rows.append(row)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{i+1}/{len(dataset)}: {row['question_id']} {row.get('status', 'ERROR')}", flush=True)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    report = {"metric_kind": "retrieval_only_not_QA", "dataset_sha256": hashlib.sha256(raw).hexdigest(),
              "native_lib_sha256": hashlib.sha256(args.native_lib.read_bytes()).hexdigest(),
              "git_commit": commit, "question_ids": [i["question_id"] for i in dataset],
              "runtime": "native", "summary": summarize(rows)}
    (args.output / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    if any("error" in row for row in rows):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
