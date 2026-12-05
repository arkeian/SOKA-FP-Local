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


def fast_perturb(s,rng):
    p=s.model.p
    if rng.random()<.5:
        i=rng.randrange(p.n)
        j=s.owners()[i]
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


"""QSNS extensions: equivalent engine, isolated proposal/screening factors."""
import json
import random

MODE = 'chain_robust'


class FastState(State):
    def __init__(self, model, q, stats=None):
        super().__init__(model, q, stats)
        self._owners = self._digest = self._critical = None

    def owners(self):
        if self._owners is None:
            owners = [0] * self.model.n
            for j, row in enumerate(self.q):
                for i in row:
                    owners[i] = j
            self._owners = owners
        return self._owners

    def key(self):
        if self._digest is None:
            self._digest = State.key(self)
        return self._digest

    def change(self, changes):
        q, stats = list(self.q), list(self.stats)
        for j, row in changes.items():
            q[j] = tuple(row)
            stats[j] = self.model.stats(j, q[j])
        return FastState(self.model, tuple(q), tuple(stats))


class FastModel(Model):
    def state(self, q):
        return FastState(self, tuple(tuple(row) for row in q))

    def stats(self, j, q):
        q = tuple(q)
        cached = self.cache[j].get(q)
        if cached is not None:
            return cached
        p, et = self.p, self.et[j]
        cores = p.pes[j]
        if cores not in (1, 2):
            return super().stats(j, q)
        busy = tard = late = response = 0.0
        first = second = 0.0
        if cores == 1:
            for i in q:
                busy += et[i]
                response += busy
                if p.deadline is not None:
                    diff = busy - p.deadline[i]
                    tard += max(0.0, diff)
                    late += diff > .05
            completion = busy
        else:
            for i in q:
                e = et[i]
                if first <= second:
                    first += e
                    finish = first
                else:
                    second += e
                    finish = second
                busy += e
                response += finish
                if p.deadline is not None:
                    diff = finish - p.deadline[i]
                    tard += max(0.0, diff)
                    late += diff > .05
            completion = max(first, second)
        result = (completion, busy * p.rate[j], busy / cores, tard, late, response)
        if len(self.cache[j]) >= 512:
            self.cache[j].clear()
        self.cache[j][q] = result
        return result


def queue_move(s, rng):
    candidates = [j for j, row in enumerate(s.q) if len(row) >= 2]
    if not candidates:
        return s
    j = rng.choice(candidates)
    row = list(s.q[j])
    if rng.random() < .5:
        a, b = sorted(rng.sample(range(len(row)), 2))
        row[a:b + 1] = reversed(row[a:b + 1])
    else:
        size = min(rng.choice((2, 3)), len(row))
        a = rng.randrange(len(row) - size + 1)
        block = row[a:a + size]
        del row[a:a + size]
        pos = rng.randrange(len(row) + 1)
        row[pos:pos] = block
    return s.change({j: row})


def critical_tasks(s):
    if s._critical is None:
        model, p = s.model, s.model.p
        scored = []
        span = max(max(x[0] for x in s.stats), 1e-12)
        norm = p.bounds['makespan_norm']
        for j, row in enumerate(s.q):
            free = [0.0] * p.pes[j]
            for i in row:
                k = free.index(min(free))
                free[k] += model.et[j][i]
                diff = free[k] - p.deadline[i] if p.deadline is not None else 0.0
                severity = p.weights.get('sla', 0.0) * (max(0.0, diff) / norm + (diff > .05)) / p.n
                severity += .5 * p.weights['makespan'] * (s.stats[j][0] / span) * model.et[j][i] / norm
                scored.append((severity, i))
        s._critical = [i for _, i in sorted(scored, reverse=True)[:12]]
    return s._critical


def insert_edd(row, i, p):
    key = (p.deadline[i] if p.deadline is not None else i, i)
    pos = next((k for k, t in enumerate(row) if (p.deadline[t] if p.deadline is not None else t, t) > key), len(row))
    row.insert(pos, i)


