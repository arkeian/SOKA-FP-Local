"""Prospective stages and fixed decision gates for Round4."""
from pathlib import Path
import hashlib, json, math, shutil, statistics, sys, time
import run
import analyze as a
ROOT, R = run.ROOT, run.R
CORE = ['r4_a', 'r4_f', 'r4_b', 'r4_c', 'r4_d', 'r4_e']
ALL = CORE + ['r4_g', 'r4_x']
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + '\n')


def freeze():
    p = R / 'experiments/source-freeze.json'
    assert not p.exists()
    assert '\nOK\n' in (R / 'results/tests-prequality.log').read_text()
    assert sha(R / 'solvers/r4_a.py') == sha(ROOT / 'solver.py') == '8bc70821c3e4c2cae5c7aaade772e64e855c4c1b3d9148edb5fca46564087133'
    files = [x for folder in ['solvers', 'src', 'tests', 'experiments'] for x in (R / folder).glob('*') if x.is_file()]
    save(p, {'epoch': time.time(), 'files': {str(x.relative_to(ROOT)): sha(x) for x in sorted(files)},
             'rule': 'Sources/data/protocol/tests frozen before first quality run; no optimizer mutation from selection/final outcomes.'})


def verify_frozen():
    frozen = json.loads((R / 'experiments/source-freeze.json').read_text())
    assert all(sha(ROOT / p) == value for p, value in frozen['files'].items())


def advance():
    rows = a.read('training')
    assert len(rows) == 96
    out = []
    for m in ['r4_g', 'r4_x']:
        c = a.compare(rows, m, 'r4_f')
        failures = sum(not a.ok(x) for x in rows if x['method'] == m)
        c['advanced'] = c['improvement_pct'] >= .5 and c['wins'] > 6 and not failures
        out.append(c)
    obj = {'created_epoch': time.time(), 'raw_sha256': sha(R / 'results/training.jsonl'),
           'methods': CORE + [x['method'] for x in out if x['advanced']], 'priority_controls': out}
    save(R / 'experiments/training-advance.json', obj)
    return obj['methods']


def choose():
    rows = a.read('selection')
    methods = sorted({r['method'] for r in rows})
    assert len(rows) == len(methods) * 12
    grouped = a.groups(rows)
    means = {m: statistics.mean(statistics.mean(math.log(x['fitness']) for x in rr) for rr in grouped[m].values())
             if all(a.ok(x) for x in rows if x['method'] == m) else math.inf for m in methods}
    checks, eligible = [], []
    for m in methods:
        if m == 'r4_a':
            continue
        c = a.compare(rows, m, 'r4_a')
        c['eligible'] = c['improvement_pct'] >= 1. and c['low_pct'] > 0 and c['wins'] > 6 and math.isfinite(means[m])
        checks.append(c)
        if c['eligible']:
            eligible.append(m)
    if eligible:
        best = min(means[m] for m in eligible)
        near = [m for m in eligible if means[m] <= best + math.log(1.01)]
        complexity = {'r4_f': 0, 'r4_b': 1, 'r4_c': 1, 'r4_d': 1, 'r4_e': 2, 'r4_g': 1, 'r4_x': 1}
        winner = min(near, key=lambda m: (complexity[m], means[m], m))
    else:
        winner = 'r4_a'
    other = 'r4_a' if winner != 'r4_a' else 'r4_f'
    for name, m in [('solver.py', winner), ('control.py', other)]:
        shutil.copy2(R / 'solvers' / (m + '.py'), R / 'FINAL_DELIVERY' / name)
    result = {'epoch': time.time(), 'winner': winner, 'control': other,
              'selection_raw_sha256': sha(R / 'results/selection.jsonl'), 'mean_log_fitness': means,
              'comparisons': checks, 'default_sha256': sha(R / 'FINAL_DELIVERY/solver.py'),
              'control_sha256': sha(R / 'FINAL_DELIVERY/control.py'),
              'rule': 'Frozen selection only; final/public do not reselect.'}
    save(R / 'experiments/frozen-deployment.json', result)
    return result


def main():
    verify_frozen()
    manifest = json.loads((R / 'experiments/data-manifest.json').read_text())
    methods = advance()
    run.make_plan('selection', methods, [x['path'] for x in manifest['roles']['selection']], [105001])
    print(json.dumps({'selection_methods': methods}), flush=True)
    run.execute('selection')
    a.summarize('selection')
    frozen = choose()
    final = CORE + ([frozen['winner']] if frozen['winner'] not in CORE else [])
    pair = [frozen['winner'], frozen['control']]
    allocation = {'created_epoch': time.time(), 'assessment_methods': final, 'assessment_bases': 12,
                  'assessment_seeds': [106001, 106002], 'public_methods': pair, 'public_seeds': [107001, 107002, 107003],
                  'causal_methods': pair, 'causal_seed': 108001, 'outcomes_unseen': True}
    save(R / 'experiments/final-allocation.json', allocation)
    for role, mm, paths, seeds in [
        ('assessment', final, [x['path'] for x in manifest['roles']['assessment']], [106001, 106002]),
        ('public', pair, [str(x.relative_to(ROOT)) for x in sorted((ROOT / 'soka-kit/instances').glob('P-*.json')) if '.oracle.' not in x.name], [107001, 107002, 107003]),
        ('causal', pair, [x['path'] for x in manifest['roles']['causal']], [108001])]:
        run.make_plan(role, mm, paths, seeds)
    for role in ['assessment', 'public', 'causal']:
        verify_frozen()
        run.execute(role)
        a.summarize(role)
    print('TIMED_STUDY_COMPLETE_READY_FOR_INDEPENDENT_CHECKS', flush=True)


if __name__ == '__main__':
    main()
