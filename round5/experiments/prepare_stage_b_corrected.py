"""Prospective source-correction amendment; retains every completed paid run."""
import json,random,time
from pathlib import Path
import runner_v3 as run
from stage_a import SOURCES,freeze
R,ROOT=run.R,run.ROOT
SOURCES=dict(SOURCES,sqa_fixed='round5/solvers/sqa_fixed.py')

def main():
    path=R/'experiments/selection-corrected-plan.json'
    if path.exists():return
    decision=json.loads((R/'experiments/screen-corrected-decision.json').read_text())
    original=json.loads((R/'experiments/selection-plan.json').read_text())
    completed=[json.loads(x) for x in (R/'results/selection.jsonl').read_text().splitlines()]
    keys={run.key(x) for x in completed};now=time.time();methods=['A','F',decision['matched_classical']]+decision['survivors']
    jobs=[dict(j,planned_epoch=original['created_epoch']) for j in original['jobs'] if j['method'] in methods or run.key(j) in keys]
    existing={run.key(j) for j in jobs};data=json.loads((R/'experiments/data-manifest.json').read_text())
    additions=[]
    for row in data['roles']['selection']:
        for seed in [520001,520002]:
            for m in methods:
                if (m,row['path'],seed) not in existing:
                    p=ROOT/SOURCES[m]
                    additions.append(dict(method=m,path=row['path'],seed=seed,solver_path=SOURCES[m],solver_sha256=run.h.SHA(p),data_sha256=run.h.SHA(ROOT/row['path']),planned_epoch=now))
    random.Random(2026120505).shuffle(additions);jobs+=additions
    plan=dict(role='selection',created_epoch=now,original_created_epoch=original['created_epoch'],jobs=jobs,original_plan_sha256=run.h.SHA(R/'experiments/selection-plan.json'),
              supersedes_unexecuted_proposal='selection-execution-plan.json',diagnostic_methods=['sqa'],valid_methods=methods,cancelled_jobs=[j for j in original['jobs'] if run.key(j) not in {run.key(k) for k in jobs}],
              rule='Kernel mathematical validity correction; retain unaffected and all completed jobs. New identities planned before own outcomes; same fixtures/seeds/limits. Old SQA engineering diagnostics only.')
    assert keys<={run.key(x) for x in jobs}
    run.save(path,plan)
    remaining=[j for j in jobs if run.key(j) not in keys]
    rows=completed;seconds=0
    for j in remaining:
        # Budget forecast uses original limit upper bounds when no matching empirical cost.
        from soka.instance import Instance,make_limits
        inst=Instance.load(ROOT/j['path']);lim=make_limits(inst.n,inst.limits['budget_tier'])
        sample=[x['wall_s'] for x in rows if x['method']==j['method'] and x['effective_limits']['size_class']==lim['size_class']]
        seconds+=(sum(sample)/len(sample) if sample else .87*lim['cpu_time_limit_s'])+1.1
    elapsed=(now-json.loads((R/'experiments/session.json').read_text())['started_epoch'])/60
    run.save(R/'experiments/standalone-corrected-forecast.json',dict(epoch=now,elapsed_minutes=elapsed,completed=len(completed),remaining_jobs=len(remaining),estimated_remaining_minutes=seconds/60,remaining_after_minutes=300-elapsed-seconds/60,reserve_minutes=30,parameter_changes=False))
    freeze('standalone-corrected')
    print(json.dumps(dict(methods=methods,physical_jobs=len(jobs),valid_jobs=sum(j['method']!='sqa' for j in jobs),retained=len(completed),remaining=len(remaining),forecast_minutes=seconds/60)))
if __name__=='__main__':main()
