from pathlib import Path
import sys
from random import Random

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from grading import run


def grade(root, checks, diagnostics):
    from windows import merge

    rng = Random(42131)
    checks.update(coverage=True, canonical=True, unchanged=True, idempotent=True)
    for size in range(41):
        for _ in range(12):
            pairs = [tuple(sorted(rng.sample(range(-40, 41), 2))) for _ in range(size)]
            original = pairs.copy()
            result = merge(pairs)
            checks["unchanged"] &= pairs == original
            checks["canonical"] &= (
                isinstance(result, list)
                and all(isinstance(pair, tuple) and pair[0] < pair[1] for pair in result)
                and all(a[1] < b[0] for a, b in zip(result, result[1:]))
            )
            # A point set is an independent oracle on a bounded integer domain.
            expected = {p for a, b in original for p in range(a, b)}
            checks["coverage"] &= (
                all(-40 <= a < b <= 40 for a, b in result)
                and {p for a, b in result for p in range(a, b)} == expected
            )
            checks["idempotent"] &= merge(result.copy()) == result
    limit = 10**15
    checks["wide"] = merge([(-limit, 0), (0, limit), (1, 8)]) == [(-limit, limit)]


if __name__ == "__main__":
    run(__file__, grade)
