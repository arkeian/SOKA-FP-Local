"""Prospective small enumeration gate for the scheduling approximation and CPU kernels."""
from pathlib import Path
import itertools,json,random,sys,time
import numpy as np
from scipy.stats import spearmanr
ROOT=Path(__file__).resolve().parents[2];R=ROOT/'round5'
sys.path[:0]=[str(R/'src'),str(ROOT/'soka-kit')]
from soka.instance import Instance
from soka_sdk import Problem
from physics import Model,edd_mct
from mapping import Block
from kernels import qubo_to_ising,energy,solve_ising


def main():
    manifest=json.loads((R/'experiments/data-manifest.json').read_text());rows=[]
    for idx,row in enumerate(manifest['roles']['mapping']):
        inst=Instance.load(ROOT/row['path']);p=Problem(dict(instance=inst.public_dict(),seed=1,budget=17,time_limit_s=80,cpu_limit_s=40))
        base=Model(p).state(edd_mct(p));block=Block(base,random.Random(50100+idx),bits=8)
        start=time.process_time();c,l,q=block.fit();J,h,offset=qubo_to_ising(c,l,q)
        bits=np.array(list(itertools.product([0,1],repeat=block.b)),dtype=int);spins=2*bits-1
        pred=energy(spins,J,h,offset);states=block.sample_states(spins);nom=np.array([s.f for s in states]);fit_cpu=block.fit_cpu_s
        chosen=int(np.argmin(pred));exact=int(np.argmin(nom));kernelrows=[]
        for method in ['dsb','tesb','simcim','sqa','sa','tabu','random']:
            a=time.process_time();found=solve_ising(method,J,h,np.random.default_rng(50200+idx),steps=64,samples=8);elapsed=time.process_time()-a
            decoded=block.sample_states(found[:16]);minf=min(s.f for s in decoded)
            kernelrows.append(dict(method=method,cpu_s=elapsed,energy=float(energy(found[:1],J,h,offset)[0]),energy_gap=float(energy(found[:1],J,h,offset)[0]-pred.min()),best_decoded_nominal=minf,nominal_gap=minf-float(nom.min()),unique_states=len(found)))
        assert all(sorted(i for q in s.q for i in q)==list(range(p.n)) for s in states)
        rows.append(dict(base=row['base_id'],path=row['path'],bits=block.b,states=len(bits),nominal_fit_calls=1+block.b+block.b*(block.b-1)//2,
                         couplings=block.b*(block.b-1)//2,matrix_bytes=J.nbytes,auxiliaries=0,fit_cpu_s=fit_cpu,enumeration_and_kernel_cpu_s=time.process_time()-start,
                         rank_correlation=float(spearmanr(pred,nom).statistic),max_abs_proxy_error=float(np.max(np.abs(pred-nom))),
                         initial_nominal=base.f,energy_min_decoded_nominal=float(nom[chosen]),enumerated_best_nominal=float(nom[exact]),
                         predicted_min_nonworse=bool(nom[chosen]<=base.f+1e-12),kernels=kernelrows))
    # Predicate predeclared in PROTOCOL before this script is run.
    passed=float(np.median([x['rank_correlation'] for x in rows]))>=.5 and sum(x['predicted_min_nonworse'] for x in rows)>=4
    output=dict(epoch=time.time(),passed=passed,median_rank_correlation=float(np.median([x['rank_correlation'] for x in rows])),rows=rows,
                interpretation='QUBO is exact only at Hamming0/1/2; higher-order scheduling effects remain. Direct enumeration baseline included; Ising is not an exact full SOKA formulation.')
    (R/'reports/mapping-gate.json').write_text(json.dumps(output,indent=2)+'\n')
    print(json.dumps({'passed':passed,'median_rank_correlation':output['median_rank_correlation'],'nonworse_blocks':sum(x['predicted_min_nonworse'] for x in rows),'total':len(rows)}))


if __name__=='__main__':main()
