"""Public competitive role distributions, compared without learned weights."""

from fractions import Fraction


def role_support(counts, role):
    n = counts.get(role, 0)
    total = sum(counts.values())
    return (Fraction(n, total) if total else Fraction(0), n)


def weakest_first(path, samples):
    return tuple(
        sorted(role_support(samples.get(c, {}), role) for c, role in path.items())
    )
