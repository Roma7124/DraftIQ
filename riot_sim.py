"""Offline contract only. No HTTP transport, secrets or scheduler."""

from collections import deque
from urllib.parse import quote


class Simulation:
    def __init__(self, reply, clock, sleep):
        self.reply, self.clock, self.sleep = reply, clock, sleep
        self.calls = deque()

    def request(self, path, params):
        for attempt in range(4):
            while self.calls and self.clock() - self.calls[0] >= 120:
                self.calls.popleft()
            if len(self.calls) >= 100:
                self.sleep(120 - (self.clock() - self.calls[0]))
            if len(self.calls) >= 20 and self.clock() - self.calls[-20] < 1:
                self.sleep(1 - (self.clock() - self.calls[-20]))
            self.calls.append(self.clock())
            status, headers, data = self.reply(path, params)
            if status == 200:
                return data
            if status == 429:
                self.sleep(max(1, int(headers.get("Retry-After", 120))))
            elif 500 <= status < 600:
                self.sleep(2**attempt)
            else:
                raise RuntimeError(f"Riot {status}")
        raise RuntimeError("Actualización incompleta")

    def batch(self, name, uid, queue, since, end, known):
        if queue not in (420, 440):
            raise ValueError("Cola inválida")
        game, tag = name.split("#")
        account = self.request(
            "/riot/account/v1/accounts/by-riot-id/"
            + quote(game, safe="")
            + "/"
            + quote(tag, safe=""),
            {},
        )
        if account["puuid"] != uid:
            raise ValueError("Identidad no verificada")
        prefix = "/lol/match/v5/matches/"
        staged = {}
        start = 0
        while True:
            page = self.request(
                prefix + "by-puuid/" + quote(uid, safe="") + "/ids",
                {
                    "queue": queue,
                    "startTime": max(0, since - 86400),
                    "endTime": end,
                    "start": start,
                    "count": 100,
                },
            )
            for mid in page:
                if mid not in known and mid not in staged:
                    match = self.request(prefix + quote(mid, safe=""), {})
                    if (
                        match["metadata"]["matchId"] != mid
                        or match["info"]["queueId"] != queue
                        or uid not in match["metadata"]["participants"]
                    ):
                        raise ValueError("Partida no verificada")
                    staged[mid] = match
            if len(page) < 100:
                return staged, end
            start += len(page)
