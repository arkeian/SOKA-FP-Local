"""Reanalyse completed records, including the matched 2x2 interaction."""
import collections, json, math, statistics, time
import numpy as np
import analyze as a
R = a.R


def interaction(rows):
    by = collections.defaultdict(dict)
    for r in rows:
        if r['method'] in ['r4_f', 'r4_c', 'r4_d', 'r4_e']:
            by[(r['base_id'], r['path'], r['seed'])][r['method']] = r
    grouped, failed = collections.defaultdict(list), []
    for key, mm in sorted(by.items()):
        if set(mm) != {'r4_f', 'r4_c', 'r4_d', 'r4_e'} or not all(a.ok(x) for x in mm.values()):
            failed.append(key)
            continue
        delta = math.log(mm['r4_e']['fitness']) + math.log(mm['r4_f']['fitness']) - math.log(mm['r4_c']['fitness']) - math.log(mm['r4_d']['fitness'])
        grouped[key[0]].append(delta)
    values = np.array([statistics.mean(v) for _, v in sorted(grouped.items())])
    if not len(values):
        return {'bases': 0, 'missing_or_failed_pairs': failed}
    boot = np.random.default_rng(2026120404).choice(values, (10000, len(values))).mean(axis=1)
    lo, hi = np.quantile(100 * (1 - np.exp(boot)), [.025, .975])
    return {'bases': len(values), 'paired_environments': sum(len(v) for v in grouped.values()),
            'formula': 'log(E)+log(F)-log(C)-log(D); positive percentage means better-than-multiplicative interaction',
            'interaction_pct': 100 * (1 - math.exp(float(values.mean()))),
            'low_pct': float(lo), 'high_pct': float(hi), 'missing_or_failed_pairs': failed,
            'scope': 'Workload-clustered exploratory interaction, not confirmatory synergy proof'}


def main():
    results = {}
    manifest = json.loads((R / 'experiments/data-manifest.json').read_text())
    assessment_meta = {x['path']: x for x in manifest['roles']['assessment']}
    for role in ['training', 'selection', 'assessment', 'public', 'causal', 'controller']:
        rows = a.read(role)
        if not rows:
            continue
        diag = {'runs': len(rows), 'interaction': interaction(rows), 'methods': {}}
        for m in sorted({r['method'] for r in rows}):
            rr = [r for r in rows if r['method'] == m]
            counters = collections.defaultdict(lambda: collections.Counter())
            for row in rr:
                for kind, values in (row.get('telemetry') or {}).get('proposal_types', {}).items():
                    counters[kind].update(values)
            diag['methods'][m] = {'feature_counts': {k: dict(v) for k, v in counters.items()},
                'robust_scored': sum((r.get('telemetry') or {}).get('robust_scored', 0) for r in rr),
                'robust_truncated_batches': sum((r.get('telemetry') or {}).get('robust_truncated_batches', 0) for r in rr),
                'chain_steps_attempted': sum((r.get('telemetry') or {}).get('chain_steps', 0) for r in rr),
                'accepted_better': sum((r.get('telemetry') or {}).get('accepted_better', 0) for r in rr),
                'accepted_worse': sum((r.get('telemetry') or {}).get('accepted_worse', 0) for r in rr),
                'accepted_neutral': sum((r.get('telemetry') or {}).get('accepted_neutral', 0) for r in rr),
                'wall_limited_partial_FE': sum(r['fe_used'] < r['budget'] and r['wall_s'] >= .8 * r['effective_limits']['wall_time_limit_s'] for r in rr),
                'unpaid_returns': sum(not r['final_already_paid'] for r in rr),
                'non_first_rounded_best': sum(not r['final_first_best_rounded'] for r in rr),
                'duplicate_paid': sum(r['duplicate_calls'] for r in rr), 'invalid_paid': sum(r['invalid_calls'] for r in rr)}
        results[role] = diag
        if role == 'assessment':
            diag['uncertainty_strata'] = {}
            for family in sorted({x['factors']['error'] for x in assessment_meta.values()}):
                paths = [p for p, x in assessment_meta.items() if x['factors']['error'] == family]
                subset = [x for x in rows if x['path'] in paths]
                diag['uncertainty_strata'][family] = {
                    'robust_without_chain': a.compare(subset, 'r4_d', 'r4_f'),
                    'robust_with_chain': a.compare(subset, 'r4_e', 'r4_c'),
                    'achieved_error_slopes': [assessment_meta[p]['error_slope'] for p in paths],
                    'median_est_actual_ratios': [assessment_meta[p]['median_est_actual'] for p in paths],
                    'scope': 'Three bases per error family; descriptive stratification, other design factors also vary.'}
    (R / 'reports/diagnostics.json').write_text(json.dumps({'created_epoch': time.time(), 'roles': results}, indent=2) + '\n')
    print({k: v['interaction'] for k, v in results.items()})


if __name__ == '__main__':
    main()
