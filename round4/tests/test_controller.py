"""Acceptance of worse current states must preserve the first paid best archive."""
import contextlib, io, json, random, unittest
from test_qsns import module, problem, Paid
from soka_sdk import Result


class PatternPaid(Paid):
    def __call__(self, solutions):
        start = self.used
        out = super().__call__(solutions)
        for k, r in enumerate(out):
            # Constructors stay at2; first proposal batch reaches1; then1.5
            # is worse than current, but improves the initial history threshold.
            step = start + k
            value = 2. if step < 4 else (1. if step < 8 else 1.5)
            self.rows[start + k] = (*self.rows[start + k][:2], value)
            out[k] = Result(value, True)
        return out


class Controller(unittest.TestCase):
    def test_worse_acceptance_and_archive(self):
        m, p = module('r4_l'), problem(budget=256)
        ev, log = PatternPaid(p), io.StringIO()
        with contextlib.redirect_stderr(log):
            sol = m.solve(p, ev, random.Random(p.seed))
        t = json.loads(log.getvalue().splitlines()[-1])
        self.assertGreater(t['accepted_worse'], 0)
        first = next(x for x in ev.rows if x[2] == min(x[2] for x in ev.rows))
        self.assertEqual((tuple(sol[0]), tuple(sol[1])), first[:2])
        self.assertEqual(ev.used, p.budget)

    def test_small_budgets_and_neutral_acceptance(self):
        for budget in (1, 17, 256):
            m, p = module('r4_l'), problem(budget=budget)
            ev, log = Paid(p, True), io.StringIO()
            with contextlib.redirect_stderr(log):
                sol = m.solve(p, ev, random.Random(p.seed))
            self.assertEqual(ev.used, budget)
            self.assertEqual((tuple(sol[0]), tuple(sol[1])), ev.rows[0][:2])
            if budget > 17:
                self.assertGreater(json.loads(log.getvalue().splitlines()[-1])['accepted_neutral'], 0)

    def test_time_guard_keeps_paid_archive(self):
        m, p = module('r4_l'), problem(budget=512)
        original, calls = m.fast_perturb, [0]
        def counted(s, rng):
            calls[0] += 1
            return original(s, rng)
        m.fast_perturb = counted
        m.resource_clock = lambda: 0. if calls[0] < 80 else p.cpu_limit_s
        ev = Paid(p, True)
        with contextlib.redirect_stderr(io.StringIO()):
            sol = m.solve(p, ev, random.Random(p.seed))
        self.assertLess(ev.used, p.budget)
        self.assertEqual((tuple(sol[0]), tuple(sol[1])), ev.rows[0][:2])


if __name__ == '__main__':
    unittest.main()
