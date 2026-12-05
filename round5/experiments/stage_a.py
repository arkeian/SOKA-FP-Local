"""Frozen independent short screen, then original-limit scaling probes."""
from pathlib import Path
import hashlib,json,math,statistics,time
import runner,analyze as a
R,ROOT=runner.R,runner.ROOT
QI=['dsb','tesb','simcim','sqa']
SOURCES={m:f'round5/solvers/{m}.py' for m in QI+['sa','tabu','random']}
SOURCES.update(A='round5/control/solver.py',F='round5/control/fallback_solver.py')


def freeze(name,extra=()):
    paths=[p for folder in ['src','tests','solvers','experiments','control'] for p in (R/folder).rglob('*')
           if p.is_file() and '__pycache__' not in p.parts and p.name not in ['session.json']]
    paths += [R/'PROTOCOL.json']+list(extra)
    out={'epoch':time.time(),'files':{str(p.relative_to(ROOT)):runner.h.SHA(p) for p in paths}}
    runner.save(R/'freezes'/f'{name}.json',out)
    return out


def main():
    data=json.loads((R/'experiments/data-manifest.json').read_text());protocol=json.loads((R/'PROTOCOL.json').read_text())
    assert json.loads((R/'reports/mapping-gate.json').read_text())['passed']
    plan=R/'experiments/screen-plan.json'
    if not plan.exists():
        pp=runner.make_plan('screen',list(SOURCES),[x['path'] for x in data['roles']['screen']],[510001,510002],SOURCES)
        pp['screen_limits']=protocol['screen']['limits'];runner.save(plan,pp)
        startup=json.loads((R/'results/startup-cost.json').read_text())
        # Worst case bound, independent of comparative quality.
        forecast={'epoch':time.time(),'pilot_costs':[{k:x[k] for k in ['method','wall_s','child_cpu_s','peak_rss_kib']} for x in startup['rows']],
                  'screen_jobs':108,'screen_worst_minutes':108*7/60,'max_original_probes':10,'probe_worst_minutes':5*(30+80+2)/60,
                  'total_stage_A_worst_minutes':108*7/60+5*112/60,'within_25min':True,'allocation_change':'none; measured startup and worst-case limits fit'}
        runner.save(R/'experiments/screen-cost-forecast.json',forecast);freeze('screen')
    frozen=json.loads((R/'freezes/screen.json').read_text());assert all(runner.h.SHA(ROOT/p)==v for p,v in frozen['files'].items())
    runner.execute('screen')
    rows=a.read('screen');assert len(rows)==108;a.summarize('screen')
    nomination=R/'experiments/screen-nomination.json'
    if not nomination.exists():
        table=[]
        for m in QI:
            rr=[x for x in rows if x['method']==m];contrast=a.compare(rows,m,'A')
            bases=a.groups(rr)[m]
            improve=sum(statistics.mean(math.log(x['telemetry']['initial_rounded']/x['paid_best_rounded']) for x in values)>0 for values in bases.values())
            valid=all(a.ok(x) and x['final_already_paid'] and x['final_first_best_rounded'] and x['invalid_calls']==x['duplicate_calls']==0 for x in rr)
            ratio=1-contrast['improvement_pct']/100
            eligible=valid and len(rr)==12 and improve>=4 and ratio<=1.5
            table.append(dict(method=m,provisional_eligible=eligible,initial_gain_workloads=improve,ratio_to_A=ratio,mean_child_CPU_s=statistics.mean(x['child_cpu_s'] for x in rr),contrast=contrast))
        eligible=sorted([x for x in table if x['provisional_eligible']],key=lambda x:(x['ratio_to_A'],x['method']))
        # Apply prospective0.5% CPU tie rule sequentially.
        ranked=[]
        while eligible:
            best=eligible[0]['ratio_to_A'];near=[x for x in eligible if x['ratio_to_A']<=best*1.005]
            chosen=min(near,key=lambda x:(x['mean_child_CPU_s'],x['method']));ranked.append(chosen['method']);eligible.remove(chosen)
        nom={'epoch':time.time(),'table':table,'provisional':ranked[:3],'rule':'predeclared eligibility; <=3, no slot filling with invalid methods'}
        runner.save(nomination,nom)
    nom=json.loads(nomination.read_text());methods=['A','F']+nom['provisional']
    if not (R/'experiments/probes-plan.json').exists():runner.make_plan('probes',methods,[x['path'] for x in data['roles']['probes']],[511001],SOURCES)
    runner.execute('probes');probes=a.read('probes');assert len(probes)==2*len(methods)
    a.summarize('probes');survivors=[]
    for m in nom['provisional']:
        rr=[x for x in probes if x['method']==m]
        if len(rr)==2 and all(a.ok(x) and x['final_already_paid'] and x['final_first_best_rounded'] and x['invalid_calls']==x['duplicate_calls']==0 for x in rr):survivors.append(m)
    matched,_=a.rank(rows,['sa','tabu','random']);decision={'epoch':time.time(),'survivors':survivors,'matched_classical':matched[0],'nomination':nom,'probes_completed':len(probes)}
    runner.save(R/'experiments/screen-decision.json',decision)
    lines=['# Round5 — screen independen','',f"Mapping lulus; kandidat maju: {', '.join(survivors) or 'tidak ada'}. Kontrol matched: {matched[0]}.",'',
           '| Metode | Rasio fitness/A | Workload membaik dari awal | Eligible |','|---|---:|---:|---|']
    for x in nom['table']:lines.append(f"| {x['method']} | {x['ratio_to_A']:.6f} | {x['initial_gain_workloads']}/6 | {x['method'] in survivors} |")
    lines+=['','Pilot108run,6workload×2seed×9metode; FE256,CPU1,5s,wall6s. Hasil bersifat provisional. Probe memakai limit asli300tight dan1000/64normal.','',
            'Biaya lengkap, FE, RSS, duplikat, nominal calls, mapping/kernel/decode CPU ada pada results/screen.jsonl, reports/screen-summary.json dan experiments/screen-cost-forecast.json. Source/data awal dibekukan pada freezes/screen.json.']
    (R/'screen/README.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'stage_A_complete':True,'survivors':survivors,'matched_classical':matched[0]}),flush=True)


if __name__=='__main__':main()
