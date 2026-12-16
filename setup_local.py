"""Windows bootstrap for the local release. Does not fetch competitive data."""

import hashlib
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
MARKERS = ROOT / ".venv"
PORT = 8000
CATALOG = "16.24.1"


def run(*args):
    subprocess.run(args, check=True)


def lock_changed(marker, filename):
    state = MARKERS / marker
    digest = hashlib.sha256((ROOT / filename).read_bytes()).hexdigest()
    previous = state.read_text(encoding="ascii") if state.is_file() else None
    return state, digest, digest != previous


def catalog_ready():
    run(str(PYTHON), "-B", "-c", "from catalog import load; load()")


def install():
    if sys.version_info[:2] != (3, 11):
        raise ValueError("Se requiere Python 3.11.")
    npm = shutil.which("npm.cmd")
    node = shutil.which("node")
    if not npm or not node:
        raise ValueError(
            "Instala Node.js 26.13.1 o una versión compatible con package-lock."
        )
    run(
        node,
        "-e",
        "const [a,b]=process.versions.node.split('.').map(Number); if(a<22 || a===22 && b<12) process.exit(1)",
    )
    if not PYTHON.is_file():
        run(sys.executable, "-m", "venv", str(MARKERS))
    run(str(PYTHON), "-c", "import sys; assert sys.version_info[:2] == (3,11)")
    marker, digest, changed = lock_changed("draftiq-python.sha256", "requirements.lock")
    if changed:
        run(
            str(PYTHON),
            "-m",
            "pip",
            "--disable-pip-version-check",
            "install",
            "-r",
            "requirements.lock",
        )
        marker.write_text(digest, encoding="ascii")
    run(str(PYTHON), "-m", "pip", "check")
    marker, digest, changed = lock_changed("draftiq-node.sha256", "package-lock.json")
    if changed or not (ROOT / "node_modules" / ".bin" / "vite.cmd").is_file():
        run(npm, "ci", "--engine-strict", "--no-audit", "--no-fund")
        marker.write_text(digest, encoding="ascii")
    run(npm, "run", "build")
    if not (ROOT / "data" / "manifest.json").is_file():
        run(str(PYTHON), "-B", "catalog.py", CATALOG)
    catalog_ready()
    print("Instalacion lista. Ejecuta INICIAR_DRAFTIQ.bat.")


def start():
    if not (ROOT / "dist" / "index.html").is_file():
        raise ValueError("Falta el build. Ejecuta INSTALAR_DRAFTIQ.bat.")
    catalog_ready()
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", PORT)) == 0:
            raise ValueError(f"Puerto {PORT} ocupado. Cierra la instancia abierta.")
    with socket.socket() as probe:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind(("127.0.0.1", PORT))
        except OSError as exc:
            raise ValueError(f"No se puede abrir el puerto {PORT}.") from exc
    print(f"Abre http://127.0.0.1:{PORT}. Pulsa Ctrl+C para cerrar.", flush=True)
    from uvicorn import run as serve

    serve("server:production", factory=True, host="127.0.0.1", port=PORT)


def main():
    os.chdir(ROOT)
    try:
        if sys.argv[1:] == ["install"]:
            install()
        elif sys.argv[1:] == ["start"]:
            start()
        else:
            raise ValueError("Usa INSTALAR_DRAFTIQ.bat o INICIAR_DRAFTIQ.bat.")
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"DraftIQ: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
