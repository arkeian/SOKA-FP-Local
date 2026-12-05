"""Stop only this study's stage_b.py, at an inter-job boundary with no child."""
from pathlib import Path
import json,os,signal,time
ROOT=Path(__file__).resolve().parents[2];R=ROOT/'round5'
matches=[]
for p in Path('/proc').iterdir():
    if not p.name.isdigit():continue
    try:
        args=(p/'cmdline').read_bytes().split(b'\0')
        if b'round5/experiments/stage_b.py' in args and (p/'cwd').resolve()==ROOT:matches.append(int(p.name))
    except OSError:continue
assert len(matches)==1,matches
pid=matches[0];start=time.time()
while time.time()-start<90:
    children=Path(f'/proc/{pid}/task/{pid}/children').read_text().split()
    if not children:
        os.kill(pid,signal.SIGSTOP);time.sleep(.01)
        children=Path(f'/proc/{pid}/task/{pid}/children').read_text().split()
        if not children:
            os.kill(pid,signal.SIGTERM);os.kill(pid,signal.SIGCONT)
            report={'epoch':time.time(),'stage_pid':pid,'method':'SIGTERM at child-free inter-job boundary; no optimizer child terminated',
                    'completed':len((R/'results/selection.jsonl').read_text().splitlines()),
                    'reason':'SQA adjacent Trotter replicas updated synchronously; exclude this port, no family efficacy claim'}
            (R/'experiments/stage-B-boundary-stop.json').write_text(json.dumps(report,indent=2)+'\n')
            print(json.dumps(report),flush=True);break
        os.kill(pid,signal.SIGCONT)
    time.sleep(.05)
else:raise TimeoutError('No safe boundary; no process killed')
