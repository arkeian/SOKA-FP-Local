"""Freeze fresh inputs using independent streams and size x error balance."""
from pathlib import Path
import collections, copy, gzip, hashlib, importlib.util, json, time
import numpy as np
ROOT = Path(__file__).resolve().parents[2]
R = ROOT / 'round4'
spec = importlib.util.spec_from_file_location('r4_generator_parent', ROOT / '.study-archive/round2/experiments/generate.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)
g.SIZES = [300, 600, 1000]
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    target = R / 'experiments/data-manifest.json'
    assert not target.exists(), 'Refuse regeneration of consumed fixtures'
    raw = []
    raw_path = ROOT / '.study-archive/Datasets/SDSC-SP2-1998-4.2-cln.swf.gz'
    with gzip.open(raw_path, 'rt') as f:
        for lineno, line in enumerate(f):
            if line.strip() and not line.startswith(';') and float(line.split()[3]) > 0:
                raw.append((lineno, max(1, round(float(line.split()[3]) * 1000))))
    old = json.loads((ROOT / '.study-archive/round3/reports/source-overlap-audit.json').read_text())
    occupied = set(old['round2_used_lines']) | set(old['new_lines'])
    for item in old['round1_source_indices_reconstructed']:
        occupied.update(item['source_lines'])
    available = [x for x in raw if x[0] not in occupied]
    cursor = len(available) // 4
    master = np.random.SeedSequence(2026120404)
    ss = master.spawn(9)
    roles, bases = {}, {}
    for role, ds, bs, es in [('training', ss[0], ss[1], ss[2]), ('selection', ss[3], ss[4], ss[5]), ('assessment', ss[6], ss[7], ss[8])]:
        design, streams = g.balanced_design(ds, 12)
        erng = np.random.default_rng(es)
        for n in g.SIZES:
            ix = [i for i, row in enumerate(design) if row['size'] == n]
            for i, mode in zip(ix, erng.permutation(['negative', 'positive', 'under', 'over_short'])):
                design[i]['error'] = str(mode)
        seeds, records = bs.spawn(12), []
        for i, factors in enumerate(design):
            source = None
            if role == 'assessment' and i in (6, 7):
                factors['distribution'] = 'weibull-withheld'
            if role == 'assessment' and i >= 10:
                factors['distribution'] = 'SDSC-unused-records'
                block = available[cursor:cursor + factors['size']]
                cursor += factors['size']
                assert len(block) == factors['size'] and not occupied.intersection(x[0] for x in block)
                occupied.update(x[0] for x in block)
                source = np.array([x[1] for x in block]), [x[0] for x in block]
            inst, cg = g.make_base(role, i, factors, seeds[i], source)
            inst.id = f'r4-{role}-{i:03}'
            inst.meta.update(round=4, base_id=inst.id)
            pub, oracle = inst.save(R / 'fixtures' / role)
            row = {'path': str(pub.relative_to(ROOT)), 'oracle_path': str(oracle.relative_to(ROOT)),
                   'sha256': sha(pub), 'oracle_sha256': sha(oracle), 'n': inst.n, 'm': inst.m,
                   **inst.meta, 'design_streams': streams, 'error_column_stream': list(es.spawn_key)}
            records.append(row)
            bases[inst.id] = inst, cg
        roles[role] = records
    causal = []
    for n in (300, 1000):
        item = next(x for x in roles['assessment'] if x['n'] == n and x['factors']['tier'] == 'normal')
        base, cg = bases[item['base_id']]
        noise = cg.normal(0, .45, n)
        z = np.log(base.length) - np.median(np.log(base.length))
        for beta in (-.35, 0., .35):
            inst = copy.deepcopy(base)
            inst.id += f'-causal-{beta:+.2f}'
            inst.est_length = np.maximum(1, base.length * np.clip(np.exp(np.log(1.5) + beta * z + noise), .12, 8)).astype(np.int64)
            error, ll = np.log(inst.est_length / inst.length), np.log(inst.length)
            inst.meta.update(split='causal', beta=beta, design_type='estimates only; actual jobs/resources/deadlines/caps/bounds fixed',
                             error_correlation=float(np.corrcoef(ll, error)[0, 1]), error_slope=float(np.polyfit(ll, error, 1)[0]),
                             median_est_actual=float(np.median(inst.est_length / inst.length)))
            pub, oracle = inst.save(R / 'fixtures/causal')
            causal.append({'path': str(pub.relative_to(ROOT)), 'oracle_path': str(oracle.relative_to(ROOT)),
                           'sha256': sha(pub), 'oracle_sha256': sha(oracle), 'n': inst.n, 'm': inst.m, **inst.meta})
    roles['causal'] = causal
    target.write_text(json.dumps({'created_epoch': time.time(), 'master_seed': 2026120404, 'roles': roles,
                                 'generator_parent_path': '.study-archive/round2/experiments/generate.py',
                                 'generator_parent_sha256': sha(ROOT / '.study-archive/round2/experiments/generate.py'),
                                 'raw_sha256': sha(raw_path), 'limitations': ['Stratified, not fully factorial.',
                                 'Fresh custom record identities, historically consumed source; public source-record overlap unknown.',
                                 'Causal variants share two assessment bases; they are not six independent workloads.']}, indent=2) + '\n')
    audit = {}
    for role, rr in roles.items():
        if role == 'causal':
            continue
        pair = collections.Counter((x['n'], x['factors']['error']) for x in rr)
        assert len(pair) == 12 and set(pair.values()) == {1}
        audit[role] = {'size_x_error': {str(k): v for k, v in sorted(pair.items())},
                       'size_x_tier': {str(k): v for k, v in collections.Counter((x['n'], x['factors']['tier']) for x in rr).items()}}
    (R / 'reports/design-audit.json').write_text(json.dumps(audit, indent=2) + '\n')
    (R / 'reports/source-overlap-audit.json').write_text(json.dumps({'previous_custom_records_excluded': True,
        'new_record_indices': [i for x in roles['assessment'] for i in x['raw_record_indices'] or []],
        'public_overlap': 'not reconstructible from supplied metadata'}, indent=2) + '\n')
    print({k: len(v) for k, v in roles.items()})


if __name__ == '__main__':
    main()
