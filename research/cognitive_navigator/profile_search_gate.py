"""M14.17 development profiling: isolate propagation and search."""
from collections import defaultdict
from random import Random
import cProfile,pstats,json
from .resource_crossover_gate import run
from .local_support_selection_gate import wide_fixture,random_fixture,WIDE_KINDS,KINDS
from .latest_slot_recovery_gate import core,projection
from .generic_constraint_graph_gate import build_index
from .conjunctive_goals_gate import SharedExplorer
def main():
    cases=[]
    for seed in (141607,141619):
        for kind in WIDE_KINDS:
            rows,roots,edges=wide_fixture(seed,4,8,kind)
            cases.append((rows,roots,edges))
        for kind in KINDS:
            cases.append(random_fixture(seed,4,"wide",kind))
    inputs=[]
    for rows,roots,edges in cases:
        active=projection(core(rows));adj=defaultdict(list)
        for e in active:adj[e.subject].append(e)
        for es in adj.values():es.sort(key=lambda e:e.evidence_id)
        ix=build_index((e.subject,e.predicate,e.object,e.evidence_id) for e in active)
        parts=[SharedExplorer(adj,s).advance(1024)["proofs"] for s in roots]
        inputs.append((parts,edges,ix))
    output={}
    for mode in ("static","reuse","unified"):
        prof=cProfile.Profile()
        for _ in range(3):
            for args in inputs:
                prof.runcall(run,mode,*args)
        stats=pstats.Stats(prof)
        output[mode]=dict(total_s=stats.total_tt,functions=[dict(file=k[0].split("/")[-1],line=k[1],name=k[2],calls=v[1],self_s=v[2],cum_s=v[3]) for k,v in sorted(stats.stats.items(),key=lambda x:-x[1][2])[:20]])
    print(json.dumps(output,sort_keys=True))
if __name__=="__main__":main()
