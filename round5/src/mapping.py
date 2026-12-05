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
