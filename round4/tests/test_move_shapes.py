"""Check both exchange subtypes and ordering shapes independently of fitness."""
import random, unittest
from test_qsns import module
from soka_sdk import Problem


class DirectedRng:
    def __init__(self, seed, branch):
        self.rng = random.Random(seed)
        self.branch = branch

    def random(self):
        return self.branch

    def choice(self, values):
        return self.rng.choice(values)

    def sample(self, values, count):
        return self.rng.sample(values, count)

    def randrange(self, *args):
        return self.rng.randrange(*args)


class MoveShapes(unittest.TestCase):
    def setUp(self):
        self.m = module('r4_x')
        public = {'id': 'shape-check', 'vms': [
            {'pes': 1 + j % 2, 'mips': 500. + 250 * j, 'ram_mb': 8192, 'rate_per_s': .02 * (j + 1)} for j in range(4)],
            'tasks': [{'est_length_mi': 1000 + i * 50, 'ram_req_mb': 512, 'deadline_s': 5. + i * .2} for i in range(24)],
            'weights': {'makespan': .35, 'cost': .25, 'imbalance': .1, 'sla': .3, 'response': 0., 'lambda': 3.},
            'bounds': {'makespan_norm': 12., 'cost_norm': 2.}, 'constraints': {}}
        self.p = Problem({'instance': public, 'budget': 1, 'cpu_limit_s': 100, 'time_limit_s': 200, 'seed': 1})
        self.s = self.m.FastModel(self.p).state([list(range(j * 6, (j + 1) * 6)) for j in range(4)])

    def test_two_for_one_and_three_VM_are_distinct_valid_exchanges(self):
        original = self.s.solution()[0]
        for branch, expected_vms in [(.75, 2), (.25, 3)]:
            counts = []
            for seed in range(20):
                nxt = self.m.exchange_move(self.s, DirectedRng(seed, branch))
                assign, prio = nxt.solution()
                changed = [i for i in range(self.p.n) if assign[i] != original[i]]
                self.assertEqual(len(changed), 3)
                self.assertEqual(len({original[i] for i in changed}), expected_vms)
                self.assertEqual(sorted(i for q in nxt.q for i in q), list(range(self.p.n)))
                self.assertAlmostEqual(nxt.f, self.p.surrogate(assign, prio), places=10)
                counts.append(len(changed))
            self.assertEqual(len(counts), 20)

    def test_reversal_and_block_relocation_shapes(self):
        for branch in (.25, .75):
            changed_runs = 0
            for seed in range(30):
                nxt = self.m.queue_move(self.s, DirectedRng(seed, branch))
                changed = [j for j in range(self.p.m) if nxt.q[j] != self.s.q[j]]
                self.assertEqual(nxt.solution()[0], self.s.solution()[0])
                if not changed:
                    continue
                self.assertEqual(len(changed), 1)
                changed_runs += 1
                j = changed[0]
                row, target = list(self.s.q[j]), list(nxt.q[j])
                possible = []
                if branch < .5:
                    for a in range(len(row)):
                        for b in range(a + 1, len(row)):
                            possible.append(row[:a] + list(reversed(row[a:b + 1])) + row[b + 1:])
                else:
                    for size in (2, 3):
                        for a in range(len(row) - size + 1):
                            block, rest = row[a:a + size], row[:a] + row[a + size:]
                            possible.extend(rest[:k] + block + rest[k:] for k in range(len(rest) + 1))
                self.assertIn(target, possible)
            self.assertGreater(changed_runs, 10)


if __name__ == '__main__':
    unittest.main()
