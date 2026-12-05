"""Fresh independent replication of the fixed positive Late Acceptance pilot."""
from pathlib import Path
import collections, gzip, hashlib, importlib.util, json, shutil, sys, time
import numpy as np
C = Path(__file__).resolve().parents[1]
CORE, ROOT = C.parent, C.parent.parent
sys.path.insert(0, str(CORE / 'experiments'))
import setup
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def save(p, value):
    p.write_text(json.dumps(value, indent=2) + '\n')


def main():
    assert not (C / 'experiments/data-manifest.json').exists()
    for name in ['results', 'reports', 'fixtures/validation', 'FINAL_DELIVERY']:
        (C / name).mkdir(parents=True, exist_ok=True)
    core_audit = json.loads((CORE / 'results/completion-audit.json').read_text())
    assert core_audit['all_passed'] and core_audit['timed_runs'] == 408
    pilot = json.loads((CORE / 'reports/decision-summary.json').read_text())['controller']
    assert all(x['improvement_pct'] >= 1 and x['low_pct'] > 0 and x['wins'] > 6 for x in pilot.values())
    original = (CORE / 'experiments/run.py').read_text()
    assert original.count('ROOT=h.ROOT;R=h.R') == 1
    runner = original.replace('ROOT=h.ROOT;R=h.R', "ROOT=h.ROOT;R=ROOT/'round4/confirmation'")
    runner = runner.replace("h.SHA(R/'experiments/harness.py')", "h.SHA(ROOT/'round4/experiments/harness.py')")
    (C / 'experiments/runner.py').write_text(runner)
    spec = importlib.util.spec_from_file_location('confirmation_runner', C / 'experiments/runner.py')
    run = importlib.util.module_from_spec(spec); spec.loader.exec_module(run)
    master = np.random.SeedSequence(2026120424)
    ds, bs, es = master.spawn(3)
    design, streams = setup.g.balanced_design(ds, 12)
    erng = np.random.default_rng(es)
    for n in setup.g.SIZES:
        indices = [i for i, x in enumerate(design) if x['size'] == n]
        for i, mode in zip(indices, erng.permutation(['negative', 'positive', 'under', 'over_short'])):
            design[i]['error'] = str(mode)
    for tier in ['normal', 'tight']:
        next(x for x in design if x['size'] == 1000 and x['tier'] == tier)['vm_count'] = 64
    old = json.loads((ROOT / '.study-archive/round3/reports/source-overlap-audit.json').read_text())
    occupied = set(old['round2_used_lines']) | set(old['new_lines'])
    for row in old['round1_source_indices_reconstructed']:
        occupied.update(row['source_lines'])
    occupied.update(json.loads((CORE / 'reports/source-overlap-audit.json').read_text())['new_record_indices'])
    raw_path = ROOT / '.study-archive/Datasets/SDSC-SP2-1998-4.2-cln.swf.gz'
    available = []
    with gzip.open(raw_path, 'rt') as f:
        for line_id, line in enumerate(f):
            if line.strip() and not line.startswith(';') and float(line.split()[3]) > 0 and line_id not in occupied:
                available.append((line_id, max(1, round(float(line.split()[3]) * 1000))))
    records, cursor = [], 0
    seeds = bs.spawn(12)
    for i, factors in enumerate(design):
        source = None
        if i in (6, 7):
            factors['distribution'] = 'weibull-withheld'
        if i >= 10:
            factors['distribution'] = 'SDSC-fresh-records'
            block = available[cursor:cursor + factors['size']]
            cursor += factors['size']
            assert len(block) == factors['size'] and not occupied.intersection(x[0] for x in block)
            occupied.update(x[0] for x in block)
            source = np.array([x[1] for x in block]), [x[0] for x in block]
        inst, _ = setup.g.make_base('confirmation-validation', i, factors, seeds[i], source)
        inst.id = f'r4-confirmation-validation-{i:03}'
        inst.meta.update(round=4, phase='confirmation', base_id=inst.id)
        pub, oracle = inst.save(C / 'fixtures/validation')
        records.append({'path': str(pub.relative_to(ROOT)), 'oracle_path': str(oracle.relative_to(ROOT)),
                        'sha256': sha(pub), 'oracle_sha256': sha(oracle), 'n': inst.n, 'm': inst.m,
                        **inst.meta, 'design_streams': streams, 'error_column_stream': list(es.spawn_key)})
    counts = collections.Counter((x['n'], x['factors']['error']) for x in records)
    assert len(counts) == 12 and set(counts.values()) == {1}
    save(C / 'experiments/data-manifest.json', {'created_epoch': time.time(), 'master_seed': 2026120424,
        'validation': records, 'raw_sha256': sha(raw_path),
        'scope': 'Fresh jobs/streams and SDSC indices excluding reconstructible prior custom+R4 records; historically consumed raw pool, public overlap unknown; stratified not factorial.'})
    solver_paths = {m: f'round4/solvers/{m}.py' for m in ['r4_a', 'r4_f', 'r4_l']}
    run.make_plan('validation', list(solver_paths), [x['path'] for x in records], [111001, 111002], solver_paths)
    public = [str(x.relative_to(ROOT)) for x in sorted((ROOT / 'soka-kit/instances').glob('P-*.json')) if '.oracle.' not in x.name]
    run.make_plan('public', ['r4_a', 'r4_l'], public, [112001, 112002, 112003], solver_paths)
    cases = [{'role': 'validation', 'method': 'r4_l', 'path': next(x['path'] for x in records if x['n'] == n), 'seed': 111001} for n in [300, 600, 1000]]
    cases += [{'role': 'public', 'method': 'r4_l', 'path': p, 'seed': 112001} for p in public]
    save(C / 'experiments/verification-plan.json', {'created_epoch': time.time(), 'cloudsim_cases': cases})
    save(C / 'experiments/protocol.json', {'created_epoch': time.time(), 'candidate': 'r4_l', 'history_length': 50,
        'pilot_raw_sha256': sha(CORE / 'results/controller.jsonl'), 'source_change': 'none',
        'nomination': 'Positive fixed one-seed pilot; validate a single candidate with fresh12basesx2seeds against originalA and matchedF.',
        'release_rule': 'For both L/A and L/F:>=1%geometric fitness reduction,lower95%descriptive bootstrap>0,>6/12base wins,zero algorithm failures. Otherwise retainA. Public does not reselect or tune.',
        'validation_runs': 72, 'public_runs': 36, 'all_outcomes_retained': True,
        'limits': 'Original per-instance SDK limits; same serial runner and first environment-valid policy.',
        'observation_scope': 'Same hooks; total observation cost depends on FE and schedules, not asserted equal across methods.',
        'inherited_code': {str(p.relative_to(ROOT)): sha(p) for p in [CORE / 'experiments' / x for x in ['run.py', 'harness.py', 'analyze.py', 'verify.py']]},
        'core_bundle_sha256': sha(ROOT / 'evidence/round4-study.zip')})
    forecast = json.loads((CORE / 'experiments/confirmation-proposal.json').read_text())['estimated_timed_minutes']
    assert forecast < 75
    save(C / 'experiments/session.json', {'started_epoch': None, 'ceiling_seconds': 5400,
        'dispatch_cutoff_seconds': 4500, 'packaging_reserve_seconds': 900,
        'forecast_timed_minutes': forecast,
        'authority': 'Continuation of active user goal and existing as-needed time authorization. Original core five-hour operational assumption completed and preserved; separate prospective bounded confirmation stage.'})
    for name, method in [('candidate.py', 'r4_l'), ('baseline.py', 'r4_a'), ('engine_control.py', 'r4_f')]:
        shutil.copy2(CORE / 'solvers' / (method + '.py'), C / 'FINAL_DELIVERY' / name)
    print(json.dumps({'fresh_validation_bases': 12, 'validation_runs': 72, 'public_runs': 36,
                      'forecast_timed_minutes': forecast, 'stage_ceiling_minutes': 90}))


if __name__ == '__main__':
    main()
