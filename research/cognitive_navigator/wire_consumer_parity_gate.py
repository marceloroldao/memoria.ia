"""M14.19: actual research consumer parity and wire-format cost."""
from collections import defaultdict
from time import perf_counter_ns,process_time_ns
from statistics import median
from random import Random
from hashlib import sha256
from pathlib import Path
import json,gc,tracemalloc
from .factorial_witness_sharing_gate import factorial,encode,decode
from .conservative_abstention_gate import prune_metadata
from .generic_domain_propagation_gate import prune
from .generic_constraint_graph_gate import resolve,build_index,expand,independent,status
from .local_support_selection_gate import wide_fixture,random_fixture,WIDE_KINDS,KINDS,PROFILES
from .latest_slot_recovery_gate import core,projection
from .conjunctive_goals_gate import SharedExplorer
from .global_conjunctive_budget_gate import CUTOFF
from .budgeted_route_discovery_gate import LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL
from .typed_endpoint_discovery_gate import reference_active

PROTOCOL="mcn-wire-consumer-parity-v1"
SEEDS=(141907,141919)
CAPS=(4,1024)
MODES=("baseline_flat","shared_flat","shared_table")
REPEATS=3

def encode_table(out):
    # Stable traversal, intern by live identity; no persistent identity assumptions.
    table=[];ids={};bindings=[]
    for key,fs in sorted(out.items()):
        refs=[]
        for f in fs:
            ident=id(f)
            if ident not in ids:
                ids[ident]=len(table)
                table.append(sorted(list(v) if isinstance(v,tuple) else v for v in f))
            refs.append(ids[ident])
        bindings.append([list(key),refs])
    return json.dumps({"v":1,"f":table,"b":bindings},separators=(",",":"))

def decode_table(blob,n,e):
    obj=json.loads(blob)
    if type(obj) is not dict or set(obj)!={"v","f","b"} or type(obj["v"]) is not int or obj["v"]!=1:raise ValueError("version")
    if type(obj["f"]) is not list or type(obj["b"]) is not list:raise ValueError("shape")
    table=[]
    for f in obj["f"]:
        if type(f) is not list or not f:raise ValueError("factor")
        vals=[]
        for v in f:
            if isinstance(v,str):vals.append(v)
            elif isinstance(v,list) and v and all(isinstance(x,str) for x in v):vals.append(tuple(v))
            else:raise ValueError("member")
        if len(set(vals))!=len(vals):raise ValueError("duplicate member")
        table.append(frozenset(vals))
    out={}
    for b in obj["b"]:
        if not isinstance(b,list) or len(b)!=2:raise ValueError("binding")
        k,refs=b
        if not isinstance(k,list) or len(k)!=n or not all(isinstance(x,str) for x in k):raise ValueError("key")
        if not isinstance(refs,list) or len(refs)!=n+e or not all(type(i) is int and 0<=i<len(table) for i in refs):raise ValueError("reference")
        key=tuple(k)
        if key in out:raise ValueError("duplicate key")
        fs=tuple(table[i] for i in refs)
        if any(not all(isinstance(x,tuple) for x in f) for f in fs[:n]) or any(not all(isinstance(x,str) for x in f) for f in fs[n:]):raise ValueError("factor role")
        out[key]=fs
    return out

def run(mode,parts,edges,ix):
    if mode=="baseline_flat":
        filtered,_=prune(parts,edges,ix);out,_=resolve(filtered,edges,ix)
    else:
        filtered,_,arcs,counts,_=prune_metadata(parts,edges,ix)
        out,_=factorial(filtered,edges,ix,arcs,counts,True,True)
    blob=encode_table(out) if mode=="shared_table" else encode(out)
    received=decode_table(blob,len(parts),len(edges)) if mode=="shared_table" else decode(blob)
    return out,blob,received

def reject_bad(blob,n,e):
    obj=json.loads(blob)
    bad=[{**obj,"v":2}]
    if obj["b"]:
        k,refs=obj["b"][0]
        bad.extend([{**obj,"b":[[k,[len(obj["f"])]+refs[1:]]]},
                    {**obj,"b":[obj["b"][0],obj["b"][0]]},
                    {**obj,"b":[[k,refs[:-1]]]}])
    for o in bad:
        try:decode_table(json.dumps(o),n,e)
        except ValueError:pass
        else:raise AssertionError("accepted invalid packet")
    return len(bad)

