"""Fresh repeated-seed standalone ranking. No post-selection/public retuning."""
from pathlib import Path
import json,math,statistics,time
import runner_v3 as runner,analyze as a
from stage_a import SOURCES,freeze
SOURCES=dict(SOURCES,sqa_fixed="round5/solvers/sqa_fixed.py")
R,ROOT=runner.R,runner.ROOT


def main():
    decision=json.loads((R/'experiments/screen-corrected-decision.json').read_text())
    finalists=decision['survivors'];matched=decision['matched_classical'];methods=list(dict.fromkeys(['A','F',matched]+finalists))
    if not finalists:
        runner.save(R/'experiments/standalone-decision.json',{'epoch':time.time(),'selected':None,'runner_up':None,'classical':'A','reason':'no eligible new method','methods':methods});return
    data=json.loads((R/'experiments/data-manifest.json').read_text());plan=R/'experiments/selection-corrected-plan.json'
    if not plan.exists():
        probes=a.read('probes');pilot=a.read('screen');costs={}
        for m in methods:
            rr=[x for x in probes if x['method']==m]
            if rr:
                low=next(x['wall_s'] for x in rr if x['effective_limits']['size_class']=='small');high=next(x['wall_s'] for x in rr if x['effective_limits']['size_class']=='large')
            else:
                # No full probe for matched control; use official guard upper bounds.
                low,high=30.,80.
            costs[m]=8*(low+(low+high)/2+high+1.1)
        elapsed=(time.time()-json.loads((R/'experiments/session.json').read_text())['started_epoch'])/60
        forecast={'epoch':time.time(),'cases':12,'seeds':[520001,520002],'methods':methods,'jobs':24*len(methods),'estimated_minutes':sum(costs.values())/60,'by_method_seconds':costs,'elapsed_minutes':elapsed,'reserve_remaining_minutes':300-elapsed-sum(costs.values())/60,'parameter_search_cost':0,'rule':'Fixed configurations; no refinement because stage A mapping/correctness already feasible; retain independent fresh selection'}
        assert forecast['reserve_remaining_minutes']>=100,'Preserve hybrid/final/delivery before dispatch.'
        runner.save(R/'experiments/standalone-cost-forecast.json',forecast)
        runner.make_plan('selection',methods,[x['path'] for x in data['roles']['selection']],[520001,520002],SOURCES)
        freeze('standalone-corrected')
    frozen=json.loads((R/'freezes/standalone-corrected.json').read_text());assert all(runner.h.SHA(ROOT/p)==v for p,v in frozen['files'].items())
    runner.execute('selection');rows=a.read('selection');assert len(rows)==len(json.loads(plan.read_text())['jobs']);rows=[x for x in rows if x['method']!='sqa']
    # Old SQA retained in raw results, excluded from efficacy ranking.
    a.summarize('selection')
    output=R/'experiments/standalone-decision.json'
    if output.exists():return
    ranks,logs=a.rank(rows,finalists);valid=[m for m in ranks if math.isfinite(logs[m])]
    selected=None
    if valid:
        near=[m for m in valid if logs[m]<=logs[valid[0]]+math.log(1.005)]
        def early(m):
            rr=[x for x in rows if x['method']==m]
            return statistics.mean(math.log(x['checkpoints'][k]) for x in rr for k in ['10%','25%','50%'])
        selected=min(near,key=lambda m:(early(m),statistics.mean(x['child_cpu_s'] for x in rows if x['method']==m),m))
    classical,clogs=a.rank(rows,['A','F',matched]);classical=[m for m in classical if math.isfinite(clogs[m])]
    assert classical
    # Prospective simple control preference in <=1% practically equivalent band.
    preference={'A':0,'F':1,matched:2};preference['A']=0;preference['F']=1
    near=[m for m in classical if clogs[m]<=clogs[classical[0]]+math.log(1.01)]
    control=min(near,key=lambda m:(preference[m],m))
    comparisons=[a.compare(rows,m,c) for m in finalists for c in ['A','F',matched]]
    summary={'epoch':time.time(),'selected':selected,'runner_up':next((m for m in ranks if m!=selected),None),'ranked_quantum':ranks,'classical':control,'classical_raw_rank':classical,
             'methods':methods,'log_mean_fitness':logs,'classical_log_mean_fitness':clogs,'comparisons':comparisons,
             'source_hashes':{m:runner.h.SHA(ROOT/SOURCES[m]) for m in methods},'rule':'Final-fitness primary; within0.5% early checkpoint thenCPU; control simple within1%; no public reselection'}
    runner.save(output,summary)
    print(json.dumps({'stage_B_complete':True,'selected':selected,'runner_up':summary['runner_up'],'classical':control}),flush=True)


if __name__=='__main__':main()