def critical_move(s, rng):
    p = s.model.p
    i = rng.choice(critical_tasks(s))
    j = s.owners()[i]
    eligible = [k for k in s.model.eligible[i] if k != j]
    if not eligible:
        return queue_move(s, rng)
    choices = rng.sample(eligible, min(2, len(eligible)))
    k = min(choices, key=lambda k: s.stats[k][0] + s.model.et[k][i])
    a, b = list(s.q[j]), list(s.q[k])
    a.remove(i)
    insert_edd(b, i, p)
    return s.change({j: a, k: b})


def exchange_move(s, rng):
    active = [j for j, row in enumerate(s.q) if row]
    p = s.model.p
    if len(active) < 2:
        return s
    if len(active) >= 3 and rng.random() < .5:
        vms = rng.sample(active, 3)
        tasks = [rng.choice(s.q[j]) for j in vms]
        if not all(vms[(k + 1) % 3] in s.model.eligible[i] for k, i in enumerate(tasks)):
            return s
        changes = {j: list(s.q[j]) for j in vms}
        for k, j in enumerate(vms):
            pos = changes[j].index(tasks[k])
            changes[j][pos] = tasks[(k - 1) % 3]
        return s.change(changes)
    sources = [j for j in active if len(s.q[j]) >= 2]
    if not sources:
        return s
    j = rng.choice(sources)
    k = rng.choice([v for v in active if v != j])
    i, ii = rng.sample(s.q[j], 2)
    other = rng.choice(s.q[k])
    if not (k in s.model.eligible[i] and k in s.model.eligible[ii] and j in s.model.eligible[other]):
        return s
    a = [t for t in s.q[j] if t not in (i, ii)]
    b = [t for t in s.q[k] if t != other]
    insert_edd(a, other, p)
    insert_edd(b, i, p)
    insert_edd(b, ii, p)
    return s.change({j: a, k: b})


def ejection_chain(s, rng):
    """A relocation displaces another task, linked over two/three assignments.

    Every intermediate state remains a complete RAM-valid schedule. Only the
    final compound candidate may spend FE; intermediate nominal worsening is
    allowed, while actual archive acceptance remains strictly improving.
    """
    p = s.model.p
    source = rng.choices(range(p.m), weights=[max(t[0], 1e-10) for t in s.stats])[0]
    if not s.q[source]:
        return s, 0
    task = rng.choice(s.q[source])
    start = source
    rows, moved, visited = {}, set(), {source}
    depth = rng.choice((2, 3))
    steps = 0
    for step in range(depth):
        choices = [j for j in s.model.eligible[task] if j != source and (j not in visited or step == depth - 1 and j == start)]
        if not choices:
            break
        dest = rng.choice(choices)
        a = rows.setdefault(source, list(s.q[source]))
        b = rows.setdefault(dest, list(s.q[dest]))
        victims = [i for i in b if i not in moved and i != task]
        victim = rng.choice(victims) if victims and step < depth - 1 else None
        a.remove(task)
        insert_edd(b, task, p)
        moved.add(task)
        visited.add(dest)
        steps += 1
        if victim is None:
            break
        source, task = dest, victim
    return (s.change(rows), steps) if steps >= 2 else (s, steps)


