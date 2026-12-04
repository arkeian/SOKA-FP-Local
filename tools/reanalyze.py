"""Analisis deterministik rekaman tersimpan; tidak menjalankan optimizer.

Contoh: python tools/reanalyze.py --study .study-archive --output evidence/results.json
Dependensi: numpy dan modul scoring kit resmi di direktori study.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
from pathlib import Path
import statistics as st
import sys

import numpy as np


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()] if path.exists() else []


def valid(r):
    return (r['status'] == 'OK' and r.get('feasible', False)
            and r.get('fitness') is not None and math.isfinite(r['fitness'])
            and not r.get('solver_exception', '[soka_sdk] solve() error:' in r.get('stderr_tail', '')))


def base(r):
    return r.get('base_id', r.get('original_instance', r['instance']))


def compare(rr, method, control, seed):
    grouped = collections.defaultdict(dict)
    for r in rr:
        grouped[r['method']][(base(r), r['path'], r.get('tier'), r['seed'])] = r
    aa, bb = grouped[method], grouped[control]
    common = aa.keys() & bb.keys()
    effects = collections.defaultdict(list)
    failed = 0
    for key in sorted(common, key=str):
        r = aa[key]
        if not (valid(r) and valid(bb[key])):
            failed += 1
            continue
        effects[key[0]].append(math.log(r['fitness'] / bb[key]['fitness']))
    vals = np.array([st.mean(effects[k]) for k in sorted(effects)])
    if not len(vals):
        return {'method': method, 'control': control, 'failed_pairs': failed}
    boot = np.random.default_rng(seed).choice(vals, (10000, len(vals))).mean(axis=1)
    ci = np.quantile(100 * (1 - np.exp(boot)), [.025, .975])
    early = {}
    for cp in ['10%', '25%', '50%']:
        by_base = collections.defaultdict(list)
        reached_both = 0
        for key in common:
            x, y = aa[key], bb[key]
            fx, fy = x.get('checkpoints', {}).get(cp), y.get('checkpoints', {}).get(cp)
            reached_both += bool(x.get('checkpoints_reached', {}).get(cp) and y.get('checkpoints_reached', {}).get(cp))
            if fx is not None and fy is not None and fx > 0 and fy > 0:
                by_base[key[0]].append(math.log(fx / fy))
        early[cp] = {'improvement_pct': 100 * (1 - math.exp(st.mean(st.mean(v) for v in by_base.values()))) if by_base else None,
                     'both_reached_pairs': reached_both, 'pairs': len(common),
                     'scope': 'Termasuk padding terminasi resmi; jumlah pasangan benar-benar mencapai checkpoint dilaporkan terpisah.'}
    return {'method': method, 'control': control, 'bases': len(vals), 'pairs': len(common),
            'unpaired_method_rows': len(aa.keys() - common), 'unpaired_control_rows': len(bb.keys() - common),
            'improvement_pct': 100 * (1 - math.exp(float(vals.mean()))),
            'low_pct': float(ci[0]), 'high_pct': float(ci[1]),
            'wins': int(sum(vals < -1e-9)), 'ties': int(sum(abs(vals) <= 1e-9)),
            'losses': int(sum(vals > 1e-9)), 'failed_pairs': failed, 'early': early}


def summarize(rr):
    out = {}
    for method in sorted({r['method'] for r in rr}):
        rs = [r for r in rr if r['method'] == method]
        cpu = [r['child_cpu_s'] for r in rs if r.get('child_cpu_s') is not None]
        rss = [r['peak_rss_kib'] for r in rs if r.get('peak_rss_kib') is not None]
        item = {'runs': len(rs), 'bases': len({base(r) for r in rs}),
                'seeds': sorted({r['seed'] for r in rs}), 'failures': sum(not valid(r) for r in rs),
                'FE_mean': st.mean(r['fe_used'] for r in rs),
                'FE_fraction_mean': st.mean(r['fe_used'] / r['budget'] for r in rs),
                'wall_mean_s': st.mean(r['wall_s'] for r in rs),
                'cpu_mean_s': st.mean(cpu) if cpu else None, 'cpu_measured_runs': len(cpu),
                'peak_RSS_KiB': max(rss) if rss else None,
                'duplicate_paid': sum(r.get('duplicate_calls', 0) for r in rs) if all('duplicate_calls' in r for r in rs) else None,
                'invalid_paid': sum(r.get('invalid_calls', 0) for r in rs) if all('invalid_calls' in r for r in rs) else None,
                'unpaid_return': sum(not r['final_already_paid'] for r in rs) if all('final_already_paid' in r for r in rs) else None,
                'non_first_best_return': sum(not r['final_first_best_rounded'] for r in rs) if all('final_first_best_rounded' in r for r in rs) else None}
        item['checkpoints'] = {}
        for key in ['10%', '25%', '50%']:
            vals = [r['checkpoints'][key] for r in rs if key in r.get('checkpoints', {})]
            item['checkpoints'][key] = {'reached': sum(r.get('checkpoints_reached', {}).get(key, False) for r in rs),
                                        'runs': len(rs), 'fitness_mean': st.mean(vals) if vals else None}
        for key in ['makespan', 'cost', 'di', 'sla', 'penalty', 'avg_tardiness', 'sla_violations']:
            vals = [r.get('metrics', {}).get(key) for r in rs]
            item[key + '_mean'] = st.mean(x for x in vals if x is not None) if any(x is not None for x in vals) else None
        out[method] = item
    return out


def public(root, rr):
    from soka.scoring import score_instance, final_score, violation_measure
    from soka.oracle import round_sig
    grouped = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in rr:
        grouped[r['method']][r['instance']].append(r)
    result = {}
    for method, instances in grouped.items():
        dashboard, scores = [], []
        for iid in sorted(instances):
            rs = instances[iid]
            pub = json.loads((root / rs[0]['path']).read_text())
            bks = pub['anchors']['A3']
            fits = [r['fitness'] for r in rs]
            assert all(valid(r) for r in rs)
            med = st.median(fits)
            score = score_instance(fits, [r['checkpoints'] for r in rs], pub['anchors'],
                                   [violation_measure(r['metrics'], pub['weights'].get('lambda', 3)) for r in rs],
                                   pub['compliance_refs'])
            scores.append(score)
            rounded = [r.get('paid_best_rounded', round_sig(r['trace'][-1][1]) if r.get('trace') else math.inf) for r in rs]
            dashboard.append({'instance': iid, 'seeds': len(rs), 'median': med, 'best': min(fits), 'worst': max(fits),
                              'BKS': bks, 'gap_pct': 100 * (med - bks) / bks,
                              'required_reduction_pct': 100 * (med - bks) / med,
                              'exact_hits': sum(x <= bks for x in fits),
                              'rounded_paid_hits': sum(x is not None and x <= round_sig(bks) for x in rounded), **score})
        result[method] = {'dashboard': dashboard, 'rubric': final_score(scores)}
    return result


def sa_diagnostics(rr):
    out = []
    for r in rr:
        t = r.get('telemetry') or {}
        if t.get('mode') not in ['sa', 'riot_sa']:
            continue
        trace = t['trajectory_FE_current_archive_temperature_take_delta']
        prefix_complete = any(x[0] >= 64 for x in trace) or t['temperature_initial'] is None
        warm_rejects = sum(x[0] < 64 and not x[4] for x in trace)
        proposals = sum(x['proposals'] for x in t['acceptance_by_resource_fraction'])
        uphill = t['uphill_accepted']
        assert uphill == sum(x['uphill'] for x in t['acceptance_by_resource_fraction'])
        assert t['best_rounded'] <= t['current_rounded']
        post_rejects = proposals - t['accepted'] - warm_rejects if prefix_complete else None
        if t['temperature_initial'] is None:
            reason = 'temperatur belum diaktifkan'
        elif uphill:
            reason = 'perpindahan memburuk benar-benar diterima'
        elif prefix_complete and post_rejects == 0:
            reason = 'tidak ada proposal memburuk setelah aktivasi; proposal terbaik dari batch'
        elif prefix_complete:
            reason = 'proposal memburuk ada tetapi seluruhnya ditolak Metropolis'
        else:
            reason = 'trace awalan tidak lengkap; penyebab tidak dapat dipisahkan'
        out.append({'method': r['method'], 'instance': r['instance'], 'seed': r['seed'],
                    'FE': r['fe_used'], 'uphill': uphill, 'proposals': proposals,
                    'post_activation_positive_proposals': None if post_rejects is None else post_rejects + uphill,
                    'T0': t['temperature_initial'], 'T_activation': t['temperature_at_activation'],
                    'T_final': t['temperature_final'], 'reason': reason, 'example': t.get('uphill_example')})
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--study', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    root = a.study.resolve()
    sys.path.insert(0, str(root / 'soka-kit'))
    definitions = {
        'R1-development': 'results/development-comparison.jsonl',
        'R1-validation': 'results/validation-frozen.jsonl',
        'R1-evaluation': 'results/evaluation-frozen.jsonl',
        'R1-public': 'results/public-frozen.jsonl',
        'R1-stress': 'results/scale-tier-stress.jsonl',
        'R1-uncertainty': 'results/uncertainty-diagnostic.jsonl',
        **{'R2-' + x: 'round2/results/' + x + '.jsonl' for x in [
            'training', 'selection', 'assessment', 'causal', 'public',
            'controlled-assessment', 'controlled-public', 'supplemented-assessment', 'supplemented-public']},
        **{'R3-' + x: 'round3/results/' + x + '.jsonl' for x in [
            'training-initial', 'training', 'training-branch', 'selection', 'assessment', 'public', 'causal']}}
    result = {'schema': 1, 'scope': 'Analisis ulang rekaman; tanpa optimizer/fixture baru. Interval deskriptif bootstrap 10000 kelompok workload.',
              'panels': {}, 'inputs': {}, 'algorithms': [], 'SA_R3': []}
    excluded = {x['sha256'] for x in json.loads((root / 'reports/development-excluded-records.json').read_text())['records']}
    for name, rel in definitions.items():
        path = root / rel
        if not path.exists():
            continue
        rr = rows(path)
        raw_count = len(rr)
        if name == 'R1-development':
            rr = [r for r in rr if r['solver_sha256'] not in excluded]
        keys = [(r['method'], r['path'], r.get('tier'), r['seed']) for r in rr]
        assert len(keys) == len(set(keys)), (name, 'duplikasi identitas')
        result['inputs'][rel] = sha(path)
        methods = sorted({r['method'] for r in rr})
        controls = [c for c in ['control_local_search', 'ga_control', 'queue_search', 'calibrated_queue', 'fast_greedy',
                               'matched_greedy', 'historical_queue', 'historical_calibrated', 'riot_greedy', 'sa_base'] if c in methods]
        seed = 20261203 if name.startswith('R1') else 2026120303
        panel = {'raw_rows': raw_count, 'retained_runs': len(rr), 'base_groups': len({base(r) for r in rr}),
                 'methods': summarize(rr), 'comparisons': [compare(rr, m, c, seed) for m in methods for c in controls if m != c]}
        if name.endswith('public'):
            panel['public'] = public(root, rr)
        result['panels'][name] = panel
        if name in ['R3-training-initial', 'R3-training', 'R3-training-branch', 'R3-selection']:
            # training already includes initial rows for advanced settings; diagnose unique identities once below.
            result['SA_R3'].extend(dict(panel=name, **x) for x in sa_diagnostics(rr))
    for folder in ['solvers', 'round2/solvers', 'round3/solvers', 'round3/FINAL_DELIVERY', 'round2/submission']:
        for path in sorted((root / folder).glob('*.py')):
            result['algorithms'].append({'path': str(path.relative_to(root)), 'sha256': sha(path), 'bytes': path.stat().st_size})
    attempts = {}
    for rel in ['round2/results/controlled-power-repeat.jsonl'] + [str(x.relative_to(root)) for x in sorted((root / 'round3/results').glob('*-attempts.jsonl'))]:
        rr = rows(root / rel)
        attempts[rel] = {'attempts': len(rr), 'algorithm_failures': sum(not valid(r.get('result', r)) for r in rr),
                         'environment_invalid': sum(not r.get('environment_valid', r.get('power_condition_valid', True)) for r in rr)}
        result['inputs'][rel] = sha(root / rel)
    result['attempts'] = attempts
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'output': str(a.output), 'panels': len(result['panels']), 'algorithms': len(result['algorithms'])}))


if __name__ == '__main__':
    main()
