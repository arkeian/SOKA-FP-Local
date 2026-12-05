"""Corrected PIMC stationarity and SDK/archive contracts, independent of quality."""
from pathlib import Path
import contextlib,importlib.util,io,itertools,random,sys,unittest
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'round5/src'),str(ROOT/'soka-kit'),str(ROOT/'round5/tests')]
from kernels_v2 import replica_groups,sqa_sweep
from test_contracts import problem
from soka_sdk import Result


class FixedSQA(unittest.TestCase):
    def test_exact_stationarity_even_and_odd_replicas(self):
        for count in [3,4]:
            states=np.array(list(itertools.product([-1,1],repeat=count)));lookup={tuple(x):i for i,x in enumerate(states)}
            energy=-np.sum(states*np.roll(states,1,axis=1),axis=1)-.27*np.sum(states,axis=1)
            pi=np.exp(-energy);pi/=pi.sum();P=np.eye(len(states))
            for group in replica_groups(count):
                T=np.zeros_like(P)
                for row,s in enumerate(states):
                    de=2*s*(np.roll(s,1)+np.roll(s,-1)+.27);accept=np.exp(np.minimum(0.,-de))
                    for flips in itertools.product([False,True],repeat=len(group)):
                        z=s.copy();prob=1.
                        for i,flip in zip(group,flips):
                            prob*=accept[i] if flip else 1-accept[i]
                            if flip:z[i]*=-1
                        T[row,lookup[tuple(z)]]+=prob
                P=P@T
            np.testing.assert_allclose(pi@P,pi,atol=1e-14)

    def test_actual_sweep_respects_sequential_conditionals(self):
        seed=8;J=np.array([[0.,.7],[.7,0.]]);h=np.array([.2,-.4]);jp=.8
        for count in [3,4,8]:
            x=np.random.default_rng(15).choice([-1,1],size=(count,2)).astype(np.int8);expected=x.copy()
            rng=np.random.default_rng(seed)
            for i in rng.permutation(2):
                for group in replica_groups(count):
                    # Scalar independent reference, with all decisions in one group before updates.
                    draws=rng.random(len(group));decisions=[]
                    for row,u in zip(group,draws):
                        local=sum(J[i,j]*expected[row,j] for j in range(2))+h[i]+jp*(expected[(row-1)%count,i]+expected[(row+1)%count,i])
                        decisions.append((row,u<min(1.,np.exp(-2*expected[row,i]*local))))
                    for row,accept in decisions:
                        if accept:expected[row,i]*=-1
            actual=sqa_sweep(x,J,h,jp,np.random.default_rng(seed));np.testing.assert_array_equal(actual,expected)

    def test_fixed_packaged_budget_and_first_paid_archive(self):
        spec=importlib.util.spec_from_file_location('fixed_sqa',ROOT/'round5/solvers/sqa_fixed.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        for budget in [1,2,17]:
            p=problem();p.budget=budget;owner=self
            class Paid:
                def __init__(self):self.used=0;self.best=None;self.best_f=float('inf');self.seen=set()
                @property
                def remaining(self):return budget-self.used
                def __call__(self,sols):
                    owner.assertLessEqual(len(sols),min(256,self.remaining));results=[]
                    for a,prio in sols:
                        key=(tuple(a),tuple(prio));owner.assertNotIn(key,self.seen);self.seen.add(key)
                        f=float(format(p.surrogate(a,prio),'.4g'));self.used+=1
                        if f<self.best_f:self.best,self.best_f=(a,prio),f
                        results.append(Result(f,True))
                    return results
            paid=Paid()
            with contextlib.redirect_stderr(io.StringIO()):out=mod.solve(p,paid,random.Random(29))
            self.assertEqual(out,paid.best);self.assertLessEqual(paid.used,budget)


if __name__=='__main__':unittest.main()
