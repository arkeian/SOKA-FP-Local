"""Source selection precedes all assessment/public outcomes; no retuning here."""
from pathlib import Path
import json,shutil,time
import runner_v3 as run,analyze as a
from stage_a import freeze
ROOT,R=run.ROOT,run.R

def main():
    deployed=R/'experiments/frozen-deployment.json'
    if not deployed.exists():
        decision=json.loads((R/'experiments/hybrid-decision.json').read_text())
        chosen,classic,parent=decision['chosen'],decision['classical'],decision['essential_parent']
        sources=decision['sources']
        # When classical wins, preserve its alternate verified engine as fallback.
        fallback=classic if chosen!=classic else ('F' if classic=='A' else 'A')
        target=R/'FINAL_DELIVERY';target.mkdir(exist_ok=True)
        shutil.copyfile(ROOT/sources[chosen],target/'solver.py');shutil.copyfile(ROOT/sources[fallback],target/'fallback_solver.py')
        out=dict(epoch=time.time(),default_method=chosen,fallback_method=fallback,strongest_classical=classic,essential_parent=parent,
                 primary_sha256=run.h.SHA(target/'solver.py'),fallback_sha256=run.h.SHA(target/'fallback_solver.py'),sources=sources,
                 decision='hybrid-decision.json',public_or_final_reselection=False)
        run.save(deployed,out)
        data=json.loads((R/'experiments/data-manifest.json').read_text());public=sorted(str(p.relative_to(ROOT)) for p in (ROOT/'soka-kit/instances').glob('P-*.json') if not p.name.endswith('.oracle.json'))
        assert len(public)==6
        methods=list(dict.fromkeys([chosen,classic,parent]));pair=list(dict.fromkeys([chosen,classic]))
        run.make_plan('assessment',methods,[x['path'] for x in data['roles']['assessment']],[540001,540002],sources)
        run.make_plan('causal',pair,[x['path'] for x in data['roles']['causal']],[540101],sources)
        run.make_plan('public',pair,public,[550001,550002,550003],sources)
        # Fixed, bounded crosscheck: both size extremes and both public tiers.
        cases=[]
        paths=data['roles']['assessment'];small=next(x['path'] for x in paths if x['n']==300);large=next(x['path'] for x in paths if x['n']==1000 and x['m']==64)
        for role,path,seed in [('assessment',small,540001),('assessment',large,540001),('public','soka-kit/instances/P-G-T.json',550001),('public','soka-kit/instances/P-R-N.json',550001)]:
            for method_role in list(dict.fromkeys(['default_method','strongest_classical'])):
                if any(x['role']==role and x['path']==path and out[x['method_role']]==out[method_role] for x in cases):continue
                cases.append(dict(role=role,path=path,seed=seed,method_role=method_role))
        run.save(R/'experiments/verification-plan.json',dict(epoch=time.time(),cloudsim_cases=cases,scope='Prospective fixed sample; no outcome-based selection. Original CLI tight+largest for both exported sources.'))
        forecast=[]
        for role in ['assessment','causal','public']:
            plan=json.loads((R/'experiments'/f'{role}-plan.json').read_text())
            forecast.append(dict(role=role,jobs=len(plan['jobs'])))
        run.save(R/'experiments/final-allocation.json',dict(epoch=time.time(),roles=forecast,delivery_reserve_minutes=30,remaining_minutes=300-(time.time()-json.loads((R/'experiments/session.json').read_text())['started_epoch'])/60,rule='No parameter search or reselection on assessment/public; dispatch cutoff255min.'))
        freeze('deployment-before-assessment',[target/'solver.py',target/'fallback_solver.py'])
    frozen=json.loads((R/'freezes/deployment-before-assessment.json').read_text());assert all(run.h.SHA(ROOT/p)==v for p,v in frozen['files'].items())
    for role in ['assessment','causal','public']:
        run.execute(role);rows=a.read(role);plan=json.loads((R/'experiments'/f'{role}-plan.json').read_text());assert len(rows)==len(plan['jobs']);a.summarize(role)
    print(json.dumps(dict(stage_D_complete=True,default=json.loads(deployed.read_text())['default_method'])),flush=True)
if __name__=='__main__':main()
