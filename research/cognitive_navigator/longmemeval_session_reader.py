"""Same verified MCN turns, two controlled changes to reader presentation."""
import json
import hashlib
from pathlib import Path
import sys
from . import longmemeval_reader_diagnostic as diag

gate = diag.gate


def presentations(texts, mapping, question, indices):
    order = sorted(indices)
    if len(set(order)) != len(order) or any(j < 0 or j >= len(texts) for j in order):
        raise ValueError("invalid evidence indices")
    groups = []
    last_session = None
    for j in order:
        session = mapping[j][0]
        header, sep, body = texts[j].partition("\n")
        date, mark, role = header.removeprefix("Session date: ").rpartition(". Speaker: ")
        if not sep or not mark or role not in ("assistant.", "user.") or not date:
            raise ValueError("unknown header")
        if session != last_session:
            groups.append({"date":date, "turns":[]})
            last_session = session
        if groups[-1]["date"] != date:
            raise ValueError("inconsistent date")
        groups[-1]["turns"].append({role[:-1]:body})
    rebuilt = [f"Session date: {g['date']}. Speaker: {role}.\n{body}"
               for g in groups for turn in g["turns"] for role,body in turn.items()]
    if rebuilt != [texts[j] for j in order]:
        raise ValueError("lossy grouping")
    return {name:json.dumps({"evidence":evidence,"question":question},ensure_ascii=False)
            for name,evidence in (("last",rebuilt),("sessions",groups))}


def run(source, archive, out):
    import torch
    from .longmemeval_remainder_gate import SHA256
    from .longmemeval_retrieval_gate import flatten
    diag.verify(source, SHA256)
    manifest, cases = diag.replay(archive)
    data = {r["question_id"]:r for r in json.loads(source.read_bytes())}
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    torch.manual_seed(0)
    torch.use_deterministic_algorithms(True)
    model = gate.LocalModel()
    if (model.name,model.revision) != (manifest["reader_model"],manifest["reader_revision"]):
        raise ValueError("reader changed")
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(dict(archive=diag.ARCHIVE, dataset=SHA256,
        prompt=gate.READER_PROMPT, reader=model.name, revision=model.revision, provider_calls=0,
        ids=manifest["question_ids"], primary="sessions vs last"),indent=2))
    rows = []
    for i,case in enumerate(cases):
        qid = case["question_id"]
        texts, mapping, question = flatten(data[qid])
        base = case["arms"]["rare_capped"]
        old = gate.reader_payload(question,texts,base["indices"])
        if hashlib.sha256(old.encode()).hexdigest() != base["payload_sha256"]:
            raise ValueError("replay mismatch")
        outputs = {"original":base["hypothesis"]}
        tokens = {"original":base["reader_tokens"]}
        for name,payload in presentations(texts,mapping,question,base["indices"]).items():
            tokens[name] = model.count_tokens(gate.READER_PROMPT,payload)
            outputs[name] = diag.ask(model,gate.READER_PROMPT,payload,{})
        row = dict(question_id=qid,abs=case["is_abstention"],outputs=outputs,tokens=tokens)
        rows.append(row)
        (out/f"blind-{i:03d}.json").write_text(json.dumps(row,ensure_ascii=False))
        print(i,tokens,flush=True)
    for row in rows:
        entry = data[row["question_id"]]
        row["question"] = entry["question"]
        row["reference"] = None if row["abs"] else entry["answer"]
    pairs = [("last","sessions"),("original","last"),("original","sessions")]
    summary = {key:[diag.compare(rows,a,b,abstain) for a,b in pairs]
               for key,abstain in (("answerable",False),("abstention",True))}
    common = [r for r in rows if None not in r["outputs"].values()]
    summary["common_cases"] = len(common)
    summary["tokens_on_common_cases"] = {k:sum(r["tokens"][k] for r in common)
                                         for k in ("original","last","sessions")}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    (out/"review.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows))
    print(json.dumps(summary))


def self_test():
    texts = ["Session date: Monday. Speaker: user.\nA\nB",
             "Session date: Monday. Speaker: assistant.\nC",
             "Session date: Monday. Speaker: user.\nD"]
    mapping = [(0,0,"a"),(0,1,"a"),(1,0,"b")]
    variants = presentations(texts,mapping,"Q",[2,0,1])
    assert json.loads(variants["last"])["evidence"] == texts
    grouped = json.loads(variants["sessions"])
    assert list(grouped) == ["evidence","question"]
    assert len(grouped["evidence"]) == 2
    assert grouped["evidence"][0]["turns"] == [{"user":"A\nB"},{"assistant":"C"}]
    for invalid in ([1,1],[-1],[3]):
        try:
            presentations(texts,mapping,"Q",invalid)
        except ValueError:
            continue
        raise AssertionError("invalid index accepted")
    print("PASS: lossless grouping, same-date sessions, role and scope")


if __name__ == "__main__":
    if sys.argv[1] == "self-test":
        self_test()
    else:
        run(*map(Path,sys.argv[1:]))
