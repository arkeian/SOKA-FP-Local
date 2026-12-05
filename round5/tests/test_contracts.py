import importlib.util,itertools,math,random,sys,unittest
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'round5/src'),str(ROOT/'soka-kit')]
from kernels import qubo_to_ising,energy,solve_ising,sb_step
from mapping import Block
from physics import Model,edd_mct
from soka_sdk import Problem,Result


def problem(n=12,m=4):
    tasks=[dict(id=i,est_length_mi=500+109*i,ram_req_mb=512 if i%3 else 2048,deadline_s=1.+i*.3) for i in range(n)]
    vms=[dict(pes=1+j%2,mips=500+500*j,ram_mb=1024 if j==0 else 4096,rate_per_s=.02*(j+1)) for j in range(m)]
    init=dict(instance=dict(id='unit',family='toy',tasks=tasks,vms=vms,weights=dict(makespan=.35,cost=.25,imbalance=.1,sla=.3,response=.02,**{'lambda':3}),constraints=dict(cost_max=.4,deadline_s=4),bounds=dict(makespan_norm=2,cost_norm=.1)),budget=17,time_limit_s=200,cpu_limit_s=100,seed=1)
    return Problem(init)


class Contracts(unittest.TestCase):
    def test_qubo_ising_exhaustive_offset_and_fields(self):
        rng=np.random.default_rng(5)
        for n in range(1,9):
            for _ in range(5):
                c=float(rng.normal());l=rng.normal(size=n);q=np.triu(rng.normal(size=(n,n)),1);q+=q.T
                J,h,offset=qubo_to_ising(c,l,q)
                bits=np.array(list(itertools.product([0,1],repeat=n)))
                exact=c+bits@l+np.einsum('bi,ij,bj->b',bits,q,bits)/2
                np.testing.assert_allclose(energy(2*bits-1,J,h,offset),exact,rtol=1e-12,atol=1e-12)

    def test_nominal_physics_sdk_and_mapping(self):
        p=problem();model=Model(p);state=model.state(edd_mct(p))
        b=Block(state,random.Random(3),6);c,l,q=b.fit()
        nonlinear=0
        for mask in range(1<<b.b):
            s=b.decode(mask);a,prio=s.solution()
            self.assertEqual(sorted(i for row in s.q for i in row),list(range(p.n)))
            self.assertTrue(all(p.eligible(i,j) for i,j in enumerate(a)))
            self.assertAlmostEqual(s.f,p.surrogate(a,prio),places=12)
            x=np.array([(mask>>i)&1 for i in range(b.b)])
            estimate=c+l@x+x@q@x/2
            if mask.bit_count()<=2:self.assertAlmostEqual(estimate,s.f,places=12)
            elif abs(estimate-s.f)>1e-8:nonlinear+=1
        self.assertGreater(nonlinear,0,'Full fitness must not be advertised as quadratic exact.')

    def test_dsb_author_cpu_trajectory(self):
        # Load only inspected SB class AST; no pandas, CLI, or downloaded top-level code.
        import ast
        src=ast.parse((ROOT/'round5/author-code/tSB.py').read_text())
        cls=next(n for n in src.body if isinstance(n,ast.ClassDef) and n.name=='SB')
        env={'np':np};exec(compile(ast.Module(body=[cls],type_ignores=[]),'<inspected-author-SB>','exec'),env)
        A=np.array([[0.,1.,-.2],[1.,0.,.7],[-.2,.7,0.]])
        h=np.array([.2,-.4,.5]);author=env['SB'](A,h=h[:,None],xi=.2,n_iter=12,batch_size=3)
        x=author.x.T.copy();y=author.y.T.copy()
        for pump in np.linspace(0,1,12):x,y=sb_step(x,y,A,h,pump,.2)
        author.update_d()
        np.testing.assert_allclose(x,author.x.T,atol=1e-14)
        np.testing.assert_allclose(y,author.y.T,atol=1e-14)

    def test_tesb_penalty_and_walls(self):
        x=np.array([[.9,-.2]]);y=np.array([[.5,-.3]]);J=np.array([[0.,1.],[1.,0.]])
        h=np.array([.4,-.2]);pen=np.array([1.,-1.]);pump=.3;coupling=.05
        yy=y+(-(1-pump)*x+coupling*(np.sign(x)@J.T+h-pen));xx=x+yy
        wall=np.abs(xx)>1
        actual=sb_step(x,y,J,h,pump,coupling,penalty=pen)
        np.testing.assert_allclose(actual[0],np.clip(xx,-1,1));np.testing.assert_allclose(actual[1],np.where(wall,0.,yy))

    def test_trotter_flip_energy(self):
        rng=np.random.default_rng(9);s=rng.choice([-1,1],size=(8,4));J=np.ones((4,4))-np.eye(4);h=np.arange(4)*.1;gamma=.27;jp=-.5*np.log(np.tanh(gamma))
        def full(z):return sum(energy(z,J,h))-jp*np.sum(z*np.roll(z,1,axis=0))
        for r,i in itertools.product(range(8),range(4)):
            pred=2*s[r,i]*(J[i]@s[r]+h[i]+jp*(s[(r-1)%8,i]+s[(r+1)%8,i]))
            z=s.copy();z[r,i]*=-1
            self.assertAlmostEqual(full(z)-full(s),pred,places=12)

    def test_known_ground_state_and_fields(self):
        J=np.array([[0.,1.],[1.,0.]]);h=np.array([.4,.2]);opt=-1.6
        for name in ['dsb','tesb','simcim','sqa','sa','tabu']:
            states=solve_ising(name,J,h,np.random.default_rng(14),steps=64,samples=8)
            self.assertEqual(states.shape[1],2);self.assertTrue(np.isin(states,[-1,1]).all())
            self.assertAlmostEqual(float(energy(states[:1],J,h)[0]),opt,places=12)
            self.assertTrue(np.all(np.diff(energy(states,J,h))>=-1e-12))

    def test_scheduler_budget_first_paid_archive(self):
        for name in ['dsb','tesb','simcim','sqa','sa','tabu']:
            spec=importlib.util.spec_from_file_location('solver_'+name,ROOT/'round5/solvers'/f'{name}.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
            for budget in [1,2,17]:
                p=problem();p.budget=budget
                class Paid:
                    def __init__(self):self.used=0;self.best=None;self.f=math.inf;self.keys=set()
                    @property
                    def remaining(self):return budget-self.used
                    def __call__(self,sols):
                        self_outer.assertLessEqual(len(sols),min(256,self.remaining));out=[]
                        for sol in sols:
                            key=tuple(tuple(x) for x in sol);self_outer.assertNotIn(key,self.keys);self.keys.add(key)
                            f=float(format(p.surrogate(*sol),'.4g'));self.used+=1
                            if f<self.f:self.best,self.f=sol,f
                            out.append(Result(f,True))
                        return out
                self_outer=self;paid=Paid();result=mod.solve(p,paid,random.Random(29))
                self.assertLessEqual(paid.used,budget);self.assertEqual(result,paid.best)


if __name__=='__main__':unittest.main()
