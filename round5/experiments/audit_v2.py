"""Audit actual prospective plans, freezes, unchanged official limits, and schedules."""
from pathlib import Path
import ast,hashlib,json,math,sys,time
import numpy as np
import runner_v3 as runner
ROOT,R=runner.ROOT,runner.R
sys.path.insert(0,str(ROOT/'soka-kit'))
from soka.instance import Instance,make_limits
from soka.oracle import Oracle


def identity(x):return tuple(x[k] for k in ['method','path','seed','solver_sha256','data_sha256'])


def power_ok(x):
    samples=x['power_samples'];pre=[s for s in samples if s['epoch']<=x['started_epoch']]
    gaps=[b['epoch']-a['epoch'] for a,b in zip(samples,samples[1:])]
    return (len(pre)>=3 and pre[-1]['epoch']-pre[0]['epoch']>=.99
            and samples[0]['epoch']<=x['started_epoch']<=x['finished_epoch']<=samples[-1]['epoch']
            and all(s['valid'] and s['profile']=='performance' and s['mains'] and all(d['online']=='1' for d in s['mains']) for s in samples)
            and all(0<v<=2 for v in gaps))


def main():
    checks={};coverage={};allrows=[];parity=[];cache={}
    freezes=list((R/'freezes').glob('*.json'))
    checks['all_declared_freezes_unchanged']=all(runner.h.SHA(ROOT/p)==v for f in freezes for p,v in json.loads(f.read_text())['files'].items())
    for role in ['screen','probes','screen-sqa-fixed','probes-sqa-fixed','selection','hybrid','assessment','causal','public']:
        pp=R/'experiments'/('selection-corrected-plan.json' if role=='selection' else f'{role}-plan.json')
        if not pp.exists():continue
        plan=json.loads(pp.read_text());rows=[json.loads(l) for l in (R/'results'/f'{role}.jsonl').read_text().splitlines()]
        attempts=[json.loads(l) for l in (R/'results'/f'{role}-attempts.jsonl').read_text().splitlines()]
        jobs={identity(j):j for j in plan['jobs']};first={};bad_env=0
        for row in attempts:
            k=identity(row);assert k in jobs and k not in first
            valid=power_ok(row);assert bool(valid)==row['environment_valid']
            if valid:first[k]=row
            else:bad_env+=1
        saved={identity(x):x for x in rows}
        checks[role+'_coverage_first_environment_valid']=len(rows)==len(saved)==len(jobs) and saved==first and saved.keys()==jobs.keys()
        checks[role+'_prospective_plan']=all(jobs[identity(x)].get('planned_epoch',plan['created_epoch'])<x['started_epoch'] for x in rows)
        coverage[role]={'planned':len(jobs),'completed':len(rows),'attempts':len(attempts),'environment_invalid':bad_env,'algorithm_failures':sum(x['status']!='OK' or not x['feasible'] or x['solver_exception'] for x in rows)}
        limits_ok=source_ok=archive_ok=resource_ok=True
        for row in rows:
            inst=cache.setdefault(row['path'],Instance.load(ROOT/row['path']))
            original=make_limits(inst.n,inst.limits['budget_tier']);expected=dict(original,**plan.get('screen_limits',{}))
            limits_ok &= row['effective_limits']==expected and inst.limits==original and row['budget']==expected['budget_fe'] and row['fe_used']<=row['budget']
            source_ok &= runner.h.SHA(ROOT/jobs[identity(row)]['solver_path'])==row['solver_sha256'] and runner.h.SHA(ROOT/row['path'])==row['data_sha256']
            archive_ok &= row['final_already_paid'] and row['final_first_best_rounded'] and row['invalid_calls']==row['duplicate_calls']==0
            resource_ok &= row['child_cpu_s']<=math.ceil(expected['cpu_time_limit_s'])+1 and row['peak_rss_kib']<=expected['mem_mb']*1024 and row['wall_s']<=expected['wall_time_limit_s']+.5
            oracle=Oracle(inst);fast=oracle.evaluate(**row['final']);detail=oracle.evaluate(**row['final'],detail=True)
            parity.append({'role':role,'method':row['method'],'path':row['path'],'seed':row['seed'],'feasible':fast.feasible,
                           'saved_difference':abs(fast.fitness-row['fitness']),'fast_detail_difference':abs(fast.fitness-detail.fitness),
                           'late_count_match':fast.metrics.get('sla_violations')==detail.metrics.get('sla_violations')})
        checks.update({role+'_limits':bool(limits_ok),role+'_sources_inputs':bool(source_ok),role+'_paid_archive_dedup':bool(archive_ok),role+'_resources':bool(resource_ok)})
        allrows.extend(dict(row,role=role) for row in rows)
    checks['all_final_Oracle_saved_fast_detail_parity']=all(x['feasible'] and x['saved_difference']<1e-8 and x['fast_detail_difference']<1e-8 and x['late_count_match'] for x in parity)
    checks['zero_algorithm_failures']=all(x['algorithm_failures']==0 for x in coverage.values())
    checks['mapping_gate_passed']=json.loads((R/'reports/mapping-gate.json').read_text())['passed']
    testlog=(R/'results/tests-contracts.log').read_text();checks['pre_screen_contract_tests']='Ran 7 tests' in testlog and testlog.rstrip().endswith('OK')
    checks['SQA_fixed_contracts']='Ran 3 tests' in (R/'results/tests-sqa-fixed.log').read_text() and (R/'results/tests-sqa-fixed.log').read_text().rstrip().endswith('OK')
    checks['all_Round4_assets_preserved']=all(runner.h.SHA(ROOT/p)==v for p,v in json.loads((R/'control/round4-assets.json').read_text())['files'].items())
    checks['Round4_A_F_exact_bytes']=all(runner.h.SHA(R/'control'/name)==sha for name,sha in [('solver.py','8bc70821c3e4c2cae5c7aaade772e64e855c4c1b3d9148edb5fca46564087133'),('fallback_solver.py','30c08427ca5e5c5b3e6111feaea975e179fca82c1eeb00982b1812f26548772c')])
    checks['submission_imports_and_size']=True
    for p in (R/'solvers').glob('*.py'):
        imports=set()
        for node in ast.walk(ast.parse(p.read_bytes())):
            if isinstance(node,ast.Import):imports.update(x.name.split('.')[0] for x in node.names)
            elif isinstance(node,ast.ImportFrom):imports.add(node.module.split('.')[0])
        checks['submission_imports_and_size'] &= p.stat().st_size<=1_000_000 and 'soka_sdk' in imports and imports<=sys.stdlib_module_names|{'soka_sdk','numpy','scipy'}
    session=json.loads((R/'experiments/session.json').read_text());checks['all_dispatch_before_cutoff']=max(x['started_epoch'] for x in allrows)<session['started_epoch']+session['dispatch_cutoff_seconds']
    checks['within_five_hour_session']=time.time()<session['started_epoch']+session['ceiling_seconds']
    runner.save(R/'results/oracle-parity.json',{'rows':parity,'passed':sum(x['feasible'] and x['saved_difference']<1e-8 and x['fast_detail_difference']<1e-8 and x['late_count_match'] for x in parity)})
    report={'epoch':time.time(),'all_passed':all(checks.values()),'checks':checks,'coverage':coverage,'timed_runs':len(allrows),'invalid_old_SQA_diagnostic_runs':sum(x['method']=='sqa' for x in allrows),'valid_mechanism_runs':sum(x['method']!='sqa' for x in allrows),'elapsed_minutes':(time.time()-session['started_epoch'])/60,
            'power_samples':sum(len(x['power_samples']) for x in allrows),'max_power_gap_s':max(x['maximum_power_sample_gap_s'] for x in allrows)}
    runner.save(R/'results/completion-audit.json',report);print(json.dumps({k:v for k,v in report.items() if k not in ['checks','coverage']}));assert report['all_passed'],[k for k,v in checks.items() if not v]


if __name__=='__main__':main()
