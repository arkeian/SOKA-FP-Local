"""Prevent invalid legacy-kernel statistics being interpreted as SQA efficacy."""
from pathlib import Path
import csv,json
R=Path(__file__).resolve().parents[1]
def status(method):return 'invalid synchronous-replica port; engineering diagnostic only' if method=='sqa' else 'valid implementation'
def main():
    for role in ['screen','probes','selection']:
        p=R/'reports'/f'{role}-summary.json'
        if not p.exists():continue
        summary=json.loads(p.read_text());summary['mechanism_validity_note']='Original method ID sqa is an invalid synchronous-replica implementation. Its raw results/costs are preserved as engineering diagnostics. Valid repaired SQA uses method ID sqa_fixed in separate paired screen/probes.'
        for row in summary['methods']:row['mechanism_status']=status(row['method'])
        for row in summary['comparisons']:row['comparison_status']=status('sqa' if 'sqa' in [row['method'],row['control']] else row['method'])
        p.write_text(json.dumps(summary,indent=2)+'\n')
        for suffix in ['comparisons','early','components']:
            p=R/'reports'/f'{role}-{suffix}.csv'
            if not p.exists():continue
            with p.open() as f:rows=list(csv.DictReader(f))
            for row in rows:row['mechanism_status']=status('sqa' if 'sqa' in [row['method'],row.get('control')] else row['method'])
            if rows:
                with p.open('w') as f:
                    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    print('Legacy SQA summaries labelled; raw schedules, attempts and freezes unchanged.')
if __name__=='__main__':main()
