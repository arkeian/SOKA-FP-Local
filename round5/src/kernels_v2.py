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
