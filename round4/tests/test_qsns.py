import contextlib, copy, importlib.util, io, json, math, random, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
R = ROOT / 'round4'
sys.path.insert(0, str(ROOT / 'soka-kit'))
from soka_sdk import Problem, Result
from soka.instance import Instance
from soka.oracle import round_sig


def module(name):
    spec = importlib.util.spec_from_file_location('check_' + name, R / 'solvers' / (name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.resource_clock = lambda: 0.
    return m


def problem(n=300, budget=129):
    rows = json.loads((R / 'experiments/data-manifest.json').read_text())['roles']['training']
    row = next(x for x in rows if x['n'] == n)
    public = Instance.load(ROOT / row['path']).public_dict()
    return Problem({'instance': public, 'budget': budget, 'cpu_limit_s': 5000, 'time_limit_s': 10000, 'seed': 42001})


class Paid:
    def __init__(self, p, flat=False):
        self.p, self.flat, self.used, self.remaining, self.rows = p, flat, 0, p.budget, []

    def __call__(self, solutions):
        assert 0 < len(solutions) <= min(256, self.remaining)
        out = []
        for a, pr in solutions:
            assert len(a) == len(pr) == self.p.n
            assert all(self.p.eligible(i, j) for i, j in enumerate(a))
            assert all(math.isfinite(x) for x in pr)
            self.used += 1
            self.remaining -= 1
            value = 1. if self.flat else round_sig(self.p.surrogate(a, pr))
            self.rows.append((tuple(a), tuple(pr), value))
            out.append(Result(value, True))
        return out


def execute(m, p, flat=False):
    ev, log = Paid(p, flat), io.StringIO()
    with contextlib.redirect_stderr(log):
        sol = m.solve(p, ev, random.Random(p.seed))
    return ev, sol, json.loads(log.getvalue().splitlines()[-1])


class Contracts(unittest.TestCase):
    def test_engine_exact_stats_and_paid_prefix(self):
        a, b = module('r4_a'), module('r4_f')
        for n in (300, 1000):
            p = problem(n)
            left, right = a.Model(p), b.FastModel(p)
            state, rng = left.state(a.edd_mct(p)), random.Random(45)
            for _ in range(80):
                state = a.perturb(state, rng)
                fast = right.state(state.q)
                self.assertEqual(state.stats, fast.stats)
                self.assertEqual(state.f, fast.f)
                self.assertEqual(state.key(), fast.key())
            x, sx, _ = execute(a, p)
            y, sy, _ = execute(b, p)
            self.assertEqual(x.rows, y.rows)
            self.assertEqual(sx, sy)

    def test_all_new_moves_preserve_tasks_RAM_and_nominal(self):
        m, p, rng = module('r4_f'), problem(), random.Random(123)
        s = m.FastModel(p).state(m.edd_mct(p))
        changed = {k: 0 for k in ['queue', 'critical', 'exchange', 'chain']}
        for _ in range(120):
            for kind, fn in [('queue', m.queue_move), ('critical', m.critical_move), ('exchange', m.exchange_move), ('chain', lambda x, r: m.ejection_chain(x, r)[0])]:
                nxt = fn(s, rng)
                changed[kind] += nxt.q != s.q
                self.assertEqual(sorted(i for row in nxt.q for i in row), list(range(p.n)))
                a, pr = nxt.solution()
                self.assertTrue(all(p.eligible(i, j) for i, j in enumerate(a)))
                self.assertAlmostEqual(nxt.f, p.surrogate(a, pr), places=9)
            s = m.fast_perturb(s, rng)
        self.assertTrue(all(v > 0 for v in changed.values()), changed)

    def test_queue_moves_only_change_order(self):
        m, p = module('r4_b'), problem()
        s, rng = m.FastModel(p).state(m.edd_mct(p)), random.Random(2)
        for _ in range(100):
            nxt = m.queue_move(s, rng)
            self.assertEqual(s.solution()[0], nxt.solution()[0])
            s = nxt

    def test_robust_model_scores_match_independent_SDK(self):
        m, p = module('r4_d'), problem()
        s = m.FastModel(p).state(m.edd_mct(p))
        screen = m.RobustScreen(p)
        rng = random.Random(5)
        for model in screen.models:
            other = copy.copy(p)
            other.est_length = [model.et[0][i] * p.mips[0] for i in range(p.n)]
            for _ in range(20):
                s = m.fast_perturb(s, rng)
                a, pr = s.solution()
                self.assertAlmostEqual(model.state(s.q).f, other.surrogate(a, pr), places=9)
        pool = [(m.fast_perturb(s, rng), 'base') for _ in range(8)]
        ranked = screen.rank(pool, s, 5000.)
        self.assertEqual({c.key() for c, _ in pool}, {c.key() for c, _ in ranked})
        self.assertEqual(screen.scored, 8)

    def test_budget_archive_and_feature_activation(self):
        for name in ['r4_f', 'r4_b', 'r4_c', 'r4_d', 'r4_e', 'r4_g', 'r4_x']:
            for budget in (1, 17, 256):
                ev, sol, t = execute(module(name), problem(budget=budget), True)
                self.assertEqual(ev.used, budget)
                self.assertEqual((tuple(sol[0]), tuple(sol[1])), ev.rows[0][:2])
                self.assertEqual(t['best_rounded'], 1.)
                if budget == 256:
                    if name in ('r4_c', 'r4_e'):
                        self.assertGreater(t['proposal_types']['chain']['generated'], 0)
                        self.assertGreater(t['chain_steps'], 0)
                    if name in ('r4_d', 'r4_e'):
                        self.assertGreater(t['robust_scored'], 0)

    def test_chain_shared_paid_prefix_before_stagnation(self):
        p = problem(budget=63)
        ev, _, _ = execute(module('r4_f'), p, True)
        other, _, _ = execute(module('r4_c'), p, True)
        self.assertEqual(ev.rows, other.rows)

    def test_guard_returns_paid_archive(self):
        m, p = module('r4_e'), problem(budget=512)
        original, calls = m.fast_perturb, [0]
        def counted(s, rng):
            calls[0] += 1
            return original(s, rng)
        m.fast_perturb = counted
        m.resource_clock = lambda: 0. if calls[0] < 80 else p.cpu_limit_s
        ev, sol, _ = execute(m, p, True)
        self.assertLess(ev.used, p.budget)
        self.assertEqual((tuple(sol[0]), tuple(sol[1])), ev.rows[0][:2])


if __name__ == '__main__':
    unittest.main()
