"""Independent confirmation audit using frozen core physics and power checks."""
from pathlib import Path
import collections, hashlib, json, math, subprocess, sys, time
import numpy as np
C = Path(__file__).resolve().parents[1]
CORE, ROOT = C.parent, C.parent.parent
sys.path.insert(0, str(CORE / 'experiments'))
import analyze as a
import verify as v
a.R = C
from soka.instance import Instance, make_limits
from soka.oracle import Oracle
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def save(name, value):
    (C / 'results' / name).write_text(json.dumps(value, indent=2) + '\n')


def ident(x):
    return tuple(x[k] for k in ['method', 'path', 'seed', 'solver_sha256', 'data_sha256'])


def main():
    checks, coverage, rows, cache, parity = {}, {}, [], {}, []
    protocol = json.loads((C / 'experiments/protocol.json').read_text())
    session = json.loads((C / 'experiments/session.json').read_text())
    freeze = json.loads((C / 'experiments/source-freeze.json').read_text())
    decision = json.loads((C / 'experiments/release-decision.json').read_text())
    for base, name, label in [(CORE, 'source-freeze.json', 'core'), (CORE, 'controller-freeze.json', 'pilot'), (C, 'source-freeze.json', 'confirmation')]:
        f = json.loads((base / 'experiments' / name).read_text())
        checks[label + '_frozen_sources_data_protocol'] = all(sha(ROOT / p) == h for p, h in f['files'].items())
    checks['inherited_runner_harness_analysis_unchanged'] = all(sha(ROOT / p) == h for p, h in protocol['inherited_code'].items())
    checks['sealed_core_bundle_unchanged'] = sha(ROOT / 'evidence/round4-study.zip') == protocol['core_bundle_sha256']
    core_audit = json.loads((CORE / 'results/completion-audit.json').read_text())
    checks['core_408_historically_passed'] = core_audit['all_passed'] and core_audit['timed_runs'] == 408
    candidate_cli = json.loads((CORE / 'results/candidate-cli-verification.json').read_text())
    checks['unchanged_L_exact_original_CLI_export'] = candidate_cli['passed'] == 2 and sha(CORE / 'solvers/r4_l.py') == candidate_cli['source_sha256']
    checks['nomination_pilot_raw_unchanged'] = sha(CORE / 'results/controller.jsonl') == protocol['pilot_raw_sha256']
    resources = limits_ok = archive_ok = sources_ok = True
    for role, expected_count in [('validation', 72), ('public', 36)]:
        plan = json.loads((C / 'experiments' / (role + '-plan.json')).read_text())
        rr = a.read(role)
        attempts = [json.loads(x) for x in (C / 'results' / (role + '-attempts.jsonl')).read_text().splitlines()]
        jobs = {ident(x): x for x in plan['jobs']}
        first, invalid = {}, 0
        for x in attempts:
            key = ident(x)
            assert key in jobs and key not in first
            if v.check_power(x):
                first[key] = x
            else:
                invalid += 1
        saved = {ident(x): x for x in rr}
        checks[role + '_exact_coverage_first_environment_valid'] = len(rr) == len(saved) == len(jobs) == expected_count and saved.keys() == jobs.keys() == first.keys() and all(saved[k] == first[k] for k in saved)
        checks[role + '_plan_before_outcomes'] = plan['created_epoch'] < min(x['started_epoch'] for x in rr)
        coverage[role] = {'planned': len(jobs), 'completed': len(rr), 'attempts': len(attempts), 'environment_invalid': invalid,
                          'algorithm_failures': sum(not a.ok(x) for x in rr)}
        rows += [dict(x, role=role) for x in rr]
        for x in rr:
            path = x['path']
            if path not in cache:
                cache[path] = Instance.load(ROOT / path)
            inst = cache[path]
            lim = make_limits(inst.n, inst.limits['budget_tier'])
            sources_ok &= sha(ROOT / jobs[ident(x)]['solver_path']) == x['solver_sha256'] and sha(ROOT / path) == x['data_sha256']
            limits_ok &= inst.limits == x['effective_limits'] == lim and x['fe_used'] <= x['budget'] == lim['budget_fe']
            resources &= x['child_cpu_s'] is not None and x['child_cpu_s'] <= lim['cpu_time_limit_s'] + 1 and x['wall_s'] <= lim['wall_time_limit_s'] + .5 and x['peak_rss_kib'] is not None and x['peak_rss_kib'] <= lim['mem_mb'] * 1024
            archive_ok &= x['final_already_paid'] and x['final_first_best_rounded'] and x['invalid_calls'] == x['duplicate_calls'] == 0
            oracle = Oracle(inst)
            fast = oracle.evaluate(x['final']['assign'], x['final']['prio'])
            detailed = oracle.evaluate(x['final']['assign'], x['final']['prio'], detail=True)
            parity.append({'role': role, 'method': x['method'], 'path': path, 'seed': x['seed'], 'feasible': fast.feasible,
                           'saved_difference': abs(fast.fitness - x['fitness']), 'fast_detail_difference': abs(fast.fitness - detailed.fitness),
                           'late_count_equal': fast.metrics.get('sla_violations') == detailed.metrics.get('sla_violations')})
    checks.update(sources_and_inputs=bool(sources_ok), original_per_instance_limits=bool(limits_ok), original_resources=bool(resources), paid_first_rounded_archive=bool(archive_ok))
    checks['zero_algorithm_failures'] = all(x['algorithm_failures'] == 0 for x in coverage.values())
    checks['all_108_Oracle_saved_fast_detail_parity'] = all(x['feasible'] and x['saved_difference'] < 1e-8 and x['fast_detail_difference'] < 1e-8 and x['late_count_equal'] for x in parity)
    save('oracle-parity.json', {'cases': parity, 'total': len(parity)})
    checks['confirmation_freeze_before_validation'] = freeze['epoch'] < min(x['started_epoch'] for x in rows)
    validation = [x for x in rows if x['role'] == 'validation']
    comparisons = [a.compare(validation, 'r4_l', parent) for parent in ['r4_a', 'r4_f']]
    for cmp in comparisons:
        cmp['passed'] = cmp['workloads'] == 12 and cmp['improvement_pct'] >= 1 and cmp['low_pct'] > 0 and cmp['wins'] > 6 and all(a.ok(x) for x in validation)
    checks['release_gate_independently_recomputed'] = comparisons == decision['comparisons'] and decision['released'] == all(x['passed'] for x in comparisons)
    checks['release_decision_before_public'] = max(x['finished_epoch'] for x in validation) < decision['epoch'] < min(x['started_epoch'] for x in rows if x['role'] == 'public')
    checks['release_validation_raw_hash'] = sha(C / 'results/validation.jsonl') == decision['validation_raw_sha256']
    checks['exact_frozen_delivery'] = sha(C / 'FINAL_DELIVERY/solver.py') == decision['default_sha256'] and sha(C / 'FINAL_DELIVERY/control.py') == decision['control_sha256']
    manifest = json.loads((C / 'experiments/data-manifest.json').read_text())
    contingency = collections.Counter((x['n'], x['factors']['error']) for x in manifest['validation'])
    checks['size_x_error_balance'] = len(contingency) == 12 and set(contingency.values()) == {1}
    checks['fresh_master_stream'] = manifest['master_seed'] == 2026120424
    new_indices = [i for x in manifest['validation'] for i in (x['raw_record_indices'] or [])]
    old = json.loads((ROOT / '.study-archive/round3/reports/source-overlap-audit.json').read_text())
    used = set(old['round2_used_lines']) | set(old['new_lines'])
    for x in old['round1_source_indices_reconstructed']:
        used.update(x['source_lines'])
    used.update(json.loads((CORE / 'reports/source-overlap-audit.json').read_text())['new_record_indices'])
    checks['fresh_SDSC_custom_record_ids'] = len(new_indices) == len(set(new_indices)) and not used.intersection(new_indices)
    checks['all_manifest_public_and_oracle_hashes'] = all(sha(ROOT / x['path']) == x['sha256'] and sha(ROOT / x['oracle_path']) == x['oracle_sha256'] for x in manifest['validation'])
    checkplan = json.loads((C / 'experiments/verification-plan.json').read_text())
    checks['physical_samples_prespecified'] = checkplan['created_epoch'] < min(x['started_epoch'] for x in rows)
    selected = []
    for case in checkplan['cloudsim_cases']:
        matches = [x for x in rows if all(x[k] == case[k] for k in ['role', 'method', 'path', 'seed'])]
        assert len(matches) == 1
        selected.append(matches[0])
    cloud = ROOT / '.study-archive/cloudsim'
    pins = json.loads((cloud / 'dependencies.json').read_text())
    checks['pinned_CloudSim_dependencies'] = all(sha(cloud / x['path']) == x['sha256'] for x in pins)
    legacy = json.loads((ROOT / '.study-archive/round2/experiments/round1-preservation.json').read_text())
    legacy = legacy.get('files', legacy)
    checks['pinned_CloudSim_classes_source'] = all(sha(ROOT / '.study-archive' / p) == h for p, h in legacy.items() if p.startswith('cloudsim/'))
    proc = subprocess.run(['java', '-cp', str(cloud / 'classes') + ':' + str(cloud / 'lib/*'), 'SokaCheck'],
        input=''.join(json.dumps(v.payload(cache[x['path']], x)) + '\n' for x in selected), text=True, capture_output=True, timeout=150)
    assert proc.returncode == 0, proc.stderr
    engines = [json.loads(x) for x in proc.stdout.splitlines()]
    assert len(engines) == len(selected) == 9
    physical = []
    for eng, x in zip(engines, selected):
        assert 'error' not in eng, eng
        inst = cache[x['path']]
        detail = Oracle(inst).evaluate(x['final']['assign'], x['final']['prio'], detail=True)
        fe = float(np.max(np.abs(np.array(eng['finish']) - detail.metrics['finish'])))
        se = float(np.max(np.abs(np.array(eng['start']) - detail.metrics['start'])))
        late = int(np.sum(np.array(eng['finish']) - inst.deadline > .05))
        physical.append({'method': x['method'], 'path': x['path'], 'max_finish_error_s': fe, 'max_start_error_s': se,
                         'passed': fe <= 1e-4 and se <= 1e-4 and late == detail.metrics['sla_violations']})
    checks['all_nine_CloudSim_samples'] = all(x['passed'] for x in physical)
    save('cloudsim-crosscheck.json', {'passed': sum(x['passed'] for x in physical), 'total': 9, 'cases': physical,
        'scope': 'Independent timing with pinned8.5.7 precision adapter; shared official objective composition.'})
    intervals = sorted((x['started_epoch'], x['finished_epoch']) for x in rows)
    checks['serial_optimizers'] = all(x[1] <= y[0] for x, y in zip(intervals, intervals[1:]))
    checks['all_dispatch_before_cutoff'] = max(x['started_epoch'] for x in rows) < session['started_epoch'] + session['dispatch_cutoff_seconds']
    checks['within_bounded_confirmation_clock'] = time.time() < session['started_epoch'] + session['ceiling_seconds']
    result = {'created_epoch': time.time(), 'elapsed_minutes': (time.time() - session['started_epoch']) / 60,
        'all_passed': all(checks.values()), 'checks': checks, 'coverage': coverage, 'timed_runs': len(rows),
        'total_R4_timed_runs': 408 + len(rows), 'released': decision['released'], 'default_method': decision['default_method'],
        'remaining_required_work': [k for k, value in checks.items() if not value],
        'power_samples': sum(len(x['power_samples']) for x in rows), 'maximum_power_sample_gap_s': max(x['maximum_power_sample_gap_s'] for x in rows)}
    save('completion-audit.json', result)
    print(json.dumps(result, indent=2))
    assert result['all_passed']


if __name__ == '__main__':
    main()
