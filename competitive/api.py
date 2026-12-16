"""Local read-only analytics and explicit local CSV updates."""

import csv
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from .database import DB, connect, set_target
from .oracle import import_files
from .statistics import analyze, metadata, options, relationships


class Target(BaseModel):
    patch: str | None


MAX_BYTES = 128 * 1024 * 1024


def local_write(request):
    origin = request.headers.get("origin")
    if (
        request.headers.get("x-draftiq") != "local"
        or (origin and urlsplit(origin).netloc != request.headers.get("host"))
        or request.url.hostname not in {"localhost", "127.0.0.1", "testserver", "::1"}
    ):
        raise HTTPException(403, "Actualización exclusivamente local")


def router(path=DB):
    routes = APIRouter(prefix="/api/competitive")

    def read(fn):
        try:
            with connect(path) as db:
                db.execute("BEGIN")
                return fn(db)
        except (sqlite3.Error, ValueError, OSError) as e:
            raise HTTPException(503, "Base competitiva no disponible") from e

    @routes.get("/status")
    def status():
        return read(metadata)

    @routes.get("/filters")
    def filters():
        return read(lambda db: {**metadata(db), **options(db)})

    @routes.get("/relationships")
    def pairs(
        champion: int,
        patch: Annotated[list[str] | None, Query(max_length=150)] = None,
        league: str | None = None,
        role: Literal["TOP", "JG", "MID", "ADC", "SUP"] | None = None,
        side: Literal["Blue", "Red"] | None = None,
        target: bool = False,
        type: Literal["direct", "indirect", "synergy", "botlane"] | None = None,
        other_role: Literal["TOP", "JG", "MID", "ADC", "SUP"] | None = None,
    ):
        if target and patch:
            raise HTTPException(400, "Elige objetivo o parches")

        def query(db):
            try:
                return relationships(
                    db, champion, patch, league, role, side, target, type, other_role
                )
            except ValueError as e:
                raise HTTPException(422, str(e)) from e

        return read(query)

    @routes.get("/meta")
    @routes.get("/coverage")
    @routes.get("/champions/{cid}")
    def meta(
        request: Request,
        cid: int | None = None,
        patch: Annotated[list[str] | None, Query(max_length=150)] = None,
        league: str | None = None,
        role: Literal["TOP", "JG", "MID", "ADC", "SUP"] | None = None,
        side: Literal["Blue", "Red"] | None = None,
        target: bool = False,
    ):
        if target and patch:
            raise HTTPException(400, "Elige objetivo o parches")

        def query(db):
            try:
                result = analyze(db, patch, league, role, side, target)
            except ValueError as e:
                raise HTTPException(422, str(e)) from e
            if request.url.path.endswith("/coverage"):
                result.pop("rows")
            elif cid is not None:
                row = result.pop("rows").get(str(cid))
                if row is None:
                    raise HTTPException(404, "Campeón desconocido")
                result.update(id=cid, champion=row)
            return result

        return read(query)

    @routes.put("/target-patch")
    def update_target(request: Request, body: Target):
        local_write(request)
        try:
            with connect(path, write=True) as db:
                set_target(db, body.patch)
                return metadata(db)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        except (sqlite3.Error, OSError) as e:
            raise HTTPException(503, "No se pudo guardar el objetivo") from e

    @routes.post("/import")
    async def upload(request: Request, year: int = Query(ge=2010, le=2099)):
        local_write(request)
        if request.headers.get("content-type", "").split(";")[0] != "text/csv":
            raise HTTPException(415, "Selecciona un CSV de Oracle’s Elixir")
        with TemporaryDirectory() as folder:
            csv_path = (
                Path(folder) / f"{year}_LoL_esports_match_data_from_OraclesElixir.csv"
            )
            with csv_path.open("wb") as f:
                async for data in request.stream():
                    if f.tell() + len(data) > MAX_BYTES:
                        raise HTTPException(413, "CSV mayor a 128 MiB")
                    f.write(data)
            try:
                result = await run_in_threadpool(import_files, [csv_path], path)
            except (ValueError, csv.Error, sqlite3.IntegrityError, OverflowError) as e:
                raise HTTPException(
                    422, "CSV incompatible. Se ha revertido la carga."
                ) from e
            except (sqlite3.Error, OSError) as e:
                raise HTTPException(503, "No se pudo abrir la base competitiva") from e
            _, seen, changed = result[0]
            return {"seen": seen, "changed": changed, **read(metadata)}

    return routes
