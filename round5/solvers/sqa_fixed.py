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




"""CPU Ising kernels. Energy convention: E=-s@J@s/2-h@s+offset.

Paper-derived dynamics, bounded local adaptation; not a reproduction of their
large hardware experiments. All return visited states, ranked on original E.
"""
import numpy as np


def energy(spins, J, h, offset=0.0):
    return -.5 * np.einsum('...i,ij,...j->...', spins, J, spins) - spins @ h + offset


def qubo_to_ising(c, linear, pairs):
    # E(x)=c+l.x+sum_{i<j}q_ij*x_i*x_j; x=(s+1)/2.
    J = -np.asarray(pairs, dtype=float) / 4
    h = -np.asarray(linear, dtype=float)/2 - np.asarray(pairs).sum(axis=1)/4
    offset = c + np.sum(linear)/2 + np.sum(np.triu(pairs, 1))/4
    return J, h, float(offset)


def sb_step(x, y, J, h, pump, coupling, dt=1., penalty=None):
    force = np.sign(x) @ J.T + h
    if penalty is not None:
        force = force - penalty
    y = y + (-(1-pump)*x + coupling*force)*dt
    x = x + y*dt
    wall = np.abs(x)>1
    return np.clip(x, -1, 1), np.where(wall, 0., y)


def replica_groups(count):
    if count < 2:
        raise ValueError('PIMC requires at least two Trotter replicas')
    if count % 2:
        return [np.array([i], dtype=int) for i in range(count)]
    return [np.arange(0,count,2),np.arange(1,count,2)]


def sqa_sweep(spins, J, h, jperp, rng):
    # Nonadjacent replicas can update together; adjacent replicas cannot.
    replicas=len(spins)
    groups=replica_groups(replicas)
    for i in rng.permutation(spins.shape[1]):
        for group in groups:
            local=spins[group] @ J[i] + h[i]
            local+=jperp*(spins[(group-1)%replicas,i]+spins[(group+1)%replicas,i])
            delta=2*spins[group,i]*local
            accept=rng.random(len(group))<np.exp(np.minimum(0.,-delta))
            spins[group[accept],i]*=-1
    return spins


