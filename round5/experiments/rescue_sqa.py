"""User-requested PIMC correction: tests, paired screen, original-limit probes."""
from pathlib import Path
import json,math,statistics,time
import runner_v2 as run,analyze as a
from stage_a import SOURCES,freeze
ROOT,R=run.ROOT,run.R
SOURCES=dict(SOURCES,sqa_fixed='round5/solvers/sqa_fixed.py')


def main():
    assert (R/'results/tests-sqa-fixed.log').read_text().rstrip().endswith('OK')
    data=json.loads((R/'experiments/data-manifest.json').read_text());protocol=json.loads((R/'PROTOCOL.json').read_text())
    if not (R/'experiments/screen-sqa-fixed-plan.json').exists():
        pp=run.make_plan('screen-sqa-fixed',['A','random','sqa_fixed'],[x['path'] for x in data['roles']['screen']],[510001,510002],SOURCES)
        pp['screen_limits']=protocol['screen']['limits'];run.save(R/'experiments/screen-sqa-fixed-plan.json',pp)
        freeze('sqa-corrected-before-screen',[R/'src/kernels_v2.py',R/'solvers/sqa_fixed.py',R/'tests/test_sqa_fixed.py'])
    frozen=json.loads((R/'freezes/sqa-corrected-before-screen.json').read_text());assert all(run.h.SHA(ROOT/p)==v for p,v in frozen['files'].items())
    run.execute('screen-sqa-fixed');new=a.read('screen-sqa-fixed');assert len(new)==36;a.summarize('screen-sqa-fixed')
    initial=a.read('screen');table=[]
    for m in ['dsb','tesb','simcim','sqa_fixed']:
        cohort=new if m=='sqa_fixed' else initial
        rr=[x for x in cohort if x['method']==m];comp=a.compare(cohort,m,'A');by=a.groups(rr)[m]
        gain=sum(statistics.mean(math.log(x['telemetry']['initial_rounded']/x['paid_best_rounded']) for x in group)>0 for group in by.values())
        valid=len(rr)==12 and all(a.ok(x) and x['final_already_paid'] and x['final_first_best_rounded'] and x['invalid_calls']==x['duplicate_calls']==0 for x in rr)
        ratio=1-comp['improvement_pct']/100
        table.append(dict(method=m,eligible=valid and gain>=4 and ratio<=1.5,ratio_to_A=ratio,initial_gain_workloads=gain,mean_child_CPU_s=statistics.mean(x['child_cpu_s'] for x in rr),comparison=comp,screen_cohort='corrected paired screen' if m=='sqa_fixed' else 'initial valid screen'))
    candidates=sorted([x for x in table if x['eligible']],key=lambda x:(x['ratio_to_A'],x['method']));ranked=[]
    while candidates:
        near=[x for x in candidates if x['ratio_to_A']<=candidates[0]['ratio_to_A']*1.005]
        picked=min(near,key=lambda x:(x['mean_child_CPU_s'],x['method']));ranked.append(picked['method']);candidates.remove(picked)
    # Probe fixed SQA even if it ranks below top3, to answer feasibility after repair.
    probes=['A','F','sqa_fixed']+(['dsb'] if 'dsb' in ranked[:3] else [])
    if not (R/'experiments/probes-sqa-fixed-plan.json').exists():run.make_plan('probes-sqa-fixed',probes,[x['path'] for x in data['roles']['probes']],[511001],SOURCES)
    run.execute('probes-sqa-fixed');pr=a.read('probes-sqa-fixed');assert len(pr)==2*len(probes);a.summarize('probes-sqa-fixed')
    validprobe={m:all(a.ok(x) and x['final_already_paid'] and x['final_first_best_rounded'] and x['invalid_calls']==x['duplicate_calls']==0 for x in pr if x['method']==m) for m in probes}
    old=json.loads((R/'experiments/screen-decision.json').read_text())
    survivors=[m for m in ranked[:3] if validprobe.get(m,True)]
    out={'epoch':time.time(),'survivors':survivors,'matched_classical':old['matched_classical'],'table':table,'corrected_SQA_probes':validprobe['sqa_fixed'],
         'original_SQA':'invalid synchronous-replica port; all its rows retained as engineering diagnostics','correction':'even/odd updates; exact stationarity and actual sweep tests pass; no parameter changes',
         'screen_ranking_frozen_before_standalone_fixed_source_runs':True,'source_hashes':{m:run.h.SHA(ROOT/SOURCES[m]) for m in survivors}}
    run.save(R/'experiments/screen-corrected-decision.json',out)
    print(json.dumps({'SQA_rescue_complete':True,'SQA_eligible':next(x['eligible'] for x in table if x['method']=='sqa_fixed'),'probes_valid':validprobe['sqa_fixed'],'survivors':survivors}),flush=True)


if __name__=='__main__':main()
