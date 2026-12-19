"""Compare both selected edges and edge-level ambiguity with an exhaustive oracle."""

import random
import unittest

from concilia.solver import solve


def brute_force(n, m, costs):
    def assignments(left, chosen, used, price):
        if left == n:
            yield (-len(chosen), price), chosen
            return
        yield from assignments(left + 1, chosen, used, price)
        for right in range(m):
            key = (left, right)
            if right not in used and key in costs:
                yield from assignments(
                    left + 1, chosen | {key}, used | {right}, price + costs[key]
                )

    possibilities = list(assignments(0, set(), set(), 0))
    optimum = min(score for score, _ in possibilities)
    return [pairs for score, pairs in possibilities if score == optimum]


class SolverTests(unittest.TestCase):
    def test_coverage_precedes_price(self):
        # A greedy choice of (0,0) would leave the second bank item without a pair.
        costs = {(0, 0): 0, (0, 1): 5, (1, 0): 99}
        self.assertEqual(set(solve(costs)), {(0, 1, False), (1, 0, False)})

    def test_unbalanced_ties(self):
        for costs in ({(0, 0): 1, (0, 1): 1}, {(0, 0): 1, (1, 0): 1}):
            [(i, j, tied)] = solve(costs)
            self.assertIn((i, j), costs)
            self.assertTrue(tied)

    def test_local_tie_does_not_mean_global_tie(self):
        costs = {(0, 0): 1, (0, 1): 1, (1, 0): 1, (1, 1): 2}
        self.assertEqual(set(solve(costs)), {(0, 1, False), (1, 0, False)})

    def test_global_tie_without_local_ties(self):
        costs = {(0, 0): 1, (0, 1): 2, (1, 0): 3, (1, 1): 4}
        self.assertEqual([tied for _, _, tied in solve(costs)], [True, True])

    def test_disconnected(self):
        costs = {(x, x + 1): x for x in range(2_000)}
        self.assertEqual(len(list(solve(costs))), 2_000)

    def test_negative_cost_rejected(self):
        with self.assertRaises(ValueError):
            list(solve({(0, 1): -1}))

    def test_600_seeded_graphs_against_exhaustive_oracle(self):
        rng = random.Random(461)
        for _ in range(600):
            n, m = rng.randint(1, 5), rng.randint(1, 5)
            costs = {
                (i, j): rng.randint(0, 4)
                for i in range(n) for j in range(m) if rng.random() < 0.65
            }
            optima = brute_force(n, m, costs)
            result = list(solve(costs))
            selected = {(i, j) for i, j, _ in result}
            self.assertIn(selected, optima, costs)
            for i, j, tied in result:
                self.assertEqual(tied, any((i, j) not in pairs for pairs in optima), costs)
