import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.staticfiles import StaticFiles

import server
from catalog import load, root
from competitive.api import router
from competitive.database import DB
from domain import Player, roles
from riot_live import Scouting, Stop

temp = TemporaryDirectory()
m, c = load()


class OfflineRiot:
    def get(self, *args):
        raise Stop("Riot simulado sin red")


scouting = Scouting(
    Path(temp.name) / "personal.sqlite", Path(temp.name) / "test.sqlite", OfflineRiot()
)
app = server.create(
    Path(temp.name) / "test.sqlite",
    m,
    c,
    scouting=scouting,
    personal_path=scouting.path,
    competitive_path=Path(temp.name) / "competitive.sqlite",
    initial={r: Player(name=r + "#test").model_dump() for r in roles},
)
stats_db = Path(temp.name) / "competitive.sqlite"
if DB.exists():
    shutil.copyfile(DB, stats_db)
app.include_router(router(stats_db))
app.mount("/icons", StaticFiles(directory=root / m["version"]))
app.mount("/", StaticFiles(directory="dist", html=True))
