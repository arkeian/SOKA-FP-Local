"""Experimental SOKA queue search/control using verified SDK-equivalent physics.
See reports/methods.txt for adaptations and evidence.
"""
import os
for _var in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS'):
    os.environ[_var] = '1'
import bisect
import hashlib
import math
import struct
import sys
import time
from soka_sdk import run


_RESOURCE_CLOCK = None

def resource_clock():
    cpu = time.process_time()
    if _RESOURCE_CLOCK is None:
        return cpu
    started, ratio = _RESOURCE_CLOCK
    return max(cpu, (time.monotonic() - started) * ratio)

def start_clock(p):
    global _RESOURCE_CLOCK
    _RESOURCE_CLOCK = (time.monotonic(), p.cpu_limit_s / max(p.time_limit_s, 1e-9))


def edd_mct(p):
    free = [[0.0] * c for c in p.pes]
    q = [[] for _ in range(p.m)]
    for i in sorted(range(p.n), key=lambda i: (p.deadline[i] if p.deadline else i, i)):
        j = min(p.eligible_vms(i), key=lambda j: min(free[j]) + p.est_length[i] / p.mips[j])
        k = free[j].index(min(free[j]))
        free[j][k] += p.est_length[i] / p.mips[j]
        q[j].append(i)
    return tuple(tuple(x) for x in q)


class Model:
    """Exact nominal queue physics; updates recompute only changed VMs."""
    def __init__(self, p, lengths=None):
        self.p = p
        self.n, self.m = p.n, p.m
        self.eligible = [p.eligible_vms(i) for i in range(p.n)]
        self.et = [[x / speed for x in (lengths or p.est_length)] for speed in p.mips]
        self.cache = [{} for _ in range(p.m)]
        self.calls = 0

    def stats(self, j, q):
        q = tuple(q)
        cached = self.cache[j].get(q)
        if cached is not None:
            return cached
        p, et = self.p, self.et[j]
        free = [0.0] * p.pes[j]
        busy = tard = late = response = 0.0
        for i in q:
            k = free.index(min(free))
            e = et[i]
            free[k] += e
            busy += e
            response += free[k]
            if p.deadline is not None:
                diff = free[k] - p.deadline[i]
                tard += max(0.0, diff)
                late += diff > 0.05
        out = (max(free), busy * p.rate[j], busy / p.pes[j], tard, late, response)
        if len(self.cache[j]) >= 512:
            self.cache[j].clear()
        self.cache[j][q] = out
        return out

    def compose(self, stats):
        self.calls += 1
        p = self.p
        w, b = p.weights, p.bounds
        M = max(x[0] for x in stats)
        cost = sum(x[1] for x in stats)
        loads = [x[2] for x in stats]
        mean = sum(loads) / self.m
        di = (max(loads) - min(loads)) / mean if mean else 0.0
        f = w['makespan'] * M / b['makespan_norm'] + w['cost'] * cost / b['cost_norm'] + w['imbalance'] * di
        f += w.get('response', 0.0) * sum(x[5] for x in stats) / self.n / b['makespan_norm']
        if p.deadline is not None:
            f += w.get('sla', 0.0) * (sum(x[3] for x in stats) / self.n / b['makespan_norm'] + sum(x[4] for x in stats) / self.n)
        D, C = p.constraints.get('deadline_s'), p.constraints.get('cost_max')
        pen = (max(0.0, M - D) / D if D else 0.0) + (max(0.0, cost - C) / C if C else 0.0)
        return f + w.get('lambda', 3.0) * pen

    def state(self, q):
        return State(self, tuple(tuple(x) for x in q))


class State:
    def __init__(self, model, q, stats=None):
        self.model, self.q = model, q
        self.stats = stats or tuple(model.stats(j, x) for j, x in enumerate(q))
        self.f = model.compose(self.stats)

    def change(self, changes):
        q, stats = list(self.q), list(self.stats)
        for j, x in changes.items():
            q[j] = tuple(x)
            stats[j] = self.model.stats(j, q[j])
        return State(self.model, tuple(q), tuple(stats))

    def solution(self):
        a, p = [0] * self.model.n, [0] * self.model.n
        for j, q in enumerate(self.q):
            for pos, i in enumerate(q):
                a[i], p[i] = j, pos
        return a, p

    def key(self):
        # Include queue boundaries; priorities that induce identical queues are duplicates.
        h = hashlib.blake2b(digest_size=16)
        for q in self.q:
            h.update(struct.pack('<i', -1))
            if q:
                h.update(struct.pack('<' + 'i' * len(q), *q))
        return h.digest()


QUEUE_POOL=16
QUEUE_EXPLORE=True
CALIBRATE=False

