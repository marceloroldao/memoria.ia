"""Aggregate one vote per question. Usage: python -m research.cognitive_navigator.trail_counts trails.json"""
import json
import sys
from pathlib import Path


def summarize(rows):
    arms = ("full", "dense14", "rare_capped")
    groups = {arm: {} for arm in arms}
    for row in rows:
        group = groups[row["arm"]]
        if row["id"] in group or not all(hit in row["hits"] for hit in row["annotated"]):
            raise ValueError("duplicate case or ungrounded annotation")
        group[row["id"]] = row
    ids = set(groups["full"])
    if len(ids) != 108 or any(set(group) != ids for group in groups.values()):
        raise ValueError("misaligned cases")
    for qid in ids:
        if len({g[qid]["abs"] for g in groups.values()}) != 1:
            raise ValueError("inconsistent stratum")
    for abstain in (False, True):
        cases = {i for i in ids if groups["full"][i]["abs"] is abstain}
        print("abstention",abstain,len(cases))
        for key in ("hits","annotated","control"):
            if key == "control" and rows[0][key] is None:
                continue
            full,dense,mcn = [{i for i in cases if g[i][key]} for g in groups.values()]
            print(key,"full dense mcn",len(full),len(dense),len(mcn),
                  "full only",len(full-dense-mcn),"dense vs mcn only",
                  sorted(dense-mcn),sorted(mcn-dense),"outside full",sorted((dense|mcn)-full))


if __name__ == "__main__":
    summarize(json.loads(Path(sys.argv[1]).read_text()))