class RobustScreen:
    def __init__(self, p):
        median = sorted(p.est_length)[p.n // 2]
        low = [x * min(2.5, max(.35, .65 * (x / median) ** .2)) for x in p.est_length]
        high = [x * min(2.5, max(.35, 1.35 * (x / median) ** -.2)) for x in p.est_length]
        self.models = [FastModel(p, low), FastModel(p, high)]
        self.reference_key = None
        self.references = None
        self.scored = self.truncated = 0

    def rank(self, pool, incumbent, stop):
        if self.reference_key != incumbent.key():
            self.references = [m.state(incumbent.q) for m in self.models]
            self.reference_key = incumbent.key()
        scores = []
        for cand, kind in pool:
            if resource_clock() >= stop:
                self.truncated += 1
                return sorted(pool, key=lambda item: item[0].f)
            ratios = [cand.f / max(incumbent.f, 1e-12)]
            changes = {j: row for j, row in enumerate(cand.q) if row is not incumbent.q[j]}
            ratios.extend(ref.change(changes).f / max(ref.f, 1e-12) for ref in self.references)
            scores.append((.5 * sum(ratios) / len(ratios) + .5 * max(ratios), cand, kind))
            self.scored += 1
        scores.sort(key=lambda item: item[0])
        return [(cand, kind) for _, cand, kind in scores]


def solve(p, evaluate, rng):
    start_clock(p)
    model = FastModel(p)
    stop = .85 * p.cpu_limit_s
    best = model.state(edd_mct(p))
    result = evaluate([best.solution()])[0]
    if not result.feasible or result.fitness is None:
        raise ValueError('Initializer evaluation invalid')
    best_f = result.fitness
    seen = {best.key()}
    orders = [sorted(range(p.n), key=lambda i: (p.deadline[i] if p.deadline else i, i)),
              sorted(range(p.n), key=lambda i: -p.est_length[i]), sorted(range(p.n), key=lambda i: p.est_length[i])]
    for order in orders:
        if evaluate.remaining <= 0 or resource_clock() >= .2 * stop:
            break
        cand = construct(model, order, .2 * stop)
        if cand is None:
            break
        key = cand.key()
        if key in seen:
            continue
        seen.add(key)
        r = evaluate([cand.solution()])[0]
        if r.feasible and r.fitness < best_f:
            best, best_f = cand, r.fitness
    special_rng = random.Random(p.seed ^ 0x4A20)
    screen = RobustScreen(p) if MODE in ('robust', 'chain_robust') else None
    generated = duplicates = idle = stale = batches = chain_steps = improvements = 0
    counts = {k: {'generated': 0, 'paid': 0, 'improved': 0} for k in ['base', 'queue', 'chain', 'critical', 'exchange']}
    while evaluate.remaining > 0 and resource_clock() < stop:
        pool, keys = [], set()
        for slot in range(16):
            if resource_clock() >= stop:
                break
            kind = 'base'
            if slot >= 12 and MODE == 'queue':
                cand, kind = queue_move(best, special_rng), 'queue'
            elif slot >= 12 and MODE == 'critical':
                cand, kind = critical_move(best, special_rng), 'critical'
            elif slot >= 12 and MODE == 'exchange':
                cand, kind = exchange_move(best, special_rng), 'exchange'
            elif slot >= 12 and MODE in ('chain', 'chain_robust') and stale >= 24:
                cand, steps = ejection_chain(best, special_rng)
                chain_steps += steps
                kind = 'chain'
            else:
                cand = fast_perturb(best, rng)
            generated += 1
            counts[kind]['generated'] += 1
            key = cand.key()
            if key in seen or key in keys:
                duplicates += 1
                continue
            keys.add(key)
            pool.append((cand, kind))
        if not pool:
            idle += 1
            if idle >= 50:
                break
            continue
        idle = 0
        pool = screen.rank(pool, best, stop) if screen else sorted(pool, key=lambda item: item[0].f)
        selected = pool[:3]
        if len(pool) > 3:
            selected.append(rng.choice(pool[3:]))
        selected = selected[:evaluate.remaining]
        for cand, _ in selected:
            seen.add(cand.key())
        old_best = best_f
        for (cand, kind), r in zip(selected, evaluate([c.solution() for c, _ in selected])):
            counts[kind]['paid'] += 1
            if r.feasible and r.fitness is not None and r.fitness < best_f:
                best, best_f = cand, r.fitness
                counts[kind]['improved'] += 1
                improvements += 1
        stale = stale + 1 if best_f >= old_best else 0
        batches += 1
    print(json.dumps({'method': 'QSNS_' + MODE, 'mode': MODE, 'FE': evaluate.used,
                      'best_rounded': best_f, 'cpu_s': time.process_time(), 'generated': generated,
                      'duplicates': duplicates, 'nominal_calls': model.calls, 'batches': batches,
                      'stale_batches': stale, 'chain_steps': chain_steps, 'proposal_types': counts,
                      'robust_scored': screen.scored if screen else 0,
                      'robust_truncated_batches': screen.truncated if screen else 0,
                      'actual_improvements': improvements}), file=sys.stderr, flush=True)
    return best.solution()


if __name__ == '__main__':
    run(solve)
