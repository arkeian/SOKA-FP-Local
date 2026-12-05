"""Exact finite-state stationarity test: adjacent parallel Metropolis is not PIMC."""
from pathlib import Path
import itertools,json,time
import numpy as np
R=Path(__file__).resolve().parents[1]
states=np.array(list(itertools.product([-1,1],repeat=4)))
lookup={tuple(s):i for i,s in enumerate(states)}
energies=-np.sum(states*np.roll(states,1,axis=1),axis=1)
pi=np.exp(-energies);pi/=pi.sum()


def transition(group):
    P=np.zeros((16,16))
    for row,s in enumerate(states):
        de=2*s*(np.roll(s,1)+np.roll(s,-1));accept=np.exp(np.minimum(0.,-de))
        for flips in itertools.product([False,True],repeat=len(group)):
            z=s.copy();prob=1.
            for i,flip in zip(group,flips):
                prob*=accept[i] if flip else 1-accept[i]
                if flip:z[i]*=-1
            P[row,lookup[tuple(z)]]+=prob
    return P


parallel=transition([0,1,2,3]);checker=transition([0,2])@transition([1,3])
assert np.allclose(parallel.sum(axis=1),1) and np.allclose(checker.sum(axis=1),1)
wrong=float(np.max(np.abs(pi@parallel-pi)));right=float(np.max(np.abs(pi@checker-pi)))
assert wrong>.01 and right<1e-14
out={'epoch':time.time(),'fixture':'four-spin periodic Trotter ring,PT1,Jperp1; all16states exact transition matrices',
     'parallel_stationarity_residual':wrong,'checkerboard_reference_stationarity_residual':right,
     'sqa_current_port_eligible':False,'reason':'All adjacent replicas flipped in parallel violates Boltzmann stationarity. Existing SQA results are engineering diagnostics only; not valid SQA scheduling efficacy.',
     'correct_reference':'Even/odd replica sub-sweeps preserve stationary measure. No corrected SQA scheduling source is promoted in this round.'}
(R/'results/sqa-sampling-audit.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out))
