"""M13.17P: prospective layout selection with disjoint calibration/evaluation."""
from collections import defaultdict,Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from fractions import Fraction
import json
from .native_bucket_basis_gate import case,ARMS
from .native_latest_basis_gate import stream,WIDTHS,REGIMES
from .latest_slot_recovery_gate import Basis

PROTOCOL="mcn-prospective-layout-selection-v1"
CAL=(141701,141702)
TEST=(141703,141704)
PROFILES={"write":(8,1,1),"recovery":(1,8,1),"storage":(1,1,8),"balanced":(1,1,1)}
METRICS=("save_ns","recovery_ns","wal")

def features(seed,width,regime):
    # Only the initial observation chunk is visible to the selection policy.
    # Width and regime are fixture-generation arguments, never policy inputs.
    _,chunks=stream(seed,width,regime)
    initial=chunks[0];b=Basis();b.append(initial)
    retained=Fraction(len(b.rows()),len(initial))
    size="small" if len(b.slots)<=40 else "large"
    history="deep" if retained<Fraction(1,4) else "medium" if retained<Fraction(3,5) else "light"
    return size+"/"+history

def score(metrics,arm,profile):
    w=PROFILES[profile];den=sum(w)
    return sum((Fraction(n,den)*Fraction(metrics[arm][k],metrics["whole"][k]) for k,n in zip(METRICS,w)),Fraction(0))

def best(cost):
    return min(ARMS,key=lambda a:(cost[a],ARMS.index(a)))

def train(records):
    # Calibration costs are measured, not assumed; equal weight per fixture.
    by=defaultdict(list)
    for r in records:by[r["feature"]].append(r)
    fixed={};policy={}
    for profile in PROFILES:
        def fit(rs):
            return best({a:sum((score(r["metrics"],a,profile) for r in rs),Fraction(0))/len(rs) for a in ARMS})
        fixed[profile]=fit(records)
        policy[profile]={f:fit(rs) for f,rs in sorted(by.items())}
    return fixed,policy

def evaluate(records,fixed,policy):
    report={}
    for profile in PROFILES:
        # Choices were frozen before any test case was executed. The evaluator
        # alone sees all five counterfactual outcomes and normalizes by whole.
        totals={a:Fraction(0) for a in ARMS}
        adaptive=Fraction(0);control=Fraction(0);oracle=Fraction(0)
        regret=Fraction(0);wins=ties=losses=oracle_hits=fallbacks=0
        choices=Counter();details=[]
        for r in records:
            f=r["feature"];a=r["choices"][profile]
            assert a==policy[profile].get(f,fixed[profile])
            fallbacks+=int(f not in policy[profile])
            scores={x:score(r["metrics"],x,profile) for x in ARMS}
            opt=best(scores);base=scores[fixed[profile]];v=scores[a];o=scores[opt]
            for x in ARMS:totals[x]+=scores[x]
            adaptive+=v;control+=base;oracle+=o;regret+=v-o
            wins+=int(v<base);ties+=int(v==base);losses+=int(v>base)
            oracle_hits+=int(v==o);choices[a]+=1
            details.append(dict(seed=r["seed"],width=r["width"],regime=r["regime"],feature=f,
                selected=a,oracle=opt,selected_cost=float(v),fixed_cost=float(base),oracle_cost=float(o)))
        n=len(records)
        report[profile]=dict(cases=n,adaptive_mean=float(adaptive/n),fixed_mean=float(control/n),
            oracle_mean=float(oracle/n),mean_regret=float(regret/n),
            fixed_arm=fixed[profile],fixed_arm_means={a:float(v/n) for a,v in totals.items()},
            wins=wins,ties=ties,losses=losses,oracle_hits=oracle_hits,fallbacks=fallbacks,
            selections=dict(choices),details=details)
        assert wins+ties+losses==n and regret>=0 and sum(choices.values())==n
    return report

def main():
    assert not set(CAL)&set(TEST)
    records={"calibration":[],"evaluation":[]}
    with TemporaryDirectory(prefix="mcn-layout-selection-") as tmp:
        root=Path(tmp)
        for split,seeds in (("calibration",CAL),("evaluation",TEST)):
            if split=="evaluation":fixed,policy=train(records["calibration"])
            for seed in seeds:
                for width in WIDTHS:
                    for regime in REGIMES:
                        f=features(seed,width,regime)
                        choices={p:policy[p].get(f,fixed[p]) for p in PROFILES} if split=="evaluation" else {}
                        metrics=case(root/f"{split}-{seed}-{width}-{regime}",seed,width,regime)
                        for m in metrics.values():
                            assert m["checkpoints"]==m["exact"]==m["archive_exact"]==m["proofs_exact"]==m["duplicates"]==13
                            assert m["updates"]==12 and m["negative_checks"]==4
                            assert all(m[k]>0 for k in METRICS)
                        records[split].append(dict(seed=seed,width=width,regime=regime,feature=f,choices=choices,metrics=metrics))
    assert len(records["calibration"])==len(records["evaluation"])==16
    cost={}
    for split,rs in records.items():
        cost[split]={k:sum(r["metrics"][a][k] for r in rs for a in ARMS) for k in ("checkpoints","updates","negative_checks","save_ns","recovery_ns","wal")}
    assert cost["calibration"]["checkpoints"]==cost["evaluation"]["checkpoints"]==1040
    report=evaluate(records["evaluation"],fixed,policy)
    print(json.dumps(dict(protocol=PROTOCOL,provider_calls=0,calibration_seeds=CAL,evaluation_seeds=TEST,
        profiles=PROFILES,policy=policy,fixed=fixed,cost=cost,report=report),sort_keys=True))

if __name__=="__main__":main()
