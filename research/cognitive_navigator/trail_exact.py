"""Post-hoc filter. QA archive and dataset order as in mcn_object_history_trails."""
from pathlib import Path
import json
import sys
from .mcn_reference_memory import words
from .trail_counts import summarize


def exact(rows, questions):
    for i, row in enumerate(rows):
        if row["id"] != questions[i//3][0]:
            raise ValueError("question order")
        def pairs(j):
            seq = words(questions[j][1])
            return {" ".join(pair) for pair in zip(seq,seq[1:])}
        allowed = pairs(i//3)
        yield dict(row, hits=[m for m in row["hits"] if m[2] in allowed],
                   annotated=[m for m in row["annotated"] if m[2] in allowed], control=None)


if __name__ == "__main__":
    rows = json.loads(Path(sys.argv[1]).read_text())
    raw = Path(sys.argv[2]).read_text()
    entries = json.loads(raw) if raw.lstrip().startswith("[") else map(json.loads,raw.splitlines())
    data = {r["question_id"]:r["question"] for r in entries}
    questions = [(r["id"],data[r["id"]]) for r in rows if r["arm"]=="full"]
    summarize(list(exact(rows,questions)))
