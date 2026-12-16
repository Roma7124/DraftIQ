import pytest

from domain import Action, apply, sequence


@pytest.mark.parametrize("side", ["Azul", "Rojo"])
def test_sequence(side):
    turns = sequence(side)
    assert [t["pickLabel"] for t in turns if t["op"] == "pick"] == (
        ["B1", "R1", "R2", "B2", "B3", "R3", "R4", "B4", "B5", "R5"]
    )
    h = []
    for i, c in enumerate("ABABABABBAABBABABAAB"):
        op = "ban" if i < 6 or 12 <= i < 16 else "pick"
        a = Action(op=op, ours=(c == "A") == (side == "Azul"), id=str(i))
        for bad in [
            {"ours": not a.ours},
            {"op": "pick" if op == "ban" else "ban"},
            {"id": "missing"},
        ] + [{"id": x["id"]} for x in h]:
            with pytest.raises(ValueError):
                apply(
                    h, a.model_copy(update=bad), turns, {str(i)} | {x["id"] for x in h}
                )
        h = apply(h, a, turns, {str(i)})
    with pytest.raises(ValueError):
        apply(h, a, turns, set())
    for i in (6, 9):
        h = apply(h, Action(op="role", id=str(i), role="TOP"), turns, set())
    assert h[6]["role"] is None and h[9]["role"] == "TOP"
    assert [x["id"] for x in h] == list(map(str, range(20)))
    assert not apply(h, Action(op="reset"), turns, set())
    while h:
        h = apply(h, Action(op="undo"), turns, set())
    with pytest.raises(ValueError):
        apply(h, Action(op="undo"), turns, set())
    assert len(turns) == 20
