"""Quantify weakness/complement only after the complete standalone panel."""
import collections,json,math,statistics
import analyze as a
R=a.R

def main():
    d=json.loads((R/'experiments/standalone-decision.json').read_text());rows=[x for x in a.read('selection') if x['method']!='sqa'];assert len(rows)==144
    selected,classic=d['selected'],d['classical'];summary=[]
    for m in d['methods']:
        rr=[x for x in rows if x['method']==m]
        early=[]
        for checkpoint in ['10%','25%','50%']:
            paired=[dict(x,fitness=x['checkpoints'][checkpoint]) for x in rows if x['method'] in [m,classic]]
            if m!=classic:early.append(dict(checkpoint=checkpoint,**a.compare(paired,m,classic)))
        stat=dict(method=m,mean_FE_fraction=statistics.mean(x['fe_used']/x['budget'] for x in rr),mean_child_CPU_s=statistics.mean(x['child_cpu_s'] for x in rr),mean_wall_s=statistics.mean(x['wall_s'] for x in rr),
                  initial_to_final_geometric_reduction_pct=100*(1-math.exp(statistics.mean(math.log(x['paid_best_rounded']/x['trace'][0][1]) for x in rr))),
                  mean_last_improvement_FE_fraction=statistics.mean(x['trace'][-1][0]/x['fe_used'] for x in rr),mean_tail_without_improvement_FE=statistics.mean(x['fe_used']-x['trace'][-1][0] for x in rr),
                  mean_mapping_CPU_s=statistics.mean((x['telemetry'] or {}).get('mapping_cpu_s',0) for x in rr),mean_kernel_CPU_s=statistics.mean((x['telemetry'] or {}).get('kernel_cpu_s',0) for x in rr),mean_decode_CPU_s=statistics.mean((x['telemetry'] or {}).get('decode_cpu_s',0) for x in rr),early=early)
        summary.append(stat)
    comp=a.compare(rows,selected,classic);runner=a.compare(rows,d['runner_up'],selected)
    out=dict(selected=selected,classical=classic,selected_vs_classical=comp,runner_up_vs_selected=runner,methods=summary,selected_winning_bases=[x for x in comp['per_workload'] if x['improvement_pct']>0],
             caution='Complete panel only. Complement is a hypothesis for fresh hybrid inputs, not evidence that an integration will improve schedules.')
    (R/'reports/standalone-diagnosis.json').write_text(json.dumps(out,indent=2)+'\n')
    print(json.dumps({k:v for k,v in out.items() if k in ['selected','classical','selected_winning_bases']}));print(json.dumps([{k:v for k,v in x.items() if k!='early'} for x in summary]))
if __name__=='__main__':main()
