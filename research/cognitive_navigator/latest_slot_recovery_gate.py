"""M13.13: sufficient compact recovery basis, without deleting archival evidence."""
from collections import defaultdict
from copy import deepcopy
from random import Random
import json
from memoria_resolutiva.evidence_core import EvidenceCore
from .append_dependency_reuse_gate import observe,CAP,CUTOFF
from .budgeted_route_discovery_gate import Explorer,fixture,LIMIT
from .variable_route_discovery_gate import reference,TRANSIT,TERMINAL

PROTOCOL="mcn-latest-slot-recovery-v1"
SEEDS=range(141301,141305)
WIDTHS=(4,24)
REGIMES=("stable","historical","conflict","mixed")
STEPS=12

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")

class Basis:
    """Retain every witness at the latest visible epoch of each slot.
    Suppressed conflicts are retained; future/foreign rows remain archival.
    Fixed explicit cutoff and canonical opaque identifiers only.
    """
    def __init__(self):
        self.slots={};self.next_seq=0
    def append(self,rows):
        for r in rows:
            i=self.next_seq;self.next_seq+=1
            if r["namespace"]!="main" or r["epoch"]>CUTOFF:continue
            key=(r["subject"],r["predicate"]);epoch=r["epoch"]
            prior=self.slots.get(key)
            if prior is None or epoch>prior[0]:self.slots[key]=(epoch,[(i,deepcopy(r))])
            elif epoch==prior[0]:prior[1].append((i,deepcopy(r)))
    def rows(self):
        return [r for _,r in sorted((pair for _,items in self.slots.values() for pair in items),key=lambda x:x[0])]
    def encode(self):
        return dict(next_seq=self.next_seq,slots=[[s,p,epoch,[[i,r] for i,r in items]] for (s,p),(epoch,items) in sorted(self.slots.items())])
    @classmethod
    def decode(cls,data):
        x=cls();x.next_seq=data["next_seq"]
        seen=set()
        for s,p,epoch,items in data["slots"]:
            assert (s,p) not in x.slots and items
            pairs=[]
            for i,r in items:
                assert type(i)==int and 0<=i<x.next_seq and i not in seen
                assert (r["subject"],r["predicate"],r["epoch"],r["namespace"])==(s,p,epoch,"main") and epoch<=CUTOFF
                seen.add(i);pairs.append((i,r))
            x.slots[(s,p)]=(epoch,pairs)
        assert x.encode()==data
        return x

def core(rows):
    c=EvidenceCore()
    for r in rows:observe(c,r)
    return c

def projection(c):
    return sorted(c.active_edges(namespace="main",epoch=CUTOFF),key=lambda e:e.evidence_id)

