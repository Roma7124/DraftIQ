import datetime
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

root = Path("data")
base = "https://ddragon.leagueoflegends.com"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def load():
    m = json.loads((root / "manifest.json").read_bytes())
    raw = (root / m["version"] / "champion.json").read_bytes()
    if digest(raw) != m["sha256"]:
        raise ValueError("Catálogo alterado")
    return m, {
        c["key"]: {"name": c["name"], "icon": c["image"]["full"]}
        for c in json.loads(raw)["data"].values()
    }


def sync(version=None):
    with httpx.Client(timeout=30, transport=httpx.HTTPTransport(retries=2)) as client:

        def get(url):
            return client.get(url).raise_for_status().content

        versions = json.loads(get(base + "/api/versions.json"))
        v = version or versions[0]
        if v not in versions or not re.fullmatch(r"\d+\.\d+\.\d+", v):
            raise ValueError(v)
        url = f"{base}/cdn/{v}/data/es_MX/champion.json"
        raw = get(url)
        d = json.loads(raw)
        if d["version"] != v or not d["data"]:
            raise ValueError("Versión inválida")
        folder = root / v
        folder.mkdir(parents=True, exist_ok=True)

        def save(path, b):
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(b)
            tmp.replace(path)

        def icon(c):
            name = c["image"]["full"]
            if not re.fullmatch(r"\w+\.png", name):
                raise ValueError(name)
            path = folder / name
            b = (
                path.read_bytes()
                if path.exists()
                else get(f"{base}/cdn/{v}/img/champion/{name}")
            )
            if not b.startswith(b"\x89PNG"):
                raise ValueError(name)
            if not path.exists():
                save(path, b)
            return name, digest(b)

        with ThreadPoolExecutor(6) as pool:
            icons = dict(pool.map(icon, d["data"].values()))
        path = folder / "champion.json"
        if path.exists() and path.read_bytes() != raw:
            raise ValueError("Versión local distinta")
        save(path, raw)
        manifest = {
            "source": "Riot Games Data Dragon",
            "url": url,
            "locale": "es_MX",
            "version": v,
            "sha256": digest(raw),
            "size": len(raw),
            "icons": icons,
            "date": datetime.datetime.now(datetime.UTC).isoformat(),
        }
        save(root / "manifest.json", json.dumps(manifest).encode())
        print(v, len(icons))


if __name__ == "__main__":
    sync(*sys.argv[1:])
