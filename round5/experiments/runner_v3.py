"""Resumable, serial, power-guarded execution of prospective immutable plans."""
from pathlib import Path
import argparse,hashlib,json,os,random,threading,time
import harness as h
ROOT=h.ROOT;R=h.R
def save(path,value):path.write_text(json.dumps(value,indent=2)+'\n')
def read(path):
 try:return path.read_text().strip()
 except OSError:return None
def power():
 devices=[{'device':d.name,'online':read(d/'online')} for d in sorted(Path('/sys/class/power_supply').iterdir()) if read(d/'type')=='Mains']
 profile=read(Path('/sys/firmware/acpi/platform_profile'))
 return {'epoch':time.time(),'mains':devices,'profile':profile,'valid':bool(devices) and all(x['online']=='1' for x in devices) and profile=='performance'}
class Monitor:
 def __init__(self):self.rows=[];self.stop=threading.Event();self.thread=None
 def preflight(self,deadline=None):
  while True:
   if deadline is not None and time.time()>=deadline:raise TimeoutError('Dispatch cutoff reached while waiting for mains/performance')
   self.rows=[power()]
   for _ in range(2):time.sleep(.5);self.rows.append(power())
   if all(x['valid'] for x in self.rows):return
   print(json.dumps({'waiting_for_mains_and_performance':self.rows[-1]}),flush=True);time.sleep(5)
 def start(self,process):
  # Launch only after Popen's fork/exec; preexec_fn never runs with this thread alive.
  self.rows.append(power())
  def worker():
   while not self.stop.wait(.5):self.rows.append(power())
  self.thread=threading.Thread(target=worker,daemon=True);self.thread.start()
 def finish(self):
  self.stop.set()
  if self.thread:self.thread.join()
  self.rows.append(power());return self.rows
def key(x):return x['method'],x['path'],x['seed']
def make_plan(role,methods,paths,seeds,solver_paths=None):
 p=R/'experiments'/f'{role}-plan.json';assert not p.exists(),p
 rng=random.Random(2026120505);jobs=[]
 for path in paths:
  for seed in seeds:
   order=list(methods);rng.shuffle(order)
   for method in order:
    solver=ROOT/solver_paths[method] if solver_paths else R/'solvers'/f'{method}.py'
    jobs.append({'method':method,'path':path,'seed':seed,'solver_path':str(solver.relative_to(ROOT)),'solver_sha256':h.SHA(solver),'data_sha256':h.SHA(ROOT/path)})
 value={'role':role,'created_epoch':time.time(),'jobs':jobs,'runner_sha256':h.SHA(Path(__file__)),'harness_adapter_sha256':h.SHA(R/'experiments/harness.py'),'rule':'First environmentally valid attempt per job is retained, regardless of fitness/status. Invalid environmental attempts retained separately. Original limits.'}
 save(p,value);return value
def execute(role):
 planfile=R/'experiments'/('selection-corrected-plan.json' if role=='selection' else f'{role}-plan.json')
 plan=json.loads(planfile.read_text());out=R/'results'/f'{role}.jsonl';attempts=R/'results'/f'{role}-attempts.jsonl'
 completed={key(json.loads(x)) for x in out.read_text().splitlines()} if out.exists() else set()
 session=json.loads((R/'experiments/session.json').read_text());deadline=session['started_epoch']+session['dispatch_cutoff_seconds']
 for job in plan['jobs']:
  if key(job) in completed:continue
  if time.time()>=deadline:
   print('Dispatch cutoff reached; final packaging reserve protected.',flush=True);break
  assert h.SHA(ROOT/job['solver_path'])==job['solver_sha256'];assert h.SHA(ROOT/job['path'])==job['data_sha256']
  while True:
   monitor=Monitor()
   try:monitor.preflight(deadline)
   except TimeoutError as e:print(str(e),flush=True);return
   h.ON_PROCESS=monitor.start
   try:rec=h.run_one(job['method'],ROOT/job['path'],job['seed'],solver_path=ROOT/job['solver_path'],screen_limits=plan.get('screen_limits'))
   finally:samples=monitor.finish();h.ON_PROCESS=None
   gaps=[b['epoch']-a['epoch'] for a,b in zip(samples,samples[1:])]
   valid=all(x['valid'] for x in samples) and max(gaps,default=0)<=2 and samples[0]['epoch']<=rec['started_epoch'] and samples[-1]['epoch']>=rec['finished_epoch']
   rec.update(power_samples=samples,environment_valid=valid,maximum_power_sample_gap_s=max(gaps,default=0),role=role)
   with attempts.open('a') as f:f.write(json.dumps(rec)+'\n');f.flush();os.fsync(f.fileno())
   if valid:
    with out.open('a') as f:f.write(json.dumps(rec)+'\n');f.flush();os.fsync(f.fileno())
    completed.add(key(job));break
   print(json.dumps({'environment_invalid_repeat_pending':key(job)}),flush=True)
   if time.time()>=deadline:return
  print(json.dumps({'completed':len(completed),'planned':len(plan['jobs']),'method':job['method'],'path':job['path'],'fitness':rec['fitness'],'FE':rec['fe_used'],'wall_s':rec['wall_s'],'status':rec['status'],'uphill':(rec['telemetry'] or {}).get('uphill_accepted')}),flush=True)
 save(R/'results'/f'{role}-progress.json',{'completed':len(completed),'planned':len(plan['jobs']),'epoch':time.time()})
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('role');args=a.parse_args();execute(args.role)
