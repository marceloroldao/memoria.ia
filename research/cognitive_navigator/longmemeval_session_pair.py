"""Paired dense vs MCN with the same session reader and read-only arithmetic audit."""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

from . import mcn_arithmetic as arithmetic
from .longmemeval_session_reader import presentations, diag, gate

SESSIONS = "2de4b283a321d2edd4fb19f7eb5f915969255172a6956df72acc7977c5b9987d"


def run(source, archive, sessions, out):
    import torch
    from .longmemeval_remainder_gate import SHA256
    from .longmemeval_retrieval_gate import flatten
    diag.verify(source,SHA256)
    diag.verify(sessions,SESSIONS)
    manifest,cases = diag.replay(archive)
    with zipfile.ZipFile(sessions) as z:
        prior = [json.loads(z.read(f"blind-{i:03d}.json")) for i in range(108)]
    state = arithmetic.restore()
    data = {r["question_id"]:r for r in json.loads(source.read_bytes())}
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    torch.manual_seed(0)
    torch.use_deterministic_algorithms(True)
    model = gate.LocalModel()
    if (model.name,model.revision) != (manifest["reader_model"],manifest["reader_revision"]):
        raise ValueError("reader changed")
    out.mkdir(parents=True,exist_ok=False)
    (out/"manifest.json").write_text(json.dumps(dict(qa=diag.ARCHIVE,sessions=SESSIONS,
        dataset=SHA256,reader=model.name,revision=model.revision,provider_calls=0,
        prompt=gate.READER_PROMPT,arithmetic=state,ids=manifest["question_ids"]),indent=2))
    rows = []
    for i,(case,old) in enumerate(zip(cases,prior,strict=True)):
        qid = case["question_id"]
        if old["question_id"]!=qid:
            raise ValueError("misaligned cases")
        entry = data[qid]
        texts,mapping,question = flatten(entry)
        outputs,tokens,checks,cache = {},{},{},{}
        for arm in gate.QA_ARMS:
            selection = case["arms"][arm]
            indices = selection["indices"]
            raw = gate.reader_payload(question,texts,indices)
            if hashlib.sha256(raw.encode()).hexdigest()!=selection["payload_sha256"]:
                raise ValueError("wrong selection")
            payload = presentations(texts,mapping,question,indices)["sessions"]
            tokens[arm] = model.count_tokens(gate.READER_PROMPT,payload)
            answer = diag.ask(model,gate.READER_PROMPT,payload,cache)
            outputs[arm] = answer
            if arm=="rare_capped" and answer!=old["outputs"]["sessions"]:
                raise ValueError("session reader replay divergence")
            sources = []
            for j in indices:
                si,ti,_ = mapping[j]
                turn = entry["haystack_sessions"][si][ti]
                sources.append((j,turn["role"],turn["content"]))
            checks[arm] = arithmetic.audit(state,entry["question"],answer or "",sources)
        row = dict(question_id=qid,abs=case["is_abstention"],outputs=outputs,tokens=tokens,audit=checks)
        rows.append(row)
        (out/f"blind-{i:03d}.json").write_text(json.dumps(row,ensure_ascii=False))
        print(i,tokens,flush=True)
    for row in rows:
        entry = data[row["question_id"]]
        row.update(question=entry["question"],reference=None if row["abs"] else entry["answer"])
    summary = {label:diag.compare(rows,*gate.QA_ARMS,abstention=flag)
               for label,flag in (("answerable",False),("abstention",True))}
    summary["arithmetic"] = {a:[(r["question_id"],r["audit"][a]) for r in rows
                                 if "computed" in r["audit"][a]] for a in gate.QA_ARMS}
    (out/"summary.json").write_text(json.dumps(summary,indent=2))
    (out/"review.jsonl").write_text("".join(json.dumps(r,ensure_ascii=False)+"\n" for r in rows))


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
