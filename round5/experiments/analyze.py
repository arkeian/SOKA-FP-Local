"""Workload clustered descriptive comparisons, selection and public dashboard."""
from pathlib import Path
import collections,csv,hashlib,json,math,statistics,sys,time
import numpy as np
ROOT=Path(__file__).resolve().parents[2];R=ROOT/'round5';sys.path.insert(0,str(ROOT/'soka-kit'))
from soka.scoring import score_instance,final_score,violation_measure
from soka.oracle import round_sig
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def read(role):
 p=R/'results'/f'{role}.jsonl';return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []
def ok(r):return r['status']=='OK' and r['feasible'] and not r['solver_exception'] and r['fitness'] is not None and math.isfinite(r['fitness'])
def groups(rows):
 g=collections.defaultdict(lambda:collections.defaultdict(list))
 for r in rows:g[r['method']][r['base_id']].append(r)
 return g
def compare(rows,method,control):
 g=groups(rows);effects=[];per=[];wins=losses=ties=0
 for base in sorted(set(g[method])&set(g[control])):
  aa,bb=g[method][base],g[control][base]
  # Pair seed + exact environment path, not only method means with unequal coverage.
  a={(x['path'],x['seed']):x for x in aa};b={(x['path'],x['seed']):x for x in bb}
  if a.keys()!=b.keys() or not all(ok(x) for x in aa+bb):continue
  diffs=[math.log(a[k]['fitness']/b[k]['fitness']) for k in a];e=statistics.mean(diffs);effects.append(e)
  wins+=e<0;losses+=e>0;ties+=e==0
  per.append({'base_id':base,'log_ratio':e,'improvement_pct':100*(1-math.exp(e)),'paired_runs':len(a)})
 if effects:
  ar=np.array(effects);rng=np.random.default_rng(2026120505);bs=ar[rng.integers(0,len(ar),(10000,len(ar)))].mean(axis=1);lo,hi=np.quantile(100*(1-np.exp(bs)),[.025,.975]);imp=100*(1-math.exp(statistics.mean(effects)))
 else:imp=lo=hi=None
 return {'method':method,'control':control,'workloads':len(effects),'improvement_pct':imp,'low_pct':float(lo) if lo is not None else None,'high_pct':float(hi) if hi is not None else None,'wins':wins,'ties':ties,'losses':losses,'per_workload':per,'interval_status':'descriptive/exploratory; no multiplicity-controlled superiority claim'}
def csvwrite(name,rows):
 if not rows:return
 keys=list(dict.fromkeys(k for r in rows for k in r));
 with (R/'reports'/name).open('w') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
def summarize(role):
 rows=read(role);methods=sorted(set(r['method'] for r in rows));comparisons=[]
 for m in methods:
  for c in ['A','F','sa','tabu','random','dsb']:
   if c in methods and m!=c:comparisons.append(compare(rows,m,c))
 summary=[];early=[];components=[]
 for m in methods:
  rr=[r for r in rows if r['method']==m];goods=[r for r in rr if ok(r)]
  summary.append({'method':m,'runs':len(rr),'failures':len(rr)-len(goods),'mean_FE_fraction':statistics.mean(r['fe_used']/r['budget'] for r in rr),'mean_wall_s':statistics.mean(r['wall_s'] for r in rr),
    'mean_child_CPU_s':statistics.mean(r['child_cpu_s'] for r in rr if r['child_cpu_s'] is not None),'peak_RSS_kib':max(r['peak_rss_kib'] or 0 for r in rr),'duplicate_calls':sum(r['duplicate_calls'] for r in rr),'invalid_calls':sum(r['invalid_calls'] for r in rr),'unpaid_finals':sum(not r['final_already_paid'] for r in rr),'non_first_best_rounded_finals':sum(not r['final_first_best_rounded'] for r in rr),
    'evaluations_per_child_CPU_second':sum(r['fe_used'] for r in rr)/sum(r['child_cpu_s'] for r in rr if r['child_cpu_s'])})
  for k in ['10%','25%','50%']:
   for r in rr:early.append({'role':role,'method':m,'instance':r['instance'],'base_id':r['base_id'],'seed':r['seed'],'checkpoint':k,'fitness':r['checkpoints'].get(k),'reached':r['checkpoints_reached'].get(k),'official_padding':not r['checkpoints_reached'].get(k)})
  for r in rr:
   components.append({'method':m,'instance':r['instance'],'base_id':r['base_id'],'seed':r['seed'],**{k:r['metrics'].get(k) for k in ['makespan','cost','di','sla','penalty','avg_tardiness','sla_violations']},'late_fraction':r['metrics'].get('sla_violations',0)/len(r['final']['assign']) if r.get('final') else None})
 result={'role':role,'runs':len(rows),'methods':summary,'comparisons':comparisons}
 (R/'reports'/f'{role}-summary.json').write_text(json.dumps(result,indent=2));csvwrite(f'{role}-comparisons.csv',[{k:v for k,v in x.items() if k!='per_workload'} for x in comparisons]);csvwrite(f'{role}-early.csv',early);csvwrite(f'{role}-components.csv',components)
 if role.endswith('public'):public(rows,prefix=role[:-6])
 return result

