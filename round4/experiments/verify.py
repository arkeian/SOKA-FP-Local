"""Completion checks over actual raw records and independent engine samples."""
from pathlib import Path
import collections, hashlib, json, math, subprocess, sys, time
import numpy as np
import run
ROOT, R = run.ROOT, run.R
sys.path.insert(0, str(ROOT / 'soka-kit'))
from soka.instance import Instance, make_limits
from soka.oracle import Oracle


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(p, value):
    p.write_text(json.dumps(value, indent=2) + '\n')


def identity(r):
    return tuple(r[k] for k in ['method', 'path', 'seed', 'solver_sha256', 'data_sha256'])


def check_power(r):
    obs = r['power_samples']
    before = [x for x in obs if x['epoch'] <= r['started_epoch']]
    gaps = [b['epoch'] - a['epoch'] for a, b in zip(obs, obs[1:])]
    valid = (len(before) >= 3 and before[-1]['epoch'] - before[0]['epoch'] >= .99
             and obs[0]['epoch'] <= r['started_epoch'] <= r['finished_epoch'] <= obs[-1]['epoch']
             and all(x['profile'] == 'performance' and x['mains'] and all(d['online'] == '1' for d in x['mains']) for x in obs)
             and all(0 < x <= 2 for x in gaps))
    assert bool(valid) == r['environment_valid']
    return bool(valid)


def plan():
    manifest = json.loads((R / 'experiments/data-manifest.json').read_text())
    cases = []
    for n in (300, 600, 1000):
        row = next(x for x in manifest['roles']['assessment'] if x['n'] == n)
        for method_role in ['winner', 'control']:
            cases.append({'role': 'assessment', 'path': row['path'], 'seed': 106001, 'method_role': method_role})
    for path in sorted((ROOT / 'soka-kit/instances').glob('P-*.json')):
        if '.oracle.' not in path.name:
            cases.append({'role': 'public', 'path': str(path.relative_to(ROOT)), 'seed': 107001, 'method_role': 'winner'})
    save(R / 'experiments/verification-plan.json', {'created_epoch': time.time(), 'cloudsim_cases': cases,
         'rule': 'Paths/seed/method roles fixed before final outcomes; resolve winner/control only from frozen selection.'})


def payload(inst, row):
    return {'vms': [dict(v, mips=float(inst.true_mips()[j])) for j, v in enumerate(inst.vms)],
            'tasks': [{'id': i, 'length': int(inst.true_lengths()[i]), 'vm': int(row['final']['assign'][i]),
                       'prio': float(row['final']['prio'][i])} for i in range(inst.n)]}


