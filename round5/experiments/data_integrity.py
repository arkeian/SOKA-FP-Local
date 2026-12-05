"""Read-only checks of frozen fixtures, causal invariants and factor balance."""
from pathlib import Path
import collections,hashlib,json,sys
import numpy as np
ROOT=Path(__file__).resolve().parents[2];R=ROOT/'round5';sys.path.insert(0,str(ROOT/'soka-kit'))
from soka.instance import Instance,make_limits
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    manifest=json.loads((R/'experiments/data-manifest.json').read_text());checks={};instances={};tables={}
    for role,rows in manifest['roles'].items():
        checks[role+'_frozen_input_hashes']=all(sha(ROOT/x['path'])==x['sha256'] and sha(ROOT/x['oracle_path'])==x['oracle_sha256'] for x in rows)
        checks[role+'_unique_fixture_bytes']=len(rows)==len({x['sha256'] for x in rows})
        for x in rows:instances[x['path']]=Instance.load(ROOT/x['path'])
        checks[role+'_unchanged_original_limits']=all(instances[x['path']].limits==make_limits(x['n'],x['factors']['tier']) for x in rows) if role!='causal' else all(instances[x['path']].limits==make_limits(x['n'],instances[x['path']].limits['budget_tier']) for x in rows)
        if role in ['selection','hybrid','assessment']:
            tables[role]={k:dict(collections.Counter(str(x['n'] if k=='n' else x['factors'][k]) for x in rows)) for k in ['n','error','tier','distribution','ram']}
    original=[]
    for role,rows in manifest['roles'].items():
        if role!='causal':original += [x['sha256'] for x in rows]
    checks['independent_roles_no_identical_fixture']=len(original)==len(set(original))
    groups=collections.defaultdict(list)
    for row in manifest['roles']['causal']:groups[row['base_id']].append(instances[row['path']])
    evidence=[]
    for base,group in groups.items():
        ref=group[0]
        same=all(np.array_equal(ref.true_lengths(),x.true_lengths()) and np.array_equal(ref.true_mips(),x.true_mips()) and ref.vms==x.vms and np.array_equal(ref.deadline,x.deadline) and np.array_equal(ref.ram_req,x.ram_req) and ref.bounds==x.bounds and ref.constraints==x.constraints and ref.weights==x.weights and ref.limits==x.limits for x in group)
        # Caps and global deadlines live in public payload; all non-estimate task/job data must agree.
        payloads=[]
        for x in group:
            raw=json.loads((ROOT/next(r['path'] for r in manifest['roles']['causal'] if instances[r['path']] is x)).read_text())
            for k in ['id','meta','oracle_file']:raw.pop(k,None)
            for task in raw.get('tasks',[]):
                for k in ['est_length_mi']:task.pop(k,None)
            payloads.append(raw)
        evidence.append(dict(base_id=base,variants=len(group),actual_and_resources_fixed=same and all(x==payloads[0] for x in payloads),estimate_variants=len({tuple(x.est_length) for x in group})))
    checks['causal_actual_and_resources_fixed']=all(x['actual_and_resources_fixed'] and x['variants']==3 and x['estimate_variants']==3 for x in evidence)
    report=dict(all_passed=all(checks.values()),checks=checks,causal=evidence,factor_margins=tables,overlap=dict({k:v for k,v in manifest['overlap_audit'].items() if k!='fresh_SDSC_indices'},fresh_SDSC_index_count=len(manifest['overlap_audit']['fresh_SDSC_indices'])),limitation='Generator streams and non-overlap do not establish hidden-set similarity. Factors are not fully crossed.')
    (R/'reports/data-integrity.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(dict(all_passed=report['all_passed'],causal_bases=len(groups))));assert report['all_passed'],[k for k,v in checks.items() if not v]
if __name__=='__main__':main()
