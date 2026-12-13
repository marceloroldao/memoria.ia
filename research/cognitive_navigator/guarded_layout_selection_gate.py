"""M13.18P: repeated matched measurements and guarded prospective selection."""
from collections import defaultdict,Counter
from fractions import Fraction
from pathlib import Path
from random import Random
from statistics import median
from tempfile import TemporaryDirectory
import json
from . import native_bucket_basis_gate as gate
from .native_latest_basis_gate import WIDTHS,REGIMES
from .prospective_layout_selection_gate import features,score,PROFILES,ARMS,best

PROTOCOL="mcn-guarded-layout-selection-v1"
CAL=(141801,141802,141803)
TEST=(141804,141805)
REPS=3
MARGIN=Fraction(1,50)

def mean(rs,p,a):
    return sum((r["scores"][p][a] for r in rs),Fraction(0))/len(rs)

def fit(rs):
    groups=defaultdict(list)
    for r in rs:groups[r["feature"]].append(r)
    fixed={p:best({a:mean(rs,p,a) for a in ARMS}) for p in PROFILES}
    local={p:{f:best({a:mean(v,p,a) for a in ARMS}) for f,v in sorted(groups.items())} for p in PROFILES}
    return fixed,local

def train(rs):
    fixed,local=fit(rs)
    guarded={p:{} for p in PROFILES};diagnostics={p:{} for p in PROFILES}
    folds=[]
    for seed in CAL:
        training=[r for r in rs if r["seed"]!=seed]
        validation=[r for r in rs if r["seed"]==seed]
        ff,ll=fit(training)
        folds.append((seed,ff,ll,validation))
    for p in PROFILES:
        for f,candidate in local[p].items():
            reasons=[];gains=[]
            if candidate==fixed[p]:reasons.append("same_as_fixed")
            for seed,ff,ll,validation in folds:
                v=[r for r in validation if r["feature"]==f]
                if not v or f not in ll[p]:
                    reasons.append("missing_fold");continue
                a=ll[p][f]
                if a!=candidate:reasons.append("unstable_choice")
                base=mean(v,p,ff[p]);selected=mean(v,p,a)
                gain=(base-selected)/base
                gains.append(float(gain))
                if gain<MARGIN:reasons.append("insufficient_fold_gain")
            if not reasons:guarded[p][f]=candidate
            diagnostics[p][f]=dict(candidate=candidate,fold_relative_gains=gains,reasons=sorted(set(reasons)),
                                   admitted=not reasons)
    return fixed,local,guarded,diagnostics

def measure(root,seed,width,regime,choices,cost):
    reps=[];orders=[]
    for rep in range(REPS):
        order=list(ARMS)
        Random(seed*100003+width*101+REGIMES.index(regime)*17+rep).shuffle(order)
        orders.append(order)
        prior=gate.ARMS
        try:
            gate.ARMS=tuple(order)
            metrics=gate.case(root/f"rep-{rep}",seed,width,regime)
        finally:gate.ARMS=prior
        assert set(metrics)==set(ARMS)
        for a,m in metrics.items():
            assert m["checkpoints"]==m["exact"]==m["archive_exact"]==m["proofs_exact"]==m["duplicates"]==13
            assert m["updates"]==12 and m["negative_checks"]==4
            for k in ("checkpoints","updates","negative_checks","save_ns","recovery_ns","wal"):cost[k]+=m[k]
            assert all(m[k]>0 for k in ("save_ns","recovery_ns","wal"))
        reps.append(metrics)
    # Storage and structural counters should be deterministic across timing repeats.
    for a in ARMS:
        for k in ("wal","values","keys","operations","checkpoints"):
            assert len({r[a][k] for r in reps})==1
    scores={p:{a:median([score(r,a,p) for r in reps]) for a in ARMS} for p in PROFILES}
    return dict(seed=seed,width=width,regime=regime,feature=features(seed,width,regime),
                choices=choices,scores=scores,orders=orders)

def evaluate(rs,fixed,local,guarded):
    out={}
    for p in PROFILES:
        n=len(rs);totals=defaultdict(Fraction);wins=Counter();selections=Counter();details=[]
        for r in rs:
            f=r["feature"];chosen=r["choices"][p]
            assert chosen==dict(fixed=fixed[p],local=local[p].get(f,fixed[p]),guarded=guarded[p].get(f,fixed[p]))
            scores=r["scores"][p];opt=best(scores);baseline=scores[chosen["fixed"]]
            for a in ARMS:totals["arm_"+a]+=scores[a]
            totals["oracle"]+=scores[opt]
            for name,a in chosen.items():
                v=scores[a];totals[name]+=v;totals[name+"_regret"]+=v-scores[opt]
                wins[name+("_win" if v<baseline else "_loss" if v>baseline else "_tie")]+=1
                selections[name+":"+a]+=1
            details.append(dict(seed=r["seed"],width=r["width"],regime=r["regime"],feature=f,
                choices=chosen,oracle=opt,scores={a:float(v) for a,v in scores.items()}))
        assert all(wins[name+"_win"]+wins[name+"_tie"]+wins[name+"_loss"]==n for name in ("fixed","local","guarded"))
        out[p]=dict(cases=n,means={k:float(v/n) for k,v in totals.items()},comparisons=dict(wins),
                    selections=dict(selections),details=details)
    return out

def main():
    assert not set(CAL)&set(TEST)
    records={};cost={}
    with TemporaryDirectory(prefix="mcn-guarded-layout-") as tmp:
        root=Path(tmp)
        for split,seeds in (("calibration",CAL),("evaluation",TEST)):
            rs=[];counts=defaultdict(int)
            if split=="evaluation":fixed,local,guarded,diagnostics=train(records["calibration"])
            for seed in seeds:
                for width in WIDTHS:
                    for regime in REGIMES:
                        f=features(seed,width,regime)
                        choices={p:dict(fixed=fixed[p],local=local[p].get(f,fixed[p]),guarded=guarded[p].get(f,fixed[p])) for p in PROFILES} if split=="evaluation" else {}
                        rs.append(measure(root/f"{split}-{seed}-{width}-{regime}",seed,width,regime,choices,counts))
            records[split]=rs;cost[split]=dict(counts)
            assert counts["checkpoints"]==len(rs)*REPS*len(ARMS)*13
            assert counts["updates"]==len(rs)*REPS*len(ARMS)*12
            assert counts["negative_checks"]==len(rs)*REPS*len(ARMS)*4
    assert len(records["calibration"])==24 and len(records["evaluation"])==16
    report=evaluate(records["evaluation"],fixed,local,guarded)
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,calibration_seeds=CAL,evaluation_seeds=TEST,
        repetitions=REPS,margin=float(MARGIN),fixed=fixed,local=local,guarded=guarded,diagnostics=diagnostics,
        cost=cost,report=report),sort_keys=True))

if __name__=="__main__":main()
