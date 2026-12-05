"""Nominal engine microbenchmark; run only outside timed optimizer campaigns."""
from pathlib import Path
import importlib.util, json, random, statistics, sys, time
ROOT = Path(__file__).resolve().parents[2]
R = ROOT / 'round4'
sys.path.insert(0, str(ROOT / 'soka-kit'))
from soka_sdk import Problem
from soka.instance import Instance


def load(name):
    spec = importlib.util.spec_from_file_location(name, R / 'solvers' / (name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main():
    baseline, fast = load('r4_a'), load('r4_f')
    manifest = json.loads((R / 'experiments/data-manifest.json').read_text())
    results = []
    for n in (300, 600, 1000):
        path = next(x['path'] for x in manifest['roles']['training'] if x['n'] == n)
        inst = Instance.load(ROOT / path)
        p = Problem({'instance': inst.public_dict(), 'budget': inst.limits['budget_fe'],
                     'cpu_limit_s': 5000, 'time_limit_s': 10000, 'seed': 555})
        reference = baseline.Model(p)
        state = reference.state(baseline.edd_mct(p))
        rng, queues = random.Random(555), []
        for _ in range(400):
            state = baseline.perturb(state, rng)
            queues.append(state.q)
        measurements, scores = {}, {}
        # Alternate order between repeats; each repeat starts with fresh caches.
        for repeat in range(4):
            for name in (['baseline', 'fast'] if repeat % 2 == 0 else ['fast', 'baseline']):
                model = baseline.Model(p) if name == 'baseline' else fast.FastModel(p)
                start_cpu, start_wall = time.process_time(), time.perf_counter()
                values = []
                for q in queues:
                    s = model.state(q)
                    s.key()
                    s.key()
                    values.append(s.f)
                elapsed_cpu = time.process_time() - start_cpu
                elapsed_wall = time.perf_counter() - start_wall
                measurements.setdefault(name, []).append({'CPU_s': elapsed_cpu, 'wall_s': elapsed_wall})
                scores[name] = values
        assert scores['baseline'] == scores['fast']
        times = {k: statistics.median(x['CPU_s'] for x in v) for k, v in measurements.items()}
        results.append({'n': n, 'states': len(queues), 'exact_nominal_parity': True, 'measurements': measurements,
                        'median_CPU_s': times, 'speedup': times['baseline'] / times['fast']})
    (R / 'reports/engine-microbenchmark.json').write_text(json.dumps({'created_epoch': time.time(), 'cases': results,
        'scope': 'Nominal state/cache/key microbenchmark, not end-to-end fitness effect; no actual FE.'}, indent=2) + '\n')
    print(json.dumps(results))


if __name__ == '__main__':
    main()
