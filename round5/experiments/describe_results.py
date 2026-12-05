"""Descriptive attribution by workload factors and complete measured cost ledger."""
from pathlib import Path
import collections,json,statistics,math
import analyze as a
ROOT,R=a.ROOT,a.R

def main():
    manifest=json.loads((R/'experiments/data-manifest.json').read_text())
    features={x['path']:x for rows in manifest['roles'].values() for x in rows}
    costs=[];strata=[];ledger=[]
    for role in ['screen','probes','screen-sqa-fixed','probes-sqa-fixed','selection','hybrid','assessment','causal','public']:
        allrows=a.read(role)
        if not allrows:continue
        for m in sorted(set(x['method'] for x in allrows)):
            rr=[x for x in allrows if x['method']==m]
            costs.append(dict(role=role,method=m,interpretation='invalid original SQA port; engineering cost only' if m=='sqa' else 'valid implementation',runs=len(rr),
                mean_FE=statistics.mean(x['fe_used'] for x in rr),mean_FE_fraction=statistics.mean(x['fe_used']/x['budget'] for x in rr),
                median_child_CPU_s=statistics.median(x['child_cpu_s'] for x in rr),mean_child_CPU_s=statistics.mean(x['child_cpu_s'] for x in rr),total_child_CPU_s=sum(x['child_cpu_s'] for x in rr),
                median_wall_s=statistics.median(x['wall_s'] for x in rr),mean_wall_s=statistics.mean(x['wall_s'] for x in rr),max_wall_s=max(x['wall_s'] for x in rr),peak_RSS_kib=max(x['peak_rss_kib'] for x in rr),
                nominal_calls=sum((x.get('telemetry') or {}).get('nominal_calls',0) for x in rr),mapping_CPU_s=sum((x.get('telemetry') or {}).get('mapping_cpu_s',0) for x in rr),
                kernel_CPU_s=sum((x.get('telemetry') or {}).get('kernel_cpu_s',0) for x in rr),decode_CPU_s=sum((x.get('telemetry') or {}).get('decode_cpu_s',0) for x in rr),
                algorithm_failures=sum(not a.ok(x) for x in rr),paid_duplicates=sum(x['duplicate_calls'] for x in rr),paid_invalid=sum(x['invalid_calls'] for x in rr),
                decoded_duplicates=sum((x.get('telemetry') or {}).get('duplicates',0) for x in rr),repair=sum((x.get('telemetry') or {}).get('repair',0) for x in rr)))
        rows=[x for x in allrows if x['method']!='sqa'];methods=sorted(set(x['method'] for x in rows));controls=[x for x in ['A','F','random'] if x in methods]
        if role in ['hybrid','assessment']:
            p=R/'experiments/hybrid-decision.json'
            if p.exists():controls=list(dict.fromkeys(controls+[json.loads(p.read_text())['essential_parent']]))
        for dimension in ['n','tier','error','distribution','ram']:
            groups=collections.defaultdict(list)
            for row in rows:
                f=features.get(row['path'])
                if f is None:continue
                value=f['n'] if dimension=='n' else f['factors'][dimension]
                groups[str(value)].append(row)
            for value,subset in groups.items():
                for m in methods:
                    for control in controls:
                        if m==control:continue
                        comp=a.compare(subset,m,control)
                        if comp['workloads']:strata.append(dict(role=role,dimension=dimension,value=value,**{k:v for k,v in comp.items() if k!='per_workload'}))
        ledger.append(dict(role=role,physical_runs=len(allrows),valid_mechanism_runs=len(rows),old_SQA_diagnostics=len(allrows)-len(rows),total_wall_s=sum(x['wall_s'] for x in allrows),total_child_CPU_s=sum(x['child_cpu_s'] for x in allrows)))
    causal=a.read('causal');zero={(x['method'],x['base_id'],x['seed']):x for x in causal if features[x['path']]['beta']==0}
    causal_rows=[];effects=[]
    for row in causal:
        base=zero[(row['method'],row['base_id'],row['seed'])];beta=features[row['path']]['beta']
        causal_rows.append(dict(method=row['method'],base_id=row['base_id'],seed=row['seed'],beta=beta,fitness=row['fitness'],beta0_fitness=base['fitness'],log_ratio=math.log(row['fitness']/base['fitness']),FE=row['fe_used'],CPU_s=row['child_cpu_s'],wall_s=row['wall_s']))
    for method in sorted(set(x['method'] for x in causal_rows)):
        for beta in [-.35,0.,.35]:
            subset=[x for x in causal_rows if x['method']==method and x['beta']==beta];by=collections.defaultdict(list)
            for row in subset:by[row['base_id']].append(row['log_ratio'])
            if by:effects.append(dict(method=method,beta=beta,independent_bases=len(by),improvement_vs_beta0_pct=100*(1-math.exp(statistics.mean(statistics.mean(v) for v in by.values())))))
    a.csvwrite('causal-estimate-effects.csv',causal_rows)
    (R/'reports/causal-estimate-effects.json').write_text(json.dumps(dict(effects=effects,scope='Two fixed actual bases; same optimizer seed and noise per beta; descriptive diagnostic, no six-independent-workload interpretation.'),indent=2)+'\n')
    a.csvwrite('all-measured-costs.csv',costs);a.csvwrite('factor-comparisons.csv',strata)
    (R/'reports/study-cost-ledger.json').write_text(json.dumps(dict(roles=ledger,physical_runs=sum(x['physical_runs'] for x in ledger),old_SQA_diagnostics=sum(x['old_SQA_diagnostics'] for x in ledger),scope='All completed timed scheduler runs including invalid original SQA implementation; mapping tests, author parity and source intake recorded separately.'),indent=2)+'\n')
if __name__=='__main__':main()