def case(rows,roots,edges,seed,kind,cid):
    active=projection(core(rows));adj=defaultdict(list)
    for x in active:adj[x.subject].append(x)
    for es in adj.values():es.sort(key=lambda x:x.evidence_id)
    ix=build_index((x.subject,x.predicate,x.object,x.evidence_id) for x in active)
    ref=[reference(rows,s,CUTOFF,TRANSIT,TERMINAL,LIMIT) for s in roots]
    records=[(r["subject"],r["predicate"],r["object"],r["id"]) for r in reference_active(rows,CUTOFF)]
    full,_=independent(ref,edges,records);expected={k for k,_ in full}
    exs=[SharedExplorer(adj,s) for s in roots];prev=0;rr=[]
    for cap in CAPS:
        packets=[x.advance(cap-prev) for x in exs];prev=cap
        parts=[p["proofs"] for p in packets];complete=all(p["complete"] for p in packets)
        partial={(key,fs) for key,fs in full if all((key[i],fs[i]) in parts[i] for i in range(len(roots)))}
        base,flat,_=run("baseline_flat",parts,edges,ix)
        assert expand(base)==partial and status(base,complete) in ("incomplete",status(expected,True))
        metrics={};rejected=0
        for mode in MODES:
            out,blob,recv=run(mode,parts,edges,ix)
            assert out==recv==base and expand(recv)==partial and status(recv,complete)==status(base,complete)
            if mode!="shared_table":assert blob==flat
            else:
                assert encode_table(recv)==blob
                rejected=reject_bad(blob,len(parts),len(edges))
            metrics[mode]={"bytes":len(blob.encode()),"wall":[],"cpu":[]}
            del out,blob,recv
        rng=Random(seed*1000003+cid*97+cap)
        gc.collect();enabled=gc.isenabled();gc.disable()
        try:
            for rep in range(REPEATS):
                order=list(MODES);rng.shuffle(order)
                for mode in order:
                    t=perf_counter_ns();p=process_time_ns();out,blob,recv=run(mode,parts,edges,ix)
                    cpu=process_time_ns()-p;wall=perf_counter_ns()-t
                    assert out==recv==base
                    metrics[mode]["wall"].append(wall);metrics[mode]["cpu"].append(cpu)
                    del out,blob,recv
        finally:
            if enabled:gc.enable()
        order=list(MODES);rng.shuffle(order)
        for mode in order:
            gc.collect();tracemalloc.start()
            try:
                start,_=tracemalloc.get_traced_memory();tracemalloc.reset_peak()
                out,blob,recv=run(mode,parts,edges,ix);_,peak=tracemalloc.get_traced_memory()
            finally:tracemalloc.stop()
            assert out==recv==base
            metrics[mode]["peak"]=max(0,peak-start);del out,blob,recv
        rr.append(dict(case=cid,kind=kind,seed=seed,cap=cap,complete=complete,bindings=len(base),rejected=rejected,metrics=metrics))
    assert complete and set(base)==expected and expand(base)==full and [x.proofs for x in exs]==ref
    return rr

def summarize(rows):
    s={}
    for mode in MODES:
        ms=[r["metrics"][mode] for r in rows]
        s[mode]=dict(bytes=sum(x["bytes"] for x in ms),wall_ns=median([sum(x["wall"][i] for x in ms) for i in range(REPEATS)]),
                     cpu_ns=median([sum(x["cpu"][i] for x in ms) for i in range(REPEATS)]),peak_bytes=max(x["peak"] for x in ms))
    return s

def main():
    rows=[];i=0
    for seed in SEEDS:
        for n in (3,):
            for w in (4,8):
                for kind in WIDE_KINDS:
                    i+=1;rows+=case(*wide_fixture(seed,n,w,kind),seed,kind,i)
            for profile in PROFILES:
                for kind in KINDS:
                    i+=1;rows+=case(*random_fixture(seed,n,profile,kind),seed,kind,i)
    assert i==44 and len(rows)==88
    s={k:summarize(v) for k,v in {"all":rows,"wide":[r for r in rows if r["kind"] in WIDE_KINDS],"random":[r for r in rows if r["kind"] in KINDS]}.items()}
    a=s["all"];b=a["baseline_flat"];z=a["shared_table"]
    gate=dict(correctness=True,wire_roundtrip=True,invalid_packets=True,
        wire_bytes=z["bytes"]<=.7*b["bytes"],wall=z["wall_ns"]<=.95*b["wall_ns"],
        stratum_wall=all(s[k]["shared_table"]["wall_ns"]<=1.02*s[k]["baseline_flat"]["wall_ns"] for k in ("wide","random")),
        peak=z["peak_bytes"]<=1.05*b["peak_bytes"])
    print(json.dumps(dict(protocol=PROTOCOL,source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),cases=i,checkpoints=len(rows),
        provider_calls=0,unsafe=0,rejected=sum(r["rejected"] for r in rows),summary=s,gate=gate,pass_gate=all(gate.values()),rows=rows),sort_keys=True))
if __name__=="__main__":main()
