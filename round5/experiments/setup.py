"""Fresh Round5 independent role streams; old generators reviewed, not presumed valid."""
from pathlib import Path
import copy,gzip,hashlib,importlib.util,json,time
import numpy as np
ROOT=Path(__file__).resolve().parents[2];R=ROOT/'round5'
spec=importlib.util.spec_from_file_location('reviewed_generator',ROOT/'.study-archive/round2/experiments/generate.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    dest=R/'experiments/data-manifest.json';assert not dest.exists()
    occupied=set()
    prior=ROOT/'.study-archive/round3/reports/source-overlap-audit.json'
    d=json.loads(prior.read_text());occupied.update(d['round2_used_lines']);occupied.update(d['new_lines'])
    for x in d['round1_source_indices_reconstructed']:occupied.update(x['source_lines'])
    for name in ['round4/experiments/data-manifest.json','round4/experiments/controller-data-manifest.json','round4/confirmation/experiments/data-manifest.json']:
        p=ROOT/name
        if p.exists():
            def visit(z):
                if isinstance(z,dict):
                    if z.get('raw_record_indices'):occupied.update(z['raw_record_indices'])
                    for v in z.values():visit(v)
                elif isinstance(z,list):
                    for v in z:visit(v)
            visit(json.loads(p.read_text()))
    available=[];raw=ROOT/'.study-archive/Datasets/SDSC-SP2-1998-4.2-cln.swf.gz'
    with gzip.open(raw,'rt') as f:
        for lineno,line in enumerate(f):
            if line.strip() and not line.startswith(';') and float(line.split()[3])>0 and lineno not in occupied:
                available.append((lineno,max(1,round(float(line.split()[3])*1000))))
    cursor=0;roles={};bases={};master=np.random.SeedSequence(2026120505)
    names=['mapping','screen','probes','selection','hybrid','assessment']
    for role,stream in zip(names,master.spawn(len(names))):
        count={'mapping':6,'screen':6,'probes':2}.get(role,12)
        children=stream.spawn(count+1);designrng=np.random.default_rng(children[0]);rows=[]
        ns=([50,100,150,50,100,150] if role in ['screen','mapping'] else ([300,1000] if role=='probes' else [300,600,1000]*4))
        # Independent permutations per size guarantee both tiers and all error families in12.
        errors={n:list(designrng.permutation(['negative','positive','under','over_short'])) for n in set(ns)}
        uses={n:0 for n in set(ns)}
        for i,n in enumerate(ns):
            k=uses[n];uses[n]+=1
            vm_count=64 if n==1000 else (20 if n==300 else (40 if n==600 else max(4,n//10)))
            d=dict(size=n,vm_count=vm_count,
                   vm_mix='varied' if i%2 else 'standard',ram='restricted' if i%3 else 'loose',
                   deadline_factor=float(designrng.choice([.7,1.1,1.6])),cost_factor=1.6 if i%3==1 else None,
                   global_factor=1.5 if i%4==2 else None,distribution=str(designrng.choice(['lognormal','pareto','mixed'])),
                   error=errors[n][k%4],speed_jitter=bool(i%4==3),tier=('normal' if k%2 else 'tight'))
            source=None
            if role=='probes':d['tier']='tight' if n==300 else 'normal'
            if role in ['selection','hybrid','assessment'] and i in [6,7]:d['distribution']='weibull-withheld'
            if role=='assessment' and i>=10:
                block=available[cursor:cursor+n];cursor+=n;assert len(block)==n
                d['distribution']='SDSC-fresh-custom-records';source=(np.array([x[1] for x in block]),[x[0] for x in block])
            inst,cg=g.make_base(role,i,d,children[i+1],source)
            inst.id=f'r5-{role}-{i:03}';inst.meta.update(round=5,base_id=inst.id,master_seed=2026120505)
            pub,oracle=inst.save(R/'fixtures'/role)
            rows.append(dict(path=str(pub.relative_to(ROOT)),oracle_path=str(oracle.relative_to(ROOT)),sha256=sha(pub),oracle_sha256=sha(oracle),n=n,m=inst.m,**inst.meta));bases[inst.id]=(inst,cg)
        roles[role]=rows
    causal=[]
    for n in [300,1000]:
        row=next(x for x in roles['assessment'] if x['n']==n and x['factors']['tier']=='normal')
        base,cg=bases[row['base_id']];noise=cg.normal(0,.45,n);z=np.log(base.length)-np.median(np.log(base.length))
        for beta in [-.35,0.,.35]:
            inst=copy.deepcopy(base);inst.id+=f'-causal-{beta:+.2f}'
            inst.est_length=np.maximum(1,base.length*np.clip(np.exp(np.log(1.5)+beta*z+noise),.12,8)).astype(np.int64)
            inst.meta.update(split='causal',beta=beta,design_type='estimates only; actual jobs/resources/deadlines/caps/bounds fixed')
            pub,orc=inst.save(R/'fixtures/causal');causal.append(dict(path=str(pub.relative_to(ROOT)),oracle_path=str(orc.relative_to(ROOT)),sha256=sha(pub),oracle_sha256=sha(orc),n=n,m=inst.m,**inst.meta))
    roles['causal']=causal
    allhash=[x['sha256'] for rows in roles.values() for x in rows];assert len(set(allhash))==len(allhash)
    existing={sha(p) for base in [ROOT/'round4/fixtures',ROOT/'.study-archive/round3/fixtures',ROOT/'.study-archive/round2/fixtures'] for p in base.rglob('*.json') if not p.name.endswith('.oracle.json')}
    assert not set(allhash)&existing
    newlines=[v for x in roles['assessment'] for v in x['raw_record_indices'] or []];assert not occupied.intersection(newlines) and len(newlines)==len(set(newlines))
    out={'epoch':time.time(),'master_seed':2026120505,'roles':roles,'generator_path':str(Path(g.__file__).relative_to(ROOT)),'generator_sha256':sha(Path(g.__file__)),
         'overlap_audit':{'old_fixture_hashes':len(existing),'exact_fixture_overlap':0,'old_custom_indices_excluded':len(occupied),'fresh_SDSC_indices':newlines,'raw_sha256':sha(raw),'public_record_overlap':'not reconstructible','raw_pool_previously_consumed':True},
         'limitations':['12-case panels balance size x error, not all factors factorial','error/tier/cap correlations are reported from realized table','stage roles use separate SeedSequence streams','public and historical fixtures are consumed reference data']}
    dest.write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:len(v) for k,v in roles.items()}))


if __name__=='__main__':main()