def solve_ising(method, J, h, rng, steps=64, samples=8):
    n = len(h)
    if n == 0:
        return np.empty((1, 0), dtype=np.int8)
    states = [np.ones(n, dtype=np.int8), -np.ones(n, dtype=np.int8)]
    # Positive normalization preserves minima and matches across kernels.
    scale = max(float(np.max(np.sum(np.abs(J), axis=1) + np.abs(h))), 1e-12)
    A, field = J/scale, h/scale
    if method in ('dsb', 'tesb'):
        # Paper's field-aware RMS coupling, after common positive normalization.
        coupling = .5*np.sqrt(max(1,n-1)/max(np.sum(A*A)+2*np.sum(field*field), 1e-12))
        x = rng.uniform(-.005, .005, (samples, n))
        y = rng.uniform(-.005, .005, (samples, n))
        warm = max(2, round(.1*steps)) if method == 'tesb' else steps
        for t in range(warm):
            x, y = sb_step(x, y, A, field, t/max(1, warm-1), coupling)
            if t % 8 == 0: states.extend(np.where(x>=0, 1, -1).astype(np.int8))
        states.extend(np.where(x>=0, 1, -1).astype(np.int8))
        if method == 'tesb':
            # Fixed warm-up set, minibatch2, beta1, checking90%; paper Eq9/10.
            memory = np.where(x>=0, 1., -1.)
            x = rng.uniform(-.005, .005, (samples, n))
            y = rng.uniform(-.005, .005, (samples, n))
            for t in range(steps-warm):
                ix = rng.integers(0, samples, size=2)
                penalty = memory[ix].mean(axis=0)
                # Paper checking c0 set prospectively to .05 (no quality tuning).
                # a'=a-c0*beta, beta1, newly randomized checking states.
                pump = t/max(1, steps-warm-1) - .05
                x, y = sb_step(x, y, A, field, pump, .05, penalty=penalty)
                if t % 8 == 0: states.extend(np.where(x>=0, 1, -1).astype(np.int8))
            states.extend(np.where(x>=0, 1, -1).astype(np.int8))
    elif method == 'simcim':
        # Tiunov Eq5/6; beta=.9, tanh pump; local schedule/noise explicitly fixed.
        x = rng.normal(0, .01, (samples, n))
        momentum = np.zeros_like(x)
        for t in range(steps):
            pump = .4*np.tanh(6*t/max(1, steps-1)-3)-.4
            delta = pump*x + .2*(x @ A.T + field) + rng.normal(0, .01, x.shape)
            momentum = .9*momentum + .1*delta
            x = np.clip(x+momentum, -1, 1)
            if t % 8 == 0:states.extend(np.where(x>=0, 1, -1).astype(np.int8))
        states.extend(np.where(x>=0, 1, -1).astype(np.int8))
    elif method in ('sqa', 'sa', 'tabu'):
        spins = rng.choice([-1, 1], size=(samples, n)).astype(np.int8)
        # SQA: PT=1, P=samples; periodic Trotter coupling, fixed physical T=1/P.
        # Start all replicas from one short classical-annealed configuration.
        if method == 'sqa':
            initial = solve_ising('sa', J, h, rng, steps=8, samples=1)[0]
            spins[:] = initial
        tabu_until = np.zeros((samples, n), dtype=int)
        for t in range(steps):
            temp = max(.01, 1.5*(1-t/max(1, steps-1)))
            gamma = max(1e-6, 2.5*(1-t/max(1, steps-1)))
            jperp = -.5*np.log(np.tanh(gamma))  # PT=1; Metropolis denominator PT=1.
            if method == 'sqa':
                spins=sqa_sweep(spins,A,field,jperp,rng)
                if t % 8 == 0:states.extend(spins.copy())
                continue
            for i in rng.permutation(n):
                local = spins @ A[i] + field[i]
                de = 2*spins[:, i]*local
                if method == 'tabu':
                    accept = (de<0) | ((tabu_until[:, i]<=t) & (rng.random(samples)<np.exp(np.minimum(0, -de/temp))))
                    tabu_until[accept, i] = t+3
                else:
                    accept = rng.random(samples)<np.exp(np.minimum(0, -de/temp))
                spins[accept, i] *= -1
            if t % 8 == 0:states.extend(spins.copy())
        states.extend(spins)
    elif method == 'random':
        states.extend(rng.choice([-1, 1], size=(samples*8, n)).astype(np.int8))
    else:
        raise ValueError(method)
    states = np.unique(np.asarray(states, dtype=np.int8), axis=0)
    return states[np.argsort(energy(states, J, h), kind='stable')]


"""Second-order nominal local scheduling QUBO, not exact full SOKA encoding."""
import time
import numpy as np


