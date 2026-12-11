"""Supervised immutable revision of trace-derived goal procedures.

New patterns have host-supplied role annotations; operations are compiled from
independently scored real traces. Scoped vocabulary guards are host policy,
not learned semantics. No provider, automatic admission or source answers.
"""
import hashlib
import json
from .goal_procedures import bind,select_name,encode as encode_base
from .m1 import canonical_json
from .live_goal_protocol_ablation import score

FORMAT="mcn-adaptive-goal-v1"
ANNOTATIONS={
 "changed_vocabulary":("missing","qual é o {property} de {entity} no estado atual?","current"),
 "paraphrase_history":("history_variant","no estado {s1} da memória, investigue o {property} associado a {entity}.","explicit"),
 "paraphrase_comparison":("comparison_variant","investigue o {property} de {entity} primeiro na sequência {s1} e depois na {s2}. entregue os dois resultados nessa ordem.","explicit"),
 "paraphrase_previous":("previous_variant","consulte o {property} de {entity} na penúltima revisão do registro de propriedades.","previous"),
}

def sha(raw):return hashlib.sha256(raw).hexdigest()

def derive(entry,cutoff):
    case=entry["case"];arm=entry["arms"]["llm"]
    name,pattern,mode=ANNOTATIONS[case["name"]]
    if not arm["passed"] or arm["status"]!="selected" or not score(arm["packets"],case["goals"]):raise ValueError("unvalidated adaptation")
    b=bind(pattern,case["question"])
    if b is None:raise ValueError("annotation mismatch")
    steps=[];handles={};names={};previous=None
    for t in arm["trace"]:
        op=t["name"];a=t["args"]
        if op=="timeline":
            if mode!="previous" or a!={"registry":"property"} or previous is not None:raise ValueError("unexpected timeline")
            seqs=t["result"]["sequences"]
            if len(seqs)<2 or seqs!=sorted(set(seqs)) or seqs[-1]>cutoff:raise ValueError("invalid source history")
            previous=seqs[-2];steps.append({"op":op,"args":dict(a)});continue
        if op not in ("property_names_at","property_at") or a["entity"]!=b["entity"]:raise ValueError("unexpected source operation")
        s=a["sequence"]
        if mode=="current" and s==cutoff:ref="$current"
        elif mode=="previous" and s==previous:ref="$previous"
        elif mode=="explicit" and s==b["s1"]:ref="$s1"
        elif mode=="explicit" and s==b.get("s2"):ref="$s2"
        else:raise ValueError("source coordinate mismatch")
        args={"entity":"$entity","sequence":ref}
        if op=="property_names_at":
            names[ref]=select_name(b["property"],t["result"])
        else:
            if ref not in names or a["property"]!=names[ref]:raise ValueError("unverified source vocabulary dependency")
            args["property"]="$discovered"
            h=t["handle"]
            if h in handles:raise ValueError("duplicate source handle")
            handles[h]=(len(steps),dict(a))
        steps.append({"op":op,"args":args})
    final=[]
    for packet in arm["packets"]:
        matches=[idx for idx,a in handles.values() if packet["tool"]=="property_at" and packet["args"]==a]
        if len(matches)!=1:raise ValueError("ambiguous source selection")
        final.append(matches[0])
    return {"name":name,"pattern":pattern,"steps":steps,"final":final}

def revise(base,report,*,source_sha,host_approved=False):
    if host_approved is not True or not report.get("logical_memory_unchanged"):raise ValueError("supervision required")
    patches={}
    for entry in report["cases"]:
        if entry["case"]["name"] not in ANNOTATIONS:continue
        p=derive(entry,80)
        if p["name"] in patches:raise ValueError("duplicate adaptation")
        patches[p["name"]]=p
    if len(patches)!=len(ANNOTATIONS):raise ValueError("incomplete adaptation set")
    return {"format":FORMAT,"parent_sha":sha(encode_base(base)),"source_sha":source_sha,
            "patches":[patches[k] for k in sorted(patches)]}

def validate_revision(base,revision,report,source_sha):
    # Recompile against the immutable source archive, not merely a checksum
    # of caller-supplied instructions. Explicit host approval still assumed.
    expected=revise(base,report,source_sha=source_sha,host_approved=True)
    if canonical_json(revision)!=canonical_json(expected):raise ValueError("revision provenance mismatch")
    return expected

class AdaptiveRouter:
    def __init__(self,base,revision,report,source_sha,*,repair=True,expand=True,guard=True):
        validated=validate_revision(base,revision,report,source_sha)
        programs={p["name"]:p for p in json.loads(encode_base(base))["programs"]}
        for p in validated["patches"]:
            if p["name"]=="missing" and repair:programs[p["name"]]=p
            elif p["name"]!="missing" and expand:programs[p["name"]]=p
        self.programs=tuple(programs[k] for k in sorted(programs))
        self.guard=guard
    def run(self,question,tools):
        matches=[(p,b) for p in self.programs if (b:=bind(p["pattern"],question)) is not None]
        def fail(reason):return {"status":"unresolved","reason":reason,"packets":[],"trace":tools.trace,"provider_calls":0}
        if len(matches)!=1:return fail("unknown_goal" if not matches else "ambiguous_goal")
        p,b=matches[0];b["current"]=tools.cutoff
        if any(v>tools.cutoff for k,v in b.items() if k in ("s1","s2")):return fail("future_cutoff")
        names={};handles={};queried={}
        try:
            for idx,step in enumerate(p["steps"]):
                op=step["op"]
                a={k:b[v[1:]] if v.startswith("$") else v for k,v in step["args"].items() if k!="property"}
                if op=="timeline":
                    seqs=tools.call(op,a)["sequences"]
                    if len(seqs)<2:return fail("previous_revision_unavailable")
                    if seqs!=sorted(set(seqs)) or seqs[-1]>tools.cutoff:return fail("invalid_timeline")
                    b["previous"]=seqs[-2];continue
                key=(a["entity"],a["sequence"])
                if op=="property_names_at":
                    discovered=tools.call(op,a)
                    if self.guard and discovered["status"]!="labels_only":
                        return fail("canonical_vocabulary_unconfirmed")
                    names[key]=select_name(b["property"],discovered)
                    if key in queried and queried[key]!=names[key]:return fail("new_vocabulary_requires_replan")
                    continue
                if op=="property_at":
                    # Host guard: before EACH property coordinate check scoped
                    # label ambiguity. Existing discoveries reused per coordinate.
                    if self.guard and key not in names:
                        discovered=tools.call("property_names_at",a)
                        if discovered["status"]!="labels_only":return fail("canonical_vocabulary_unconfirmed")
                        names[key]=select_name(b["property"],discovered)
                    ref=step["args"]["property"]
                    a["property"]=names[key] if self.guard or ref=="$discovered" else b["property"]
                    queried[key]=a["property"]
                out=tools.call(op,a);handles[idx]=out["handle"]
            packets=tools.finish([handles[i] for i in p["final"]])
        except (ValueError,KeyError) as e:return fail(str(e) if str(e) in ("ambiguous_vocabulary","vocabulary_unavailable") else "procedure_contract_failed")
        return {"status":"selected","reason":"adapted_procedure_replayed","packets":packets,"trace":tools.trace,"provider_calls":0,"skill":p["name"]}
