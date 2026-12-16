from typing import Literal
from unicodedata import normalize

from pydantic import BaseModel, Field

Role = Literal["TOP", "JG", "MID", "ADC", "SUP"]
roles = list(Role.__args__)


class Player(BaseModel):
    name: str = Field(pattern=r"^\S[^#]*#[^#\s]+$", max_length=80)
    pool: dict[str, Literal["S", "A", "B", "C", "?"]] = {}
    # Decisions belong to the account and the role in which they were reviewed.
    suggestions: dict[Role, dict[str, Literal["S", "A", "B", "dismiss"]]] = {}
    use_suggestions: bool = False
    confirmed: list[str] = []
    status: Literal["PENDING", "DRAFT", "CONFIRMED"] = "PENDING"


def riot_id(value: str) -> str:
    game, tag = normalize("NFC", value).split("#")
    return Player(name=f"{game.strip()}#{tag.strip()}").name


def riot_key(value: str) -> str:
    return normalize("NFC", riot_id(value).casefold())


class Config(BaseModel):
    side: Literal["Azul", "Rojo"] = "Azul"
    confirmPick: bool = True
    confirmBan: bool = True


class Action(BaseModel):
    op: Literal["pick", "ban", "undo", "reset", "role"]
    id: str = ""
    ours: bool = False
    role: Role | None = None


def sequence(side, *, first_side="Azul"):
    """A opens both bans and picks. The standard format always opens with blue."""
    turns = []
    picks = {"B": 0, "R": 0}
    for op, phase, order in [
        ("ban", 1, "ABABAB"),
        ("pick", 1, "ABBAAB"),
        ("ban", 2, "BABA"),
        ("pick", 2, "BAAB"),
    ]:
        for letter in order:
            blue = (letter == "A") == (first_side == "Azul")
            turn = {"op": op, "ours": blue == (side == "Azul"), "phase": phase}
            if op == "pick":
                prefix = "B" if blue else "R"
                picks[prefix] += 1
                turn["pickLabel"] = f"{prefix}{picks[prefix]}"
            turns.append(turn)
    return turns


def apply(history, a, turns, ids, blocked=()):
    h = [x.copy() for x in history]
    if a.op == "reset":
        return []
    if a.op == "undo":
        if not h:
            raise ValueError("Sin acciones")
        return h[:-1]
    if a.op == "role":
        target = next((x for x in h if x["op"] == "pick" and x["id"] == a.id), None)
        if not target:
            raise ValueError("Pick inexistente")
        for x in h:
            if a.role and x["ours"] == target["ours"] and x["role"] == a.role:
                x["role"] = target["role"]
        target["role"] = a.role
        return h
    if len(h) >= len(turns):
        raise ValueError("Draft terminado")
    turn = turns[len(h)]
    if turn["op"] != a.op or turn["ours"] != a.ours:
        raise ValueError("Turno incorrecto")
    if a.id in blocked:
        raise ValueError("Campeón bloqueado por Fearless")
    if a.id not in ids or any(x["id"] == a.id for x in h):
        raise ValueError("Campeón no disponible")
    return h + [dict(turn, id=a.id, role=None)]
