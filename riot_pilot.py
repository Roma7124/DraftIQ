"""One-shot HTTPS transport for the approved JugadorDemo5#T005 pilot."""

import http.client
import json
import re
import sqlite3
import ssl
from contextlib import closing
from pathlib import Path
from time import time
from urllib.parse import urlencode

from riot_preflight import ACCOUNT, PLATFORM, ProbeError, probe

ROOT = Path(__file__).resolve().parent


def key_from_env():
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        entry = re.fullmatch(
            r'\s*(?:export\s+)?RIOT_API_KEY\s*=\s*["\']?(RGAPI-[a-zA-Z0-9-]+)["\']?\s*(?:#.*)?',
            line,
        )
        if entry:
            return entry[1]
    raise ProbeError("RIOT_API_KEY ausente o inválida")


def require_idle_draft():
    path = ROOT / "data" / "local.sqlite"
    if not path.exists():
        return
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute("SELECT state FROM session WHERE id=1").fetchone()
    if row and 0 < len(json.loads(row[0])["history"]) < 20:
        raise ProbeError("Hay un draft activo. Piloto suspendido")


def run(identity):
    require_idle_draft()
    key = key_from_env()
    context = ssl.create_default_context()
    requests = 0

    def get(host, path, params):
        nonlocal requests
        require_idle_draft()
        if requests >= 9 or host not in {ACCOUNT, PLATFORM}:
            raise ProbeError("Solicitud fuera del alcance del piloto")
        query = "?" + urlencode(params) if params else ""
        connection = http.client.HTTPSConnection(host, timeout=12, context=context)
        requests += 1
        try:
            connection.request("GET", path + query, headers={"X-Riot-Token": key})
            response = connection.getresponse()
            if response.status != 200:
                wait = response.getheader("Retry-After", "")
                delay = (
                    f" · Retry-After {int(wait)} s"
                    if wait.isascii() and wait.isdecimal() and len(wait) <= 9
                    else ""
                )
                raise ProbeError(
                    f"Riot HTTP {response.status} en solicitud {requests}{delay}"
                )
            body = response.read(4 * 1024 * 1024 + 1)
            if len(body) > 4 * 1024 * 1024:
                raise ProbeError("Respuesta demasiado grande para el piloto")
            return json.loads(body)
        finally:
            connection.close()

    end = int(time())
    data = probe(get, end - 90 * 86400, end, identity)
    return {"requests": requests, **data}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Piloto Riot local y acotado.")
    parser.add_argument("identity", help="Riot ID propio autorizado")
    try:
        print(json.dumps(run(parser.parse_args().identity)))
    except ProbeError as exc:
        raise SystemExit(str(exc)) from None
    except (
        OSError,
        http.client.HTTPException,
        ValueError,
        sqlite3.Error,
        AttributeError,
        TypeError,
        KeyError,
    ):
        raise SystemExit(
            "Piloto detenido por un error de conexión, configuración o respuesta"
        ) from None
