"""Limited offline pinned CloudSim validation of prospectively selected schedules."""
from pathlib import Path
import hashlib,json,subprocess,sys,time
import numpy as np
ROOT=Path(__file__).resolve().parents[2];R=ROOT/'round5'
sys.path.insert(0,str(ROOT/'soka-kit'))
from soka.instance import Instance
from soka.oracle import Oracle


def main():
    pins=json.loads((R/'control/cloudsim-pins.json').read_text())
    assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in pins['checked_sources_classes_and_dependencies'].items())
    plan=json.loads((R/'experiments/verification-plan.json').read_text())
    deployment=json.loads((R/'experiments/frozen-deployment.json').read_text())
    rows=[dict(json.loads(l),role=role) for role in ['assessment','public'] for l in (R/'results'/f'{role}.jsonl').read_text().splitlines()]
    selected=[];payloads=[]
    for case in plan['cloudsim_cases']:
        method=deployment[case['method_role']]
        matches=[x for x in rows if all(x[k]==case[k] for k in ['role','path','seed']) and x['method']==method]
        assert len(matches)==1;row=matches[0];inst=Instance.load(ROOT/row['path']);selected.append((row,inst))
        assert plan['epoch']<row['started_epoch']
        payloads.append({'vms':[dict(v,mips=float(inst.true_mips()[j])) for j,v in enumerate(inst.vms)],'tasks':[{'id':i,'length':int(inst.true_lengths()[i]),'vm':int(row['final']['assign'][i]),'prio':float(row['final']['prio'][i])} for i in range(inst.n)]})
    cloud=ROOT/'.study-archive/cloudsim';argv=['java','-cp',str(cloud/'classes')+':'+str(cloud/'lib/*'),'SokaCheck']
    proc=subprocess.run(argv,input=''.join(json.dumps(x)+'\n' for x in payloads),capture_output=True,text=True,timeout=150)
    assert proc.returncode==0,proc.stderr
    outputs=[json.loads(l) for l in proc.stdout.splitlines()];assert len(outputs)==len(selected)
    samples=[]
    for engine,(row,inst) in zip(outputs,selected):
        assert 'error' not in engine
        expected=Oracle(inst).evaluate(**row['final'],detail=True)
        fe=float(np.max(np.abs(np.asarray(engine['finish'])-expected.metrics['finish'])));se=float(np.max(np.abs(np.asarray(engine['start'])-expected.metrics['start'])))
        late=int(np.sum(np.asarray(engine['finish'])-inst.deadline>.05)) if inst.deadline is not None else 0
        samples.append(dict(role=row['role'],method=row['method'],path=row['path'],seed=row['seed'],max_finish_error_s=fe,max_start_error_s=se,late=late,official_late=expected.metrics.get('sla_violations',0),passed=fe<=1e-4 and se<=1e-4 and late==expected.metrics.get('sla_violations',0)))
    report={'epoch':time.time(),'passed':sum(x['passed'] for x in samples),'total':len(samples),'cases':samples,'command':argv,'scope':'Pinned CloudSimPlus8.5.7 independent execution timing; official Python objective; fixed scaling1e6,eventepsilon1e-7,tolerance1e-4; offlineonly'}
    (R/'results/cloudsim-crosscheck.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:report[k] for k in ['passed','total']}));assert report['passed']==report['total']


if __name__=='__main__':main()