class Block:
    def __init__(self, state, rng, bits=10):
        self.state, self.model = state, state.model
        p = self.model.p
        owner = {i:j for j,q in enumerate(state.q) for i in q}
        tasks = rng.sample(range(p.n), min(bits, p.n))
        self.ops = []
        for i in tasks:
            src = owner[i]
            destinations = [j for j in self.model.eligible[i] if j!=src]
            if destinations and rng.random()<.8:
                dst = rng.choice(destinations)
                row = state.q[dst]
                pos = sum(p.deadline[k]<p.deadline[i] for k in row) if p.deadline else rng.randrange(len(row)+1)
            else:
                dst = src
                pos = rng.randrange(len(state.q[dst])+1)
            self.ops.append((i, src, dst, pos-.5))
        self.b = len(self.ops)
        self.cache = {0:state}

    def decode(self, mask):
        if mask in self.cache:
            return self.cache[mask]
        changes, moved = {}, []
        for k,(i,src,dst,pos) in enumerate(self.ops):
            if mask>>k&1:
                changes.setdefault(src, [(float(a),t) for a,t in enumerate(self.state.q[src])])
                changes.setdefault(dst, [(float(a),t) for a,t in enumerate(self.state.q[dst])])
                moved.append((i,src,dst,pos))
        for i,src,dst,pos in moved:
            changes[src] = [(a,t) for a,t in changes[src] if t!=i]
        for i,src,dst,pos in moved:
            changes[dst].append((pos,i))
        out = self.state.change({j:tuple(t for a,t in sorted(row)) for j,row in changes.items()})
        self.cache[mask] = out
        return out

    def fit(self):
        start=time.process_time()
        c = self.state.f
        lin = np.array([self.decode(1<<i).f-c for i in range(self.b)])
        pairs = np.zeros((self.b, self.b))
        for i in range(self.b):
            for j in range(i+1,self.b):
                pairs[i,j] = pairs[j,i] = self.decode((1<<i)|(1<<j)).f-c-lin[i]-lin[j]
        self.fit_cpu_s = time.process_time()-start
        return c, lin, pairs

    def sample_states(self, spins):
        return [self.decode(sum((int(s)>0)<<i for i,s in enumerate(row))) for row in spins]


"""Minimal EDD-MCT + local block wrapper; no QSNS proposal/refinement engine."""
import json

KERNEL='sqa'
BLOCK_BITS=10
KERNEL_STEPS=64
KERNEL_SAMPLES=8


def solve(p, evaluate, rng):
    start_clock(p)
    model = Model(p)
    best = model.state(edd_mct(p))
    first = evaluate([best.solution()])[0]
    best_f = first.fitness
    seen = {best.key()}
    nrng = np.random.default_rng(rng.getrandbits(64))
    stat = dict(blocks=0,generated=0,duplicates=0,repair=0,mapping_cpu_s=0.,kernel_cpu_s=0.,decode_cpu_s=0.,strict_improvements=0)
    stop = .85*p.cpu_limit_s
    while evaluate.remaining>0 and resource_clock()<stop:
        block = Block(best, rng, BLOCK_BITS)
        c, lin, pairs = block.fit()
        stat['mapping_cpu_s'] += block.fit_cpu_s
        if resource_clock()>=stop:break
        J,h,offset = qubo_to_ising(c,lin,pairs)
        before=time.process_time()
        spins=solve_ising(KERNEL,J,h,nrng,steps=KERNEL_STEPS,samples=KERNEL_SAMPLES)
        stat['kernel_cpu_s'] += time.process_time()-before
        if resource_clock()>=stop:break
        before=time.process_time()
        # Decode up to16 lowest-energy states, not all fitted catalogued masks.
        candidates=block.sample_states(spins[:16])
        unique={}
        for cand in candidates:
            key=cand.key();stat['generated']+=1
            if key in seen or key in unique:
                stat['duplicates']+=1;continue
            unique[key]=cand
        pool=sorted(unique.values(),key=lambda x:x.f)
        chosen=pool[:3]
        if len(pool)>3:chosen.append(rng.choice(pool[3:]))
        chosen=chosen[:evaluate.remaining]
        stat['decode_cpu_s']+=time.process_time()-before
        stat['blocks']+=1
        if not chosen:
            if stat['blocks']>=200 and stat['generated']==stat['duplicates']:break
            continue
        if resource_clock()>=stop:break
        for cand in chosen:seen.add(cand.key())
        for cand,res in zip(chosen,evaluate([x.solution() for x in chosen])):
            if res.feasible and res.fitness is not None and res.fitness<best_f:
                best,best_f=cand,res.fitness;stat['strict_improvements']+=1
    print(json.dumps(dict(method=KERNEL,FE=evaluate.used,best_rounded=best_f,initial_rounded=first.fitness,
                          nominal_calls=model.calls,bits=BLOCK_BITS,steps=KERNEL_STEPS,samples=KERNEL_SAMPLES,**stat)),file=sys.stderr,flush=True)
    return best.solution()


if __name__=='__main__':
    run(solve)
