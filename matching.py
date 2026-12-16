"""Deterministic bipartite matching for draft roles and series slots."""


def match(required, optional, slots):
    """Cover mandatory left vertices first and then maximize occupied slots.

    Each left vertex can occupy at most one slot, even during reassignment.
    On failure, expose the contested portion of the graph or vacant slots.
    """
    occupants = {}

    def add(vertex, choices, seen):
        for slot in choices[vertex]:
            if slot in seen:
                continue
            seen.add(slot)
            previous = occupants.get(slot)
            if previous is None or add(previous, choices, seen):
                occupants[slot] = vertex
                return True
        return False

    choices = {**optional, **required}
    for vertex in required:
        seen = set()
        if not add(vertex, choices, seen):
            return {
                "ok": False,
                "size": len(occupants),
                "slots": sorted(seen),
                "vertices": sorted(
                    {vertex, *(occupants[r] for r in seen if r in occupants)}
                ),
            }
    for vertex in optional:
        if len(occupants) == len(slots):
            break
        if vertex not in required:
            add(vertex, choices, set())
    return {
        "ok": len(occupants) == len(slots),
        "size": len(occupants),
        "slots": [r for r in slots if r not in occupants],
        "vertices": list(required),
    }