def case(seed,width,regime):
    initial,source,cutoff=fixture(seed,"convergent",width);assert cutoff==CUTOFF
    rng=Random(seed*31+width*7+REGIMES.index(regime))
    def token():return "extra"+format(rng.getrandbits(64),"016x")
    rows=[]
    if regime!="stable":
        # Historical observations, including obsolete terminal and transit rows.
        for r in initial:
            if r["namespace"]=="main":
                for _ in range(4 if regime=="historical" else 2):
                    rows.append(dict(r,id=token(),epoch=0,object=token()))
    rows+=deepcopy(initial)
    basis=Basis();basis.append(rows)
    archive_ids={r["id"] for r in rows};assert len(archive_ids)==len(rows)
    leaf=next(r["subject"] for r in initial if r["predicate"]==TERMINAL and r["namespace"]=="main")
    terminal=next(r["object"] for r in initial if r["subject"]==leaf and r["predicate"]==TERMINAL and r["namespace"]=="main")
    latest=terminal
    m=dict(cases=1,checks=0,updates=0,full_rows=0,basis_rows=0,full_visible_rows=0,
           basis_bytes=0,full_bytes=0,exact_projection=0,exact_conflicts=0,exact_packets=0,
           exact_proofs=0,conflicted_snapshots=0,archive_rows=0,negative_controls=0)
    for step in range(STEPS+1):
        if step:
            batch=[]
            def add(s,p,o,epoch=1,ns="main"):
                batch.append(dict(subject=s,predicate=p,object=o,epoch=epoch,namespace=ns,id=token()))
            if regime=="stable":
                # Same-epoch duplicate witnesses must never be compacted away.
                add(leaf,TERMINAL,terminal)
                add(token(),"mentions",token())
            elif regime=="historical":
                add(leaf,TERMINAL,token(),0)
                add(source,"connected_to",token(),0)
            elif regime=="conflict":
                phase=(step-1)%4
                if step==1:add(leaf,TERMINAL,token(),1)
                elif step==2:
                    latest=token();add(leaf,TERMINAL,latest,2)
                elif step==3:add(leaf,TERMINAL,latest,2)
                elif step==4:add(leaf,TERMINAL,token(),0)
                elif step==5:add(leaf,TERMINAL,token(),2)
                elif step==6:
                    latest=token();add(leaf,TERMINAL,latest,3)
                elif step==7:add(leaf,TERMINAL,latest,3)
                elif step==8:add(leaf,TERMINAL,token(),1)
                elif phase==0:add(leaf,TERMINAL,token(),3)
                else:add(leaf,TERMINAL,token(),0)
                add(token(),"mentions",token())
            else:
                phase=(step-1)%4
                if phase==0:add(leaf,TERMINAL,token(),4)
                elif phase==1:add(leaf,TERMINAL,token(),1,"other")
                elif phase==2:add(source,"mentions",token())
                else:add(leaf,TERMINAL,token(),0)
                add(token(),"connected_to",token())
            for r in batch:
                assert r["id"] not in archive_ids;archive_ids.add(r["id"])
            basis.append(batch);rows.extend(deepcopy(batch));m["updates"]+=1
        # Simulated compact recovery from canonical bytes; archival rows kept
        # separately and used only by the audit/control, never compact recovery.
        raw=canonical(basis.encode());basis=Basis.decode(json.loads(raw))
        compact=basis.rows();full=core(rows);small=core(compact)
        fa=projection(full);sa=projection(small)
        assert fa==sa;m["exact_projection"]+=1
        fc=full.conflicts(namespace="main",epoch=CUTOFF)
        sc=small.conflicts(namespace="main",epoch=CUTOFF)
        assert fc==sc;m["exact_conflicts"]+=1
        m["conflicted_snapshots"]+=int(bool(fc))
        f=Explorer(fa,source);s=Explorer(sa,source)
        f.advance(CAP);s.advance(CAP)
        assert f.packet()==s.packet() and f.frames==s.frames;m["exact_packets"]+=1
        s.advance(100000)
        assert s.packet()["complete"] and s.proofs==reference(rows,source,CUTOFF,TRANSIT,TERMINAL,LIMIT)
        m["exact_proofs"]+=1;m["checks"]+=1
        m["full_rows"]+=len(rows);m["basis_rows"]+=len(compact)
        m["full_visible_rows"]+=sum(r["namespace"]=="main" and r["epoch"]<=CUTOFF for r in rows)
        m["basis_bytes"]+=len(raw);m["full_bytes"]+=len(canonical(rows))
        if regime=="conflict" and step==1:
            # Active-only recovery loses the suppressed conflicting slot.
            active_ids={e.evidence_id for e in fa}
            wrong=core([r for r in rows if r["id"] in active_ids])
            late=dict(subject=leaf,predicate=TERMINAL,object=token(),epoch=0,namespace="main",id=token())
            observe(wrong,late);observe(full,late)
            assert projection(wrong)!=projection(full)
            m["negative_controls"]+=1
    assert basis.next_seq==len(rows)==len(archive_ids)
    m["archive_rows"]=len(rows)
    return m

def main():
    groups=defaultdict(list)
    for seed in SEEDS:
        for width in WIDTHS:
            for regime in REGIMES:groups[regime].append(case(seed,width,regime))
    def summarize(rs):return {k:sum(x[k] for x in rs) for k in rs[0]}
    summary={k:summarize(v) for k,v in groups.items()}
    summary["all"]=summarize([x for v in groups.values() for x in v])
    a=summary["all"]
    assert a["cases"]==32 and a["updates"]==384 and a["checks"]==416
    assert a["exact_projection"]==a["exact_conflicts"]==a["exact_packets"]==a["exact_proofs"]==416
    assert a["negative_controls"]==8 and a["conflicted_snapshots"]>0
    assert a["basis_rows"]<a["full_visible_rows"]
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,summary=summary),sort_keys=True))

if __name__=="__main__":main()