def calibrate(p,q,actual):
    """Fit one uniform duration scale from the first paid scalar observation.
    This is an experimental model correction, not recovered per-task runtimes.
    """
    nominal=Model(p);s=nominal.state(q);finishes=[]
    for j,queue in enumerate(q):
        free=[0.0]*p.pes[j];row=[]
        for i in queue:
            k=free.index(min(free));free[k]+=nominal.et[j][i]
            row.append((i,free[k]))
        finishes.append(row)
    lo,hi=.1,5.0
    for _ in range(28):
        scale=(lo+hi)/2;stats=[]
        for j,st in enumerate(s.stats):
            tard=late=0.0
            if p.deadline is not None:
                for i,t in finishes[j]:
                    diff=scale*t-p.deadline[i];tard+=max(0.0,diff);late+=diff>.05
            stats.append((st[0]*scale,st[1]*scale,st[2]*scale,tard,late,st[5]*scale))
        if nominal.compose(stats)<actual:lo=scale
        else:hi=scale
    scale=(lo+hi)/2
    return Model(p,[x*scale for x in p.est_length]),scale
def construct(model, order, stop):
    s=model.state([() for _ in range(model.m)])
    for i in order:
        if resource_clock()>=stop:return None
        candidates=[s.change({j:s.q[j]+(i,)}) for j in model.eligible[i]]
        s=min(candidates,key=lambda c:c.f)
    return s

def perturb(s,rng):
    p=s.model.p
    if rng.random()<.5:
        i=rng.randrange(p.n)
        j=next(j for j,q in enumerate(s.q) if i in q)
        x=s.q[j].index(i)
    else:
        j=rng.choices(range(p.m),weights=[max(t[0],1e-10) for t in s.stats])[0]
        if not s.q[j]: return s
        x=rng.randrange(len(s.q[j]));i=s.q[j][x]
    kind=rng.random()
    k=rng.choice(s.model.eligible[i])
    a=list(s.q[j])
    if kind<.65 and k!=j:
        b=list(s.q[k]); a.pop(x)
        dl=p.deadline or list(range(p.n))
        y=next((pos for pos,t in enumerate(b) if (dl[t],t)>(dl[i],i)),len(b)) if rng.random()<.8 else rng.randrange(len(b)+1)
        b.insert(y,i)
        return s.change({j:a,k:b})
    if kind<.85 and k!=j and s.q[k]:
        b=list(s.q[k]);y=rng.randrange(len(b))
        if j not in s.model.eligible[b[y]]: return s
        a[x],b[y]=b[y],a[x]
        return s.change({j:a,k:b})
    if len(a)<2: return s
    y=rng.randrange(len(a))
    if rng.random()<.5: a.insert(y,a.pop(x))
    else: a[x],a[y]=a[y],a[x]
    return s.change({j:a})

def solve(p,evaluate,rng):
    start_clock(p)
    model=Model(p);stop=.85*p.cpu_limit_s
    best=model.state(edd_mct(p)); best_f=evaluate([best.solution()])[0].fitness
    scale=1.0
    if CALIBRATE:
        model,scale=calibrate(p,best.q,best_f)
        best=model.state(best.q)
    seen={best.key()};evaluated=1;generated=0;duplicates=0
    # Alternative constructors spend FE and derive all features from public data.
    orders=[sorted(range(p.n),key=lambda i:(p.deadline[i] if p.deadline else i,i)),
            sorted(range(p.n),key=lambda i:-p.est_length[i]),
            sorted(range(p.n),key=lambda i:p.est_length[i])]
    for order in orders:
        if evaluate.remaining<=0 or resource_clock()>=.2*stop: break
        cand=construct(model,order,.2*stop)
        if cand is None:break
        key=cand.key()
        if key in seen: continue
        seen.add(key);r=evaluate([cand.solution()])[0];evaluated+=1
        if r.feasible and r.fitness<best_f: best,best_f=cand,r.fitness
    idle=0
    while evaluate.remaining>0 and resource_clock()<stop:
        pool=[];keys=set()
        for _ in range(QUEUE_POOL):
            if resource_clock()>=stop: break
            cand=perturb(best,rng)
            key=cand.key();generated+=1
            if key in seen or key in keys:
                duplicates+=1;continue
            keys.add(key);pool.append(cand)
        if not pool:
            idle+=1
            if idle>=50: break
            continue
        idle=0;pool.sort(key=lambda c:c.f)
        # One exploration candidate protects against deterministic surrogate false optima.
        selected=pool[:3] if QUEUE_EXPLORE else pool[:4]
        if QUEUE_EXPLORE and len(pool)>3:selected.append(rng.choice(pool[3:]))
        selected=selected[:evaluate.remaining]
        for c in selected: seen.add(c.key())
        for cand,r in zip(selected,evaluate([c.solution() for c in selected])):
            evaluated+=1
            if r.feasible and r.fitness is not None and r.fitness<best_f:
                best,best_f=cand,r.fitness
    import json
    print(json.dumps({'method':'calibrated_queue' if CALIBRATE else 'queue_search','scale':scale,'FE':evaluate.used,'best_rounded':best_f,
                      'cpu_s':time.process_time(),'generated':generated,'duplicates':duplicates,
                      'nominal_calls':model.calls}),file=sys.stderr,flush=True)
    return best.solution()

if __name__=='__main__':run(solve)
