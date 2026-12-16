"""Bounded Riot probe contract. Transport is supplied by the caller."""

from urllib.parse import quote

from domain import riot_id

ACCOUNT = "americas.api.riotgames.com"
PLATFORM = "la2.api.riotgames.com"
MATCH = "/lol/match/v5/matches/"


class ProbeError(ValueError):
    pass


def probe(get, since, until, identity):
    """Return only redacted summary fields. No retries and no persistence."""
    game, tag = riot_id(identity).split("#")
    account = get(
        ACCOUNT,
        "/riot/account/v1/accounts/by-riot-id/"
        + quote(game, safe="")
        + "/"
        + quote(tag, safe=""),
        {},
    )
    uid = account.get("puuid")
    if (
        not isinstance(uid, str)
        or not uid
        or (
            account.get("gameName", "").casefold(),
            account.get("tagLine", "").casefold(),
        )
        != (game.casefold(), tag.casefold())
    ):
        raise ProbeError("Identidad de la cuenta no confirmada")
    encoded = quote(uid, safe="")
    totals = {}
    for queue in (420, 440):
        ids = get(
            ACCOUNT,
            MATCH + "by-puuid/" + encoded + "/ids",
            {
                "queue": queue,
                "startTime": since,
                "endTime": until,
                "start": 0,
                "count": 2,
            },
        )
        if (
            not isinstance(ids, list)
            or len(ids) > 2
            or any(
                not isinstance(mid, str) or not mid.startswith("LA2_") for mid in ids
            )
            or len(ids) != len(set(ids))
        ):
            raise ProbeError("Lista de partidas no válida para LAS")
        for mid in ids:
            data = get(ACCOUNT, MATCH + quote(mid, safe=""), {})
            metadata, info = data.get("metadata", {}), data.get("info", {})
            if (
                metadata.get("matchId") != mid
                or info.get("queueId") != queue
                or uid not in metadata.get("participants", [])
                or not any(p.get("puuid") == uid for p in info.get("participants", []))
            ):
                raise ProbeError("Partida no verificada")
        totals[queue] = len(ids)
    ranks = get(PLATFORM, "/lol/league/v4/entries/by-puuid/" + encoded, {})
    mastery = get(
        PLATFORM, "/lol/champion-mastery/v4/champion-masteries/by-puuid/" + encoded, {}
    )
    if not isinstance(ranks, list) or not isinstance(mastery, list):
        raise ProbeError("Respuesta de rango o maestría no válida")
    return {"matches": totals, "ranks": len(ranks), "masteries": len(mastery)}
