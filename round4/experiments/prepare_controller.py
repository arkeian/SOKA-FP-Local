"""Prospective bounded priority-7 diagnostic after the core selection failed."""
from pathlib import Path
import collections, hashlib, json, time
import numpy as np
import setup, run
ROOT, R = run.ROOT, run.R
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    assert not (R / 'experiments/controller-plan.json').exists()
    deployment = json.loads((R / 'experiments/frozen-deployment.json').read_text())
    assert deployment['winner'] == 'r4_a' and not any(x['eligible'] for x in deployment['comparisons'])
    # Inherit exact definitions, not the original solve/entry point.
    parent = (R / 'solvers/r4_f.py').read_text()
    source = parent[:parent.index('def solve(p, evaluate, rng):')] + (R / 'src/late_acceptance.py').read_text()
    solver = R / 'solvers/r4_l.py'
    assert not solver.exists()
    solver.write_text(source)
    master = np.random.SeedSequence(2026120414)
    ds, bs, es = master.spawn(3)
    design, streams = setup.g.balanced_design(ds, 12)
    erng = np.random.default_rng(es)
    for n in setup.g.SIZES:
        indices = [i for i, x in enumerate(design) if x['size'] == n]
        for i, mode in zip(indices, erng.permutation(['negative', 'positive', 'under', 'over_short'])):
            design[i]['error'] = str(mode)
    seeds, records = bs.spawn(12), []
    for i, factors in enumerate(design):
        inst, _ = setup.g.make_base('controller', i, factors, seeds[i])
        inst.id = f'r4-controller-{i:03}'
        inst.meta.update(round=4, base_id=inst.id)
        pub, oracle = inst.save(R / 'fixtures/controller')
        records.append({'path': str(pub.relative_to(ROOT)), 'oracle_path': str(oracle.relative_to(ROOT)),
                        'sha256': sha(pub), 'oracle_sha256': sha(oracle), 'n': inst.n, 'm': inst.m,
                        **inst.meta, 'design_streams': streams, 'error_column_stream': list(es.spawn_key)})
    assert len(collections.Counter((x['n'], x['factors']['error']) for x in records)) == 12
    run.save(R / 'experiments/controller-data-manifest.json', {'created_epoch': time.time(),
        'master_seed': 2026120414, 'records': records, 'generator_parent_sha256': sha(ROOT / '.study-archive/round2/experiments/generate.py')})
    run.make_plan('controller', ['r4_a', 'r4_f', 'r4_l'], [x['path'] for x in records], [110001])
    # Reserve all committed stages and all 36 diagnostic runs before any pilot outcome.
    prior = json.loads((R / 'experiments/cost-forecast-before-selection.json').read_text())
    session = json.loads((R / 'experiments/session.json').read_text())
    def cost(job, new_controller=False):
        inst = setup.g.Instance.load(ROOT / job['path'])
        if new_controller:
            return .9 * inst.limits['wall_time_limit_s'] + 1.5
        size = {500: 600, 800: 1000}.get(inst.n, inst.n)
        key = str((size, inst.limits['budget_tier']))
        proxy_wall = {300: 30, 600: 50, 1000: 80}[size]
        return min(.9 * proxy_wall, 1.15 * prior['observed_size_tier_max_wall_s'][key]) + 1.2
    pending = []
    for role in ['assessment', 'public', 'causal']:
        jobs = json.loads((R / 'experiments' / (role + '-plan.json')).read_text())['jobs']
        path = R / 'results' / (role + '.jsonl')
        completed = {run.key(json.loads(x)) for x in path.read_text().splitlines()} if path.exists() else set()
        pending.extend(job for job in jobs if run.key(job) not in completed)
    controller_jobs = json.loads((R / 'experiments/controller-plan.json').read_text())['jobs']
    main_seconds = sum(cost(x) for x in pending) + 180
    pilot_seconds = sum(cost(x, x['method'] == 'r4_l') for x in controller_jobs)
    elapsed = (time.time() - session['started_epoch']) / 60
    forecast = {'created_epoch': time.time(), 'elapsed_minutes': elapsed,
        'pending_main_runs': len(pending), 'pending_main_plus_four_CLI_seconds': main_seconds,
        'controller_runs': 36, 'controller_seconds': pilot_seconds, 'prequality_test_allowance_seconds': 60,
        'estimated_timed_finish_elapsed_minutes': elapsed + (main_seconds + pilot_seconds + 60) / 60,
        'packaging_reserve_minutes': 30,
        'basis': 'Original15%observed-max/cap90%wall for A/F and remaining main; L90%officialwall+1.5s. Remaining identities counted before pilot. Estimate, not bound.'}
    run.save(R / 'experiments/controller-cost-forecast.json', forecast)
    assert forecast['estimated_timed_finish_elapsed_minutes'] <= 270, forecast
    run.save(R / 'experiments/controller-protocol.json', {'created_epoch': time.time(),
        'trigger': 'All six eligible new core/priority candidates failed original selection gates; winnerA remains frozen.',
        'main_selection_sha256': sha(R / 'experiments/frozen-deployment.json'), 'method': 'QSNS + Late Acceptance',
        'history_length': 50, 'acceptance': 'Best paid candidate per batch; accept<=current or<history[index]; overwrite history with resulting current.',
        'archive': 'First strict rounded best over every paid candidate; independent of current acceptance.',
        'controls': ['r4_a', 'r4_f'], 'fresh_bases': 12, 'seeds': [110001], 'runs': 36,
        'purpose': 'Bounded priority7 diagnostic with matched engine and original control; no parameter tuning or main deployment reselection.',
        'analysis': 'All12base paired log ratios and workload bootstrap; report gains/losses and worse/neutral acceptances.',
        'limits_and_power': 'Same original limits, serial optimizer, first environment-valid retention.',
        'exclusions': ['ALNS', 'NN', 'Bayes', 'MILP', 'instance-family routing'],
        'execution_order': 'After all committed main optimizer stages; before independent verification/packaging.'})
    files = [solver, R / 'src/late_acceptance.py', Path(__file__), R / 'tests/test_controller.py']
    files += [R / 'experiments' / name for name in ['controller-protocol.json', 'controller-plan.json', 'controller-data-manifest.json', 'controller-cost-forecast.json']]
    files += [ROOT / x[k] for x in records for k in ['path', 'oracle_path']]
    run.save(R / 'experiments/controller-freeze.json', {'epoch': time.time(),
        'files': {str(p.relative_to(ROOT)): sha(p) for p in files},
        'scope': 'Priority7 only; original source/data/protocol freeze unchanged. Added after core selection, before first controller test/quality outcome.'})
    print(json.dumps(forecast, indent=2))


if __name__ == '__main__':
    main()
