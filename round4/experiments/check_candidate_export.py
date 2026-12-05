"""Original-CLI checks for the exact promising controller export."""
from pathlib import Path
import json, os, shutil, subprocess, time
import run
ROOT, R = run.ROOT, run.R


def main():
    source, export = R / 'solvers/r4_l.py', R / 'FINAL_DELIVERY/candidate_solver.py'
    assert not (R / 'results/candidate-cli-verification.json').exists()
    shutil.copy2(source, export)
    expected = run.h.SHA(source)
    assert run.h.SHA(export) == expected
    manifest = json.loads((R / 'experiments/data-manifest.json').read_text())
    large = next(x for x in manifest['roles']['assessment'] if x['n'] == 1000 and x['m'] == 64 and x['factors']['tier'] == 'normal')
    jobs = [{'label': label, 'path': path, 'source_sha256': expected, 'seed': 109001}
            for label, path in [('tight', 'soka-kit/instances/P-G-T.json'), ('largest', large['path'])]]
    run.save(R / 'experiments/candidate-cli-plan.json', {'created_epoch': time.time(), 'jobs': jobs,
        'purpose': 'Exact export functional/resource verification; no controller tuning or deployment selection.'})
    session = json.loads((R / 'experiments/session.json').read_text())
    deadline = session['started_epoch'] + session['dispatch_cutoff_seconds']
    records = []
    for job in jobs:
        while True:
            mon = run.Monitor()
            mon.preflight(deadline)
            start = time.time()
            argv = [str(ROOT / '.venv/bin/python'), str(ROOT / 'soka-kit/judge.py'), 'run', str(export),
                    '--instance', str(ROOT / job['path']), '--seed', '109001', '--sdk', str(ROOT / 'soka-kit/soka_sdk.py'), '--json']
            proc = run.h.OriginalPopen(argv, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1'))
            mon.start(proc)
            try:
                stdout, stderr = proc.communicate(timeout=120)
            finally:
                samples = mon.finish()
            end = time.time()
            gaps = [b['epoch'] - a['epoch'] for a, b in zip(samples, samples[1:])]
            valid = all(x['valid'] for x in samples) and max(gaps) <= 2
            rec = {'job': job, 'argv': argv, 'started_epoch': start, 'finished_epoch': end,
                   'returncode': proc.returncode, 'power_samples': samples, 'environment_valid': valid,
                   'result': json.loads(stdout), 'outer_stderr': stderr,
                   'exact_source_unchanged': run.h.SHA(export) == run.h.SHA(source) == expected}
            with (R / 'results/candidate-cli-attempts.jsonl').open('a') as f:
                f.write(json.dumps(rec) + '\n')
            if valid:
                records.append(rec)
                break
        print(json.dumps({'label': job['label'], 'status': rec['result']['status'], 'FE': rec['result']['fe_used']}), flush=True)
    passed = sum(x['returncode'] == 0 and x['result']['status'] == 'OK' and x['result']['feasible'] and x['exact_source_unchanged'] for x in records)
    run.save(R / 'results/candidate-cli-verification.json', {'created_epoch': time.time(), 'passed': passed,
        'total': len(records), 'source_sha256': expected, 'runs': records})
    assert passed == len(records) == 2


if __name__ == '__main__':
    main()
