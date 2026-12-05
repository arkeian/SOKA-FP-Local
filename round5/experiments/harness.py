"""Serial original-harness runner. Observation hooks do not change scoring/limits."""
from pathlib import Path
import argparse,collections,hashlib,json,math,os,random,resource,shutil,subprocess,sys,tempfile,time
ROOT=Path(__file__).resolve().parents[2];R=ROOT/'round5'
sys.path[:0]=[str(ROOT/'soka-kit'),str(ROOT/'.study-archive/experiments')]
from soka.instance import Instance,make_limits
import soka.harness as h
def finite_json(x):
 if isinstance(x,dict):return {k:finite_json(v) for k,v in x.items()}
 if isinstance(x,(list,tuple)):return [finite_json(v) for v in x]
 if isinstance(x,float) and not math.isfinite(x):return None
 return x
# The legacy utility's directory must not shadow this round's analyze module.
sys.path.remove(str(ROOT/'.study-archive/experiments'))
sys.path.insert(0,str(R/'experiments'))
SHA=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
OriginalPopen=subprocess.Popen;OriginalBudget=h._Budget
PROCESSES=[];BUDGETS=[]
ON_PROCESS=None
class MeasuredPopen(OriginalPopen):
 def __init__(self,*a,**kw):
  self.usage=None;super().__init__(*a,**kw);PROCESSES.append(self)
  if ON_PROCESS is not None:ON_PROCESS(self)
 def _wait4(self,pid,flags):
  p,s,ru=os.wait4(pid,flags)
  if p:self.usage=ru
  return p,s
 def _internal_poll(self,_deadstate=None):return super()._internal_poll(_deadstate,_waitpid=self._wait4)
 def _try_wait(self,flags):
  try:return self._wait4(self.pid,flags)
  except ChildProcessError:return self.pid,0

def key(sol):
 a=sol.get('assign');p=sol.get('prio')
 if a is None:return None
 if p is None:p=range(len(a))
 order=sorted(range(len(a)),key=lambda i:(a[i],p[i],i))
 # canonical task permutation + assignments, independent of numeric priority scale
 return hashlib.sha256(json.dumps([a,order],separators=(',',':')).encode()).hexdigest()
class MeasuredBudget(OriginalBudget):
 def __init__(self,*a,**kw):super().__init__(*a,**kw);self.seen={};self.duplicates=0;self.invalid=0;self.best_round=math.inf;self.first_best_key=None;BUDGETS.append(self)
 def eval_one(self,sol):
  k=key(sol);self.duplicates+=k in self.seen
  out=super().eval_one(sol);self.invalid+=not out['feasible'];self.seen[k]=out
  if out['feasible'] and out['fitness']<self.best_round:self.best_round=out['fitness'];self.first_best_key=k
  return out
h.subprocess.Popen=MeasuredPopen;h._Budget=MeasuredBudget

def run_one(method,path,seed,smoke=False,solver_path=None,screen_limits=None):
 inst=Instance.load(path);expected=make_limits(inst.n,inst.limits['budget_tier']);assert inst.limits==expected,(path,inst.limits,expected)
 if smoke:inst.limits=dict(expected,cpu_time_limit_s=1.,wall_time_limit_s=6.,budget_fe=17)
 if screen_limits is not None:inst.limits=dict(inst.limits,**screen_limits)
 lim=inst.limits;solver=solver_path or R/'solvers'/f'{method}.py';PROCESSES.clear();BUDGETS.clear()
 with tempfile.TemporaryDirectory(prefix='soka-round5-') as td:
  wd=Path(td);shutil.copy(solver,wd/'solver.py');shutil.copy(ROOT/'soka-kit/soka_sdk.py',wd/'soka_sdk.py')
  argv,env,pre=h.solver_argv('python','solver.py','local',wd,None,math.ceil(lim['cpu_time_limit_s']),lim['mem_mb'])
  env['PYTHONDONTWRITEBYTECODE']='1';start=time.time();res=h.run_solver(argv,inst,seed,cwd=wd,env=env,preexec_fn=pre);end=time.time()
 rec=res.to_dict();rec['metrics'].pop('schedule',None);ru=PROCESSES[-1].usage;paid=BUDGETS[-1]
 telemetry=None
 for line in rec['stderr_tail'].splitlines():
  try:
   t=json.loads(line)
   if isinstance(t,dict) and 'FE' in t:telemetry=t
  except (ValueError,TypeError):pass
 final_key=key(rec['final']) if rec.get('final') else None
 rec.update(method=method,instance=inst.id,base_id=inst.meta.get('base_id',inst.id),path=str(path.relative_to(ROOT)),seed=seed,
   solver_sha256=SHA(solver),data_sha256=SHA(path),effective_limits=dict(lim),budget=lim['budget_fe'],started_epoch=start,finished_epoch=end,
   child_cpu_s=ru.ru_utime+ru.ru_stime if ru else None,peak_rss_kib=ru.ru_maxrss if ru else None,memory_measurement='Linux wait4 child ru_maxrss; includes startup',
   duplicate_calls=paid.duplicates,invalid_calls=paid.invalid,paid_distinct=len(paid.seen),final_already_paid=final_key in paid.seen,
   final_first_best_rounded=final_key==paid.first_best_key,paid_best_rounded=paid.best_round,
   solver_exception='[soka_sdk] solve() error:' in rec['stderr_tail'],telemetry=telemetry,
   checkpoints_reached={k:res.fe_used>=math.ceil(float(k[:-1])/100*lim['budget_fe']) for k in res.checkpoints},
   observations='Unchanged official oracle/harness with observational wait4 and canonical duplicate/paid-archive hooks. Parent hook overhead consumes wall time equally across methods.')
 return finite_json(rec)

