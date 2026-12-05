"""Exact-file original CLI verification, with monitored first valid attempts."""
from pathlib import Path
import hashlib,json,subprocess,sys,time
import runner as run
ROOT=run.ROOT;R=run.R
def plan():
 f=json.loads((R/'experiments/frozen-deployment.json').read_text());m=json.loads((R/'experiments/data-manifest.json').read_text())
 large=next(x for x in m['roles']['assessment'] if x['n']==1000 and x['m']==64 and x['factors']['tier']=='normal')
 jobs=[]
 for role,file in [('default','solver.py'),('fallback','fallback_solver.py')]:
  for label,path in [('tight','soka-kit/instances/P-G-T.json'),('largest',large['path'])]:
   jobs.append({'role':role,'label':label,'source':f'round5/FINAL_DELIVERY/{file}','source_sha256':run.h.SHA(R/'FINAL_DELIVERY'/file),'path':path,'seed':560001,'argv':[str(ROOT/'.venv/bin/python'),str(ROOT/'soka-kit/judge.py'),'run',str(R/'FINAL_DELIVERY'/file),'--instance',str(ROOT/path),'--seed','560001','--sdk',str(ROOT/'soka-kit/soka_sdk.py'),'--json']})
 run.save(R/'experiments/packaged-check-plan.json',{'created_epoch':time.time(),'jobs':jobs,'scope':'Exact selected export and independent fallback; original judge/SDK, limits unchanged; functional/resource verification, not tuning.'})
def main():
 p=R/'experiments/packaged-check-plan.json'
 if not p.exists():plan()
 pp=json.loads(p.read_text());records=[];attempts=[];session=json.loads((R/'experiments/session.json').read_text());deadline=session['started_epoch']+session['dispatch_cutoff_seconds']
 for job in pp['jobs']:
  assert run.h.SHA(ROOT/job['source'])==job['source_sha256']
  while True:
   mon=run.Monitor();mon.preflight(deadline);start=time.time()
   proc=run.h.OriginalPopen(job['argv'],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=dict(__import__('os').environ,PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1',MKL_NUM_THREADS='1'))
   mon.start(proc)
   try:stdout,stderr=proc.communicate(timeout=120)
   finally:samples=mon.finish()
   end=time.time();result=json.loads(stdout);gaps=[b['epoch']-a['epoch'] for a,b in zip(samples,samples[1:])];valid=all(x['valid'] for x in samples) and max(gaps)<=2
   rec={'job':job,'started_epoch':start,'finished_epoch':end,'returncode':proc.returncode,'power_samples':samples,'environment_valid':valid,'maximum_power_sample_gap_s':max(gaps),'result':result,'outer_stderr':stderr,'exact_source_unchanged':run.h.SHA(ROOT/job['source'])==job['source_sha256']}
   attempts.append(rec)
   with (R/'results/packaged-cli-attempts.jsonl').open('a') as out:out.write(json.dumps(rec)+'\n')
   if valid:records.append(rec);break
  print(json.dumps({'role':job['role'],'label':job['label'],'status':result['status'],'FE':result['fe_used'],'wall_s':result['wall_s']}),flush=True)
 report={'created_epoch':time.time(),'passed':sum(x['returncode']==0 and x['result']['status']=='OK' and x['result']['feasible'] and x['exact_source_unchanged'] for x in records),'total':len(records),'attempts':len(attempts),'runs':records}
 run.save(R/'results/packaged-verification.json',report);assert report['passed']==report['total']==4
if __name__=='__main__':main()
