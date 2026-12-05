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


