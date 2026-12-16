from itertools import permutations
from random import Random

from matching import match


def reference(required, optional, slots):
    choices = {**required, **optional}
    return any(
        required.keys() <= set(order)
        and all(slot in choices[c] for slot, c in zip(slots, order, strict=True))
        for order in permutations(choices, len(slots))
    )


def test_exact_completion_agrees_with_independent_enumeration():
    rand = Random(73)
    slots = ["TOP", "JG", "MID", "ADC", "SUP"]
    for _ in range(160):
        rows = {
            str(i): [r for r in slots if rand.random() < 0.33]
            for i in range(rand.randrange(5, 8))
        }
        mandatory = set(list(rows)[: rand.randrange(5)])
        required = {k: v for k, v in rows.items() if k in mandatory}
        optional = {k: v for k, v in rows.items() if k not in mandatory}
        assert match(required, optional, slots)["ok"] == reference(
            required, optional, slots
        )


def test_flex_dependency_and_prior_conflict():
    slots = ["TOP", "JG", "MID", "ADC", "SUP"]
    core = {"locked": ["TOP"]}
    rest = {
        "flex": ["JG", "MID"],
        "other": ["MID"],
        "carry": ["ADC"],
        "support": ["SUP"],
    }
    assert match(core, rest, slots)["ok"]
    assert match({**core, "flex": ["MID"]}, rest, slots)["slots"] == ["JG"]
    conflict = match({**core, "flex": ["TOP"]}, rest, slots)
    assert not conflict["ok"]
    assert conflict["slots"] == ["TOP"]
    assert conflict["vertices"] == ["flex", "locked"]
