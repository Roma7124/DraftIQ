"""Start two actual Uvicorn processes using the same temporary session on loopback."""

import subprocess
import sys
from contextlib import contextmanager

import httpx
from test_oracle import fixture, ingest

SERVICE = """
import sys,socket,threading,uvicorn
from server import create
from domain import roles, Player
team={r:Player(name=r+'#test',pool={'1':'A'}).model_dump() for r in roles}
cat={str(i):{'name':str(i)} for i in range(1,31)}
app=create(sys.argv[1],{'version':'test'},cat,team,competitive_path=sys.argv[2])
server=uvicorn.Server(uvicorn.Config(app,log_level='error'))
def shutdown():
    sys.stdin.readline()
    server.should_exit=True
threading.Thread(target=shutdown,daemon=True).start()
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    sock.listen()
    print(sock.getsockname()[1],flush=True)
    server.run(sockets=[sock])
"""


@contextmanager
def running(path):
    with subprocess.Popen(
        [
            sys.executable,
            "-c",
            SERVICE,
            str(path / "session.sqlite"),
            str(path / "test.db"),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as process:
        try:
            port = int(process.stdout.readline())
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}", trust_env=False
            ) as client:
                yield client
        finally:
            process.stdin.close()
            process.wait(timeout=10)
        assert process.returncode == 0


def test_server_restart(tmp_path):
    ingest(tmp_path, fixture())
    with running(tmp_path) as c:
        s = c.get("/api/state").json()

        def post(**data):
            r = c.post("/api/state", json={"rev": s["rev"], **data})
            r.raise_for_status()
            return r.json()

        s = post(training={"op": "create", "best": 5, "fearless": True})
        for t, cid in zip(
            s["turns"],
            [11, 12, 13, 14, 15, 16, 5, 10, 9, 4, 3, 8, 17, 18, 19, 20, 7, 2, 1, 6],
            strict=True,
        ):
            s = post(action={**t, "id": str(cid)})
        s = post(training={"op": "finish", "winner": "ours"})
        s = post(config={"side": "Rojo"})
        s = post(training={"op": "auto"})
        s = post(training={"op": "step"})
        assert len(s["blocked"]) == 10 and len(s["history"]) == 1
        assert s["series"]["games"][0]["report"]["coverage"]["n"]["games"] == 1
    # The frozen analysis must survive even without the original competitive source.
    (tmp_path / "test.db").rename(tmp_path / "offline.db")
    with running(tmp_path) as c:
        assert c.get("/api/state").json() == s
        s = post(action={"op": "ban", "id": "21", "ours": True})
        assert len(s["history"]) == 2