def public(rows,prefix=''):
 out=[];scores={};by=collections.defaultdict(lambda:collections.defaultdict(list))
 for r in rows:by[r['method']][r['instance']].append(r)
 for m,instances in by.items():
  parts=[]
  for iid,rr in instances.items():
   pub=json.loads((ROOT/rr[0]['path']).read_text());a=pub['anchors'];fits=[r['fitness'] if ok(r) else math.inf for r in rr];med=statistics.median(fits);best=min(fits);bks=a['A3']
   s=score_instance(fits,[r['checkpoints'] for r in rr],a,[violation_measure(r['metrics'],pub['weights'].get('lambda',3)) if r['feasible'] else None for r in rr],pub.get('compliance_refs'));parts.append(s)
   out.append({'method':m,'instance':iid,'seeds':len(rr),'median':med,'best':best,'worst':max(fits),'seed_population_stddev':statistics.pstdev(fits) if all(math.isfinite(f) for f in fits) else None,'BKS':bks,
    'median_gap_pct':100*(med-bks)/bks,'median_required_reduction_pct':100*(med-bks)/med,
    'best_gap_pct':100*(best-bks)/bks,'best_required_reduction_pct':100*(best-bks)/best,
    'exact_BKS_hits':sum(x<=bks for x in fits),'rounded_feedback_BKS_hits':sum((r['paid_best_rounded'] if ok(r) and r.get('paid_best_rounded') is not None else math.inf)<=round_sig(bks) for r in rr),
    'median_rounded':statistics.median(r['paid_best_rounded'] if ok(r) and r.get('paid_best_rounded') is not None else math.inf for r in rr),'BKS_rounded':round_sig(bks),**s})
  scores[m]=final_score(parts)
 csvwrite(prefix+'public-BKS-dashboard.csv',out);(R/'reports'/(prefix+'public-rubric.json')).write_text(json.dumps(scores,indent=2))
 (R/'reports'/(prefix+'public-score-scope.json')).write_text(json.dumps({'instances_by_method':{m:sorted(v) for m,v in by.items()},'all_six_public_instances':all(len(v)==6 for v in by.values()),'label':'Six-instance local rubric' if all(len(v)==6 for v in by.values()) else 'Partial-instance diagnostic; not the complete six-instance rubric','anchors':'unchanged organizer anchors'},indent=2))
 return out,scores

def rank(rows,methods):
 g=groups(rows);by={}
 for m in methods:
  rr=[r for r in rows if r['method']==m]
  if not rr or not all(ok(r) for r in rr):by[m]=math.inf;continue
  by[m]=statistics.mean(statistics.mean(math.log(x['fitness']) for x in xs) for xs in g[m].values())
 return sorted(by,key=lambda m:(by[m],m)),by

