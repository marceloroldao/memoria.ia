"""M7.1 pilot: prospective, budgeted admission of new source regimes."""
from random import Random
import json
import numpy as np
from .active_uncertainty import fixture, models, error, summarize, MODES
from .regime_discovery import estimate, admission, bank

ARMS = ("baseline", "fixed", "triggered", "triggered_audit")
SEQUENCES = {"stable": "AAAAAAAAA", "change": "ACCACBDDS"}
TRIGGER = .35
CALIBRATION = 32
BUDGET = 96

def pattern(rng, regime):
    if regime == "D":
        s = rng.random() < .42
        return int(s) + 2 * int(rng.random() < .15) + 4 * int(s ^ (rng.random() < .08))
    return error(rng, regime)

def regime_at(r, j, n, cut):
    return ("A" if j < cut else "B") if r == "S" else r

def infer(f, h, archive, baseline=False, *, adaptive=None):
    if adaptive is None:
        adaptive = not baseline
    b, truth, _, obs, hold, v = f
    channels, prior, labels = bank(h, archive, not baseline)
    p, w = models(b)
    n, g = len(w), len(prior)
    p = np.tile(p, (g, 1))
    lp = np.log(np.concatenate([w*t for t in prior]))
    group = np.repeat(np.arange(g), n)
    js = np.arange(24)[None, :]
    a = channels[group[:, None], js, v[None, :]]
    z = channels[group[:, None], js, (v ^ 7)[None, :]]
    t = p[:, obs]
    den = (1-t)*a+t*z
    lp += np.log(den).sum(axis=1)
    p[:, obs] = t*z/den
    w = np.exp(lp-lp.max())
    w /= w.sum()
    pool = list(obs)
    unseen = np.array([i for i in range(64) if i not in pool])
    groups = np.eye(g)[group].T
    checks = 0
    for _ in range(8):
        q = w @ p
        c = p[:, pool]
        mean = q[pool]
        denom = np.maximum(mean*(1-mean), 1e-15)
        cov = (p[:, unseen].T*w) @ c-q[unseen, None]*mean
        structural = (cov**2).mean(axis=0)/denom
        cv = (groups*w) @ c-(groups@w)[:, None]*mean
        source = (cv**2).sum(axis=0)/denom/2
        util = structural+.10*source
        j = int(np.argmax(util))
        if adaptive and util[j] < .0008:
            break
        i = pool.pop(j)
        y = truth[i]
        w *= p[:, i] if y else 1-p[:, i]
        w /= w.sum()
        p[:, i] = y
        checks += 1
    q = (w @ p)[hold]
    ok = (q >= .5) == truth[hold]
    mass = groups @ w
    unknown = sum(float(v) for v, l in zip(mass, labels) if l == "unknown")
    novel = sum(float(v) for v, l in zip(mass, labels) if l in ("novel", "unknown"))
    switch = sum(float(v) for v, l in zip(mass, labels) if l == "switch")
    return list(zip(np.maximum(q, 1-q).tolist(), ok.astype(int).tolist())), checks, unknown, novel, switch

def run(seeds=8):
    rows = {a: [] for a in ARMS}
    by = {s: {str(j): {a: [] for a in ARMS} for j in range(len(seq))} for s, seq in SEQUENCES.items()}
    counts = {a: dict(direct=0, calibration=0, requests=0, accepted=0, rejected=0) for a in ARMS}
    alarms = {s: {str(j): {a: dict(novel=0, switch=0, requests=0, accepted=0) for a in ARMS} for j in range(len(seq))} for s, seq in SEQUENCES.items()}
    for si, (name, sequence) in enumerate(SEQUENCES.items()):
        for mi, mode in enumerate(MODES):
            for seed in range(seeds):
                base = 731900+si*100000+mi*1000+seed
                rng = Random(base)
                h = np.array([estimate([pattern(rng,r) for _ in range(96)]) for r in "AB"])
                archives = {a: [] for a in ARMS}
                spent = dict.fromkeys(ARMS, 0)
                for j, r in enumerate(sequence):
                    b, truth, hist, obs, hold, _ = fixture(mode, "A", base*100+j)
                    noise = Random(base*1000+j)
                    cut = 9 if seed % 2 == 0 else 15
                    v = np.array([7*truth[i]^pattern(noise,regime_at(r,k,24,cut)) for k,i in enumerate(obs)])
                    f = (b,truth,hist,obs,hold,v)
                    # Independent environment samples; only requested labels are exposed to admission.
                    feedback = [pattern(noise,regime_at(r,k,CALIBRATION,round(cut*CALIBRATION/24))) for k in range(CALIBRATION)]
                    for arm in ARMS:
                        arch = archives[arm]
                        result, n, unknown, novel, switch = infer(f,h,arch,arm=="baseline")
                        rows[arm].extend(result)
                        by[name][str(j)][arm].extend(result)
                        c = counts[arm]
                        c["direct"] += n
                        alarm = alarms[name][str(j)][arm]
                        alarm["novel"] += int(novel >= .5)
                        alarm["switch"] += int(switch >= .5)
                        trigger = unknown >= TRIGGER or (arm=="triggered_audit" and j%3==2)
                        request = arm=="fixed" or (arm.startswith("triggered") and trigger and spent[arm]+CALIBRATION<=BUDGET)
                        if request:
                            spent[arm] += CALIBRATION
                            c["calibration"] += CALIBRATION
                            c["requests"] += 1
                            alarm["requests"] += 1
                            accepted = admission(h,arch,feedback[:16],feedback[16:])
                            c["accepted" if accepted else "rejected"] += 1
                            alarm["accepted"] += int(accepted)
                assert all(spent[a]<=BUDGET for a in ARMS if a.startswith("triggered"))
    episodes = len(SEQUENCES)*len(MODES)*seeds
    blocks = episodes*len(next(iter(SEQUENCES.values())))
    for a,c in counts.items():
        c["total"] = c["direct"]+c["calibration"]
        assert c["calibration"]==CALIBRATION*c["requests"]
        assert c["accepted"]+c["rejected"]==c["requests"]
        assert len(rows[a])==24*blocks
    assert counts["baseline"]["calibration"]==0
    return dict(episodes=episodes, blocks=blocks, history_labels=episodes*192,
                calibration_budget=BUDGET, trigger=TRIGGER, provider_calls=0,
                overall={a:dict(**summarize(rows[a]),**counts[a]) for a in ARMS},
                by_block={s:{j:{a:summarize(v) for a,v in group.items()} for j,group in bs.items()} for s,bs in by.items()},
                alarms=alarms)

if __name__ == "__main__":
    print(json.dumps(run(),sort_keys=True))
