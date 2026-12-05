from pathlib import Path
import ast,hashlib,json,time
R=Path(__file__).resolve().parents[1]


def build(method):
    parts=[(R/'src'/x).read_text() for x in ['physics.py','kernels.py','mapping.py','scheduler.py']]
    parts[-1]=parts[-1].replace("KERNEL='dsb'",f'KERNEL={method!r}')
    data='\n\n'.join(parts);ast.parse(data)
    p=R/'solvers'/f'{method}.py';p.parent.mkdir(exist_ok=True);p.write_text(data)
    assert p.stat().st_size<1_000_000
    return str(p.relative_to(R)),hashlib.sha256(p.read_bytes()).hexdigest()


if __name__=='__main__':
    sources=dict(build(m) for m in ['dsb','tesb','simcim','sqa','sa','tabu','random'])
    (R/'experiments/build-manifest.json').write_text(json.dumps({'epoch':time.time(),'sources':sources},indent=2)+'\n')
    print(json.dumps(sources))
