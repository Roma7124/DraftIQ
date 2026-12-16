"""Explicit local commands. No scheduled tasks or network clients."""

import argparse
import ctypes
import json
import sys
import time
from pathlib import Path

from .database import DB, connect, select_games, set_target, target, window
from .oracle import import_files


def peak_bytes():
    if sys.platform == "win32":
        # PROCESS_MEMORY_COUNTERS has two DWORDs followed by eight SIZE_Ts.
        class Counters(ctypes.Structure):
            _fields_ = [
                ("cb", ctypes.c_ulong),
                ("faults", ctypes.c_ulong),
                ("peak", ctypes.c_size_t),
                ("rest", ctypes.c_size_t * 7),
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        handle = ctypes.c_void_p(-1)
        if not ctypes.windll.psapi.GetProcessMemoryInfo(
            handle, ctypes.byref(counters), counters.cb
        ):
            raise ctypes.WinError()
        return counters.peak
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (
        1 if sys.platform == "darwin" else 1024
    )


def main():
    p = argparse.ArgumentParser(
        description="Análisis local privado · Oracle's Elixir / Tim Sevenhuysen"
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("import-oe").add_argument("files", type=Path, nargs="+")
    sub.add_parser("target").add_argument("label", help="16.23 o clear")
    q = sub.add_parser("count")
    filters = q.add_mutually_exclusive_group()
    filters.add_argument("--patch", nargs="+")
    filters.add_argument("--target", action="store_true")
    q.add_argument("--league")
    q.add_argument("--tournament")
    args = p.parse_args()
    if args.cmd == "import-oe":
        start = time.perf_counter()
        result = import_files(args.files, DB)
        print(
            json.dumps(
                {
                    "files": result,
                    "seconds": round(time.perf_counter() - start, 3),
                    "peak_bytes": peak_bytes(),
                    "sqlite_bytes": DB.stat().st_size,
                }
            )
        )
    elif args.cmd == "target":
        with connect(write=True) as db:
            set_target(db, None if args.label == "clear" else args.label)
            print("Objetivo:", target(db))
    else:
        with connect() as db:
            print(
                "Ventana:",
                window(db, args.patch, use_target=args.target),
                "Objetivo:",
                target(db),
            )
            games = select_games(
                db,
                args.patch,
                use_target=args.target,
                league=args.league,
                tournament=args.tournament,
            )
            print("Partidas:", sum(1 for _ in games))


if __name__ == "__main__":
    main()
