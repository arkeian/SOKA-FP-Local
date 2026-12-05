"""Fixed-candidate independent validation and public diagnostic, without tuning."""
from pathlib import Path
import hashlib, importlib.util, json, shutil, sys, time
C = Path(__file__).resolve().parents[1]
CORE, ROOT = C.parent, C.parent.parent
sys.path.insert(0, str(CORE / 'experiments'))
import analyze as a
a.R = C
spec = importlib.util.spec_from_file_location('confirmation_runner', C / 'experiments/runner.py')
run = importlib.util.module_from_spec(spec); spec.loader.exec_module(run)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def save(p, obj):
    p.write_text(json.dumps(obj, indent=2) + '\n')


def check_frozen():
    for base, name in [(CORE, 'source-freeze.json'), (CORE, 'controller-freeze.json'), (C, 'source-freeze.json')]:
        obj = json.loads((base / 'experiments' / name).read_text())
        assert all(sha(ROOT / p) == value for p, value in obj['files'].items()), name


def complete(role):
    plan = json.loads((C / 'experiments' / (role + '-plan.json')).read_text())
    rows = a.read(role)
    assert len(rows) == len(plan['jobs']), (role, len(rows), len(plan['jobs']))


def main():
    session = json.loads((C / 'experiments/session.json').read_text())
    freeze_path = C / 'experiments/source-freeze.json'
    if not freeze_path.exists():
        assert session['started_epoch'] is None
        assert not list((C / 'results').glob('*.jsonl'))
        session['started_epoch'] = time.time()
        save(C / 'experiments/session.json', session)
        files = [p for folder in ['experiments', 'fixtures', 'FINAL_DELIVERY'] for p in (C / folder).rglob('*') if p.is_file() and '__pycache__' not in p.parts]
        files += [CORE / 'solvers' / (m + '.py') for m in ['r4_a', 'r4_f', 'r4_l']]
        protocol = json.loads((C / 'experiments/protocol.json').read_text())
        files += [ROOT / rel for rel in protocol['inherited_code']]
        save(freeze_path, {'epoch': time.time(), 'files': {str(p.relative_to(ROOT)): sha(p) for p in sorted(set(files))},
                          'scope': 'All fixed candidate sources, data, plans, release rule and verification cases before first independent validation outcome.'})
    check_frozen()
    run.execute('validation'); complete('validation'); a.summarize('validation')
    decision_path = C / 'experiments/release-decision.json'
    if not decision_path.exists():
        rows = a.read('validation')
        checks = [a.compare(rows, 'r4_l', parent) for parent in ['r4_a', 'r4_f']]
        failures = sum(not a.ok(x) for x in rows)
        for x in checks:
            x['passed'] = x['workloads'] == 12 and x['improvement_pct'] >= 1 and x['low_pct'] > 0 and x['wins'] > 6 and failures == 0
        released = all(x['passed'] for x in checks)
        primary, control = ('r4_l', 'r4_a') if released else ('r4_a', 'r4_f')
        for filename, method in [('solver.py', primary), ('control.py', control)]:
            shutil.copy2(CORE / 'solvers' / (method + '.py'), C / 'FINAL_DELIVERY' / filename)
        save(decision_path, {'epoch': time.time(), 'released': released, 'default_method': primary,
            'control_method': control, 'comparisons': checks, 'algorithm_failures': failures,
            'validation_raw_sha256': sha(C / 'results/validation.jsonl'),
            'default_sha256': sha(C / 'FINAL_DELIVERY/solver.py'), 'control_sha256': sha(C / 'FINAL_DELIVERY/control.py'),
            'rule': 'Fixed validation gate before public outcomes; source/history unchanged; no public reselection.'})
        print(json.dumps({'validation_release_gate': released, 'default': primary, 'comparisons': checks}), flush=True)
    check_frozen()
    run.execute('public'); complete('public'); a.summarize('public')
    print('CONFIRMATION_TIMED_COMPLETE_READY_FOR_AUDIT', flush=True)


if __name__ == '__main__':
    main()