def main():
    checks, coverage, allrows, schedules, cache = {}, {}, [], [], {}
    frozen = json.loads((R / 'experiments/source-freeze.json').read_text())
    deployment = json.loads((R / 'experiments/frozen-deployment.json').read_text())
    checks['prequality_source_data_protocol_unchanged'] = all(sha(ROOT / rel) == value for rel, value in frozen['files'].items())
    protected = json.loads((R / 'experiments/prior-handoff-preservation.json').read_text())
    def prior_preserved(rel, value):
        current, snapshot = ROOT / rel, R / 'evidence/prior-handoff' / rel
        return (current.is_file() and sha(current) == value) or (snapshot.is_file() and sha(snapshot) == value)
    checks['prior_handoff_preserved'] = all(prior_preserved(rel, value) for rel, value in protected.items())
    sources_ok = limits_ok = resources_ok = archive_ok = True
    for role in ['training', 'selection', 'assessment', 'public', 'causal', 'controller']:
        pp = json.loads((R / 'experiments' / (role + '-plan.json')).read_text())
        rr = [json.loads(l) for l in (R / 'results' / (role + '.jsonl')).read_text().splitlines()]
        attempts = [json.loads(l) for l in (R / 'results' / (role + '-attempts.jsonl')).read_text().splitlines()]
        jobs = {identity(x): x for x in pp['jobs']}
        first, seen_invalid = {}, 0
        for x in attempts:
            key = identity(x)
            assert key in jobs and key not in first, 'Repeated valid or unplanned attempt'
            if check_power(x):
                first[key] = x
            else:
                seen_invalid += 1
        saved = {identity(x): x for x in rr}
        complete = len(rr) == len(saved) == len(jobs) and saved.keys() == first.keys() == jobs.keys() and all(saved[k] == first[k] for k in saved)
        checks[role + '_exact_coverage_first_environment_valid'] = complete
        checks[role + '_plan_precedes_outcomes'] = pp['created_epoch'] < min(x['started_epoch'] for x in rr)
        bad = sum(x['status'] != 'OK' or not x['feasible'] or x['solver_exception'] for x in rr)
        coverage[role] = {'planned': len(jobs), 'completed': len(rr), 'attempts': len(attempts), 'environment_invalid': seen_invalid, 'algorithm_failures': bad}
        allrows.extend(dict(x, role=role) for x in rr)
        for x in rr:
            key = identity(x)
            if x['path'] not in cache:
                cache[x['path']] = Instance.load(ROOT / x['path'])
            inst = cache[x['path']]
            limits = make_limits(inst.n, inst.limits['budget_tier'])
            sources_ok &= sha(ROOT / jobs[key]['solver_path']) == x['solver_sha256'] and sha(ROOT / x['path']) == x['data_sha256']
            limits_ok &= x['effective_limits'] == inst.limits == limits and x['fe_used'] <= x['budget'] == limits['budget_fe']
            resources_ok &= (x['child_cpu_s'] is not None and x['child_cpu_s'] <= limits['cpu_time_limit_s'] + 1
                             and x['peak_rss_kib'] is not None and x['peak_rss_kib'] <= limits['mem_mb'] * 1024
                             and x['wall_s'] <= limits['wall_time_limit_s'] + .5)
            archive_ok &= x['final_already_paid'] and x['final_first_best_rounded'] and x['invalid_calls'] == x['duplicate_calls'] == 0
            oracle = Oracle(inst)
            final = x['final']
            fast = oracle.evaluate(final['assign'], final['prio'])
            detail = oracle.evaluate(final['assign'], final['prio'], detail=True)
            schedules.append({'role': role, 'method': x['method'], 'path': x['path'], 'seed': x['seed'],
                'feasible': fast.feasible, 'fast_detail_difference': abs(fast.fitness - detail.fitness),
                'saved_difference': abs(fast.fitness - x['fitness']),
                'late_count_parity': fast.metrics.get('sla_violations') == detail.metrics.get('sla_violations')})
    checks.update(exact_sources_inputs=bool(sources_ok), original_limits=bool(limits_ok), resources_within_limits=bool(resources_ok),
                  paid_first_rounded_archive=bool(archive_ok), zero_algorithm_failures=all(x['algorithm_failures'] == 0 for x in coverage.values()))
    checks['all_saved_oracle_fast_detail_parity'] = all(x['feasible'] and x['fast_detail_difference'] < 1e-8 and x['saved_difference'] < 1e-8 and x['late_count_parity'] for x in schedules)
    controller_freeze = json.loads((R / 'experiments/controller-freeze.json').read_text())
    controller_forecast = json.loads((R / 'experiments/controller-cost-forecast.json').read_text())
    controller_plan = json.loads((R / 'experiments/controller-verification-plan.json').read_text())
    first_controller = min(x['started_epoch'] for x in allrows if x['role'] == 'controller')
    checks['controller_separate_source_data_protocol_freeze'] = (
        all(sha(ROOT / rel) == value for rel, value in controller_freeze['files'].items())
        and controller_freeze['epoch'] < first_controller)
    parent_text = (R / 'solvers/r4_f.py').read_text()
    checks['controller_inherits_exact_frozen_engine_definitions'] = (
        (R / 'solvers/r4_l.py').read_text() == parent_text[:parent_text.index('def solve(p, evaluate, rng):')]
        + (R / 'src/late_acceptance.py').read_text())
    checks['controller_trigger_only_after_failed_core_selection'] = (
        deployment['winner'] == 'r4_a' and not any(x['eligible'] for x in deployment['comparisons'])
        and deployment['epoch'] < controller_freeze['epoch'])
    checks['controller_full_cost_reserved_before_outcomes'] = (
        controller_forecast['created_epoch'] < first_controller and
        controller_forecast['estimated_timed_finish_elapsed_minutes'] + controller_forecast['packaging_reserve_minutes'] <= 300)
    checks['controller_cloudsim_plan_precedes_outcomes'] = controller_plan['created_epoch'] < first_controller
    save(R / 'results/oracle-parity.json', {'schedules': len(schedules), 'cases': schedules,
        'maximum_fitness_difference': max(x['fast_detail_difference'] for x in schedules),
        'maximum_saved_difference': max(x['saved_difference'] for x in schedules),
        'late_count_mismatches': sum(not x['late_count_parity'] for x in schedules)})
    checkplan = json.loads((R / 'experiments/verification-plan.json').read_text())
    checks['verification_plan_before_final'] = checkplan['created_epoch'] < min(x['started_epoch'] for x in allrows if x['role'] == 'assessment')
    diagnostic_plan = json.loads((R / 'experiments/diagnostic-analysis-plan.json').read_text())
    checks['uncertainty_strata_declared_before_assessment'] = (
        diagnostic_plan['assessment_outcomes_unseen'] and diagnostic_plan['created_epoch'] <
        min(x['started_epoch'] for x in allrows if x['role'] == 'assessment'))
    cloud = ROOT / '.study-archive/cloudsim'
    pins = json.loads((cloud / 'dependencies.json').read_text())
    checks['cloudsim_dependency_pins'] = all(sha(cloud / x['path']) == x['sha256'] for x in pins)
    legacy = json.loads((ROOT / '.study-archive/round2/experiments/round1-preservation.json').read_text())
    legacy = legacy.get('files', legacy)
    checks['cloudsim_classes_and_source_preserved'] = all(sha(ROOT / '.study-archive' / rel) == value for rel, value in legacy.items() if rel.startswith('cloudsim/'))
    selected = []
    for case in checkplan['cloudsim_cases']:
        method = deployment[case['method_role']]
        matches = [x for x in allrows if x['role'] == case['role'] and x['path'] == case['path'] and x['seed'] == case['seed'] and x['method'] == method]
        assert len(matches) == 1
        selected.append(matches[0])
    for case in controller_plan['cases']:
        matches = [x for x in allrows if all(x[k] == case[k] for k in ['role', 'path', 'seed', 'method'])]
        assert len(matches) == 1
        selected.append(matches[0])
    cmd = ['java', '-cp', str(cloud / 'classes') + ':' + str(cloud / 'lib/*'), 'SokaCheck']
    proc = subprocess.run(cmd, input=''.join(json.dumps(payload(cache[x['path']], x)) + '\n' for x in selected), text=True, capture_output=True, timeout=150)
    assert proc.returncode == 0, proc.stderr
    engines = [json.loads(l) for l in proc.stdout.splitlines()]
    assert len(engines) == len(selected) == 15
    samples = []
    for eng, x in zip(engines, selected):
        assert 'error' not in eng, eng
        inst, final = cache[x['path']], x['final']
        expected = Oracle(inst).evaluate(final['assign'], final['prio'], detail=True)
        fe = float(np.max(np.abs(np.array(eng['finish']) - expected.metrics['finish'])))
        se = float(np.max(np.abs(np.array(eng['start']) - expected.metrics['start'])))
        late = int(np.sum(np.array(eng['finish']) - inst.deadline > .05)) if inst.deadline is not None else 0
        samples.append({'method': x['method'], 'path': x['path'], 'max_finish_error_s': fe, 'max_start_error_s': se,
                        'late': late, 'official_late': expected.metrics.get('sla_violations', 0),
                        'passed': fe <= 1e-4 and se <= 1e-4 and late == expected.metrics.get('sla_violations', 0)})
    checks['cloudsim_12_fixed_samples'] = all(x['passed'] for x in samples[:12])
    checks['cloudsim_controller_three_fixed_samples'] = all(x['passed'] for x in samples[12:])
    save(R / 'results/cloudsim-crosscheck.json', {'passed': sum(x['passed'] for x in samples), 'total': 15, 'cases': samples,
         'scope': 'Pinned8.5.7 precision adapter; independent timing, shared official objective composition'})
    checks['selection_freeze_before_final'] = max(x['finished_epoch'] for x in allrows if x['role'] == 'selection') < deployment['epoch'] < min(x['started_epoch'] for x in allrows if x['role'] == 'assessment')
    forecast = json.loads((R / 'experiments/cost-forecast-before-selection.json').read_text())
    checks['maximum_final_cost_allocated_before_selection'] = (forecast['created_epoch'] < min(x['started_epoch'] for x in allrows if x['role'] == 'selection')
        and forecast['before_selection_outcomes'] and forecast['estimated_timed_finish_elapsed_minutes'] + forecast['packaging_reserve_minutes'] <= 300)
    checks['all_source_freeze_before_training'] = frozen['epoch'] < min(x['started_epoch'] for x in allrows)
    intervals = sorted((x['started_epoch'], x['finished_epoch']) for x in allrows)
    checks['serial_optimizers'] = all(a[1] <= b[0] for a, b in zip(intervals, intervals[1:]))
    checks['default_exact_frozen_bytes'] = sha(R / 'FINAL_DELIVERY/solver.py') == deployment['default_sha256']
    checks['control_exact_frozen_bytes'] = sha(R / 'FINAL_DELIVERY/control.py') == deployment['control_sha256']
    packaged = json.loads((R / 'results/packaged-verification.json').read_text())
    checks['four_original_CLI_checks'] = packaged['passed'] == packaged['total'] == 4
    checks['prequality_tests_passed'] = '\nOK\n' in (R / 'results/tests-prequality.log').read_text()
    checks['both_exchange_and_ordering_shapes_checked'] = '\nOK\n' in (R / 'results/tests-move-shapes.log').read_text()
    checks['controller_worse_acceptance_budget_archive_guard_tests'] = '\nOK\n' in (R / 'results/tests-controller.log').read_text()
    session = json.loads((R / 'experiments/session.json').read_text())
    checks['within_original_clock'] = time.time() < session['started_epoch'] + session['ceiling_seconds']
    result = {'created_epoch': time.time(), 'elapsed_minutes': (time.time() - session['started_epoch']) / 60,
              'all_passed': all(checks.values()), 'checks': checks, 'coverage': coverage,
              'timed_runs': len(allrows), 'primary_timed_runs': sum(x['role'] != 'controller' for x in allrows),
              'controller_timed_runs': sum(x['role'] == 'controller' for x in allrows),
              'winner': deployment['winner'], 'default_sha256': deployment['default_sha256'],
              'remaining_required_work': [k for k, v in checks.items() if not v],
              'power_samples': sum(len(x['power_samples']) for x in allrows),
              'maximum_power_sample_gap_s': max(x['maximum_power_sample_gap_s'] for x in allrows)}
    save(R / 'results/completion-audit.json', result)
    print(json.dumps(result, indent=2))
    assert result['all_passed']


if __name__ == '__main__':
    if '--plan' in sys.argv:
        plan()
    else:
        main()
