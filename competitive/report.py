"""Private markdown audit of the current SQLite snapshot."""

from collections import defaultdict

from .database import ROOT, connect, latest

FAMILIES = (
    "picks",
    "bans",
    "rotations",
    "matchups",
    "synergies",
    "positions",
    "validated_order",
)
NAMES = (
    "Picks",
    "Bans",
    "Rotaciones",
    "Matchups",
    "Sinergias",
    "Posiciones",
    "Orden global validado",
)
CREDIT = "Fuente privada de análisis · Tim Sevenhuysen / Oracle’s Elixir. Tiempos de partida originales de OE, sin convertir zona horaria."


def table(headers, rows):
    def line(row):
        return "| " + " | ".join(str(v).replace("|", "\\|") for v in row) + " |"

    return "\n".join([line(headers), line(["---"] * len(headers)), *map(line, rows)])


def tier(league, season):
    if season == 2026:
        if league in {"LCK", "LPL", "LEC", "LCS", "CBLOL", "LCP", "WLDs", "FST", "MSI"}:
            return "Tier 1"
        if league in {"NACL", "WSCI"}:
            return "Tier 2"
    return "Sin verificar"


def recent(db, cut):
    report = [
        "# Cobertura de parches competitivos",
        CREDIT,
        cut,
        "Últimos cinco parches con partidas por versión numérica. Las versiones intermedias ausentes no se rellenan. Las familias de consulta tienen criterios independientes, descritos en [Calidad](DATA_QUALITY_REPORT.md).",
        "Posiciones cuenta partidas con los cinco roles por lado. Orden global exige validar la cronología intercalada de picks y bans. Cero rotaciones elegibles indica falta de evidencia de orden.",
    ]
    rows = []
    details = []
    for label in latest(db, 5):
        summary = db.execute(
            "SELECT count(*),min(date),max(date),"
            + ",".join(f"sum({k})" for k in FAMILIES)
            + " FROM coverage WHERE patch=?",
            (label,),
        ).fetchone()
        rows.append((label, *summary))
        groups = defaultdict(list)
        for league, year, n in db.execute(
            "SELECT league,season,count(*) FROM coverage WHERE patch=? GROUP BY league,season ORDER BY league,season",
            (label,),
        ):
            groups[tier(league, year)].append(f"{league} {year} ({n})")
        for group in ("Tier 1", "Tier 2", "Sin verificar"):
            if group in groups:
                details.append((label, group, ", ".join(groups[group])))
    report.append(table(("Parche", "Partidas", "Primera", "Última", *NAMES), rows))
    report += [
        "## Ligas por temporada de origen",
        "Cada entrada indica código, temporada OE y partidas entre paréntesis. La temporada puede diferir del año de la fecha de juego. Sin verificar no equivale a Tier 2.",
        table(("Parche", "Clasificación", "Ligas"), details),
        "Evidencia limitada a la temporada 2026. [Manual oficial Tier 1](https://lolesports.com/en-US/season/115547545029543948/handbook), [NACL](https://lolesports.com/en-US/news/nacl-updates-for-2026) y [WSCI](https://lolesports.com/en-US/news/2026-world-star-challengers-invitational). No se heredaron clasificaciones provisionales.",
        "La ventana predeterminada utiliza exclusivamente el primer parche de la tabla. Seleccionar un parche objetivo sin partidos devuelve cero. Los filtros de liga y torneo no amplían la ventana.",
    ]
    return "\n\n".join(report) + "\n"


def quality(db, cut):
    total = db.execute("SELECT count(*) FROM games").fetchone()[0]
    report = [
        "# Calidad de datos competitivos",
        CREDIT,
        cut,
        "## Trazabilidad",
        "Las filas leídas corresponden a entradas de lote. En actualizaciones se pueden volver a leer partidas existentes. Los totales siguientes por partida usan solo la revisión activa.",
        table(
            (
                "Lote",
                "Archivo",
                "SHA-256",
                "Importado UTC",
                "Importador",
                "Data Dragon",
                "Filas",
                "Partidas",
                "Cambios",
            ),
            db.execute("SELECT * FROM batches ORDER BY id"),
        ),
        "## Estado actual",
        table(
            (
                "Partidas",
                "Parche conocido",
                "Parches",
                "Ligas",
                "Torneo contrastado",
                "Ganador",
                "Primer pick",
                "Con incidencias",
            ),
            db.execute(
                """SELECT count(*),count(patch),count(distinct patch),count(distinct league),count(tournament),count(winner),count(first_pick),(SELECT count(distinct game) FROM issues) FROM coverage"""
            ),
        ),
        table(
            ("Apertura de picks", "Partidas"),
            db.execute(
                "SELECT coalesce(first_pick,'Sin dato'),count(*) FROM games GROUP BY first_pick"
            ),
        ),
        table(
            ("Secuencia", "Partidas"),
            db.execute("SELECT order_status,count(*) FROM games GROUP BY order_status"),
        ),
        table(
            (
                "Tipo",
                "Casillas de equipo",
                "Con campeón identificado",
                "Con ordinal global",
            ),
            db.execute(
                "SELECT kind,count(*),count(champion),count(global_order) FROM draft_actions GROUP BY kind"
            ),
        ),
        table(
            ("Rol OE normalizado", "Participantes", "Campeones identificados"),
            db.execute(
                "SELECT coalesce(role,'Sin rol'),count(*),count(champion) FROM participants GROUP BY role"
            ),
        ),
        "## Elegibilidad por consulta",
        "Conteos del histórico antes de filtrar por parche. Las exclusiones se solapan. Una partida puede servir para composiciones aunque le falten bans. Para analizar resultados se exige además ganador confirmado. En una ventana por versión solo entran las partidas con ese parche conocido.",
        table(
            ("Familia", "Elegibles", "Excluidas"),
            (
                (name, n, total - n)
                for name, n in zip(
                    NAMES,
                    db.execute(
                        "SELECT "
                        + ",".join(f"coalesce(sum({k}),0)" for k in FAMILIES)
                        + " FROM eligibility"
                    ).fetchone(),
                )
            ),
        ),
        """- Picks exige diez selecciones identificadas distintas, idénticas a los campeones finales por equipo, sin cruce pick-ban.
- Bans exige diez bans distintos identificados sin conflicto con picks registrados.
- Sinergias requiere dos composiciones de cinco campeones con diez identidades únicas, sin incompatibilidad detectada con picks informados ni cruce pick-ban. Matchups exige además posiciones completas. Estas condiciones solo habilitan conteos de participación.
- Posiciones exige cinco roles distintos reconocidos por lado. Una posición declarada no verifica una línea física.
- Rotaciones y orden global permanecen excluidos en este origen. TEAM_ORDER_ONLY identifica ambas listas completas y coherentes. Se mantiene firstPick por separado. Ver [validación](DRAFT_ORDER_VALIDATION.md).""",
        "## Incidencias por partida",
        "Cada motivo cuenta como máximo una vez por partida. Los IDs ausentes o repetidos afectan la identidad y no eliminan globalmente un draft.",
        table(
            ("Motivo", "Partidas"),
            db.execute(
                "SELECT reason,count(*) FROM issues GROUP BY reason ORDER BY reason"
            ),
        ),
        "## Histórico por parche",
        table(
            ("Parche", "Partidas", *NAMES),
            db.execute(
                "SELECT coalesce(patch,'Desconocido'),count(*),"
                + ",".join(f"sum({k})" for k in FAMILIES)
                + " FROM coverage GROUP BY patch ORDER BY patch DESC"
            ),
        ),
        "## Torneos identificados en la comprobación externa",
        "Solo se identificaron individualmente las partidas del contraste documental. Los totales de esta tabla no representan la cobertura real de un torneo completo.",
        table(
            ("Torneo", "Partidas"),
            db.execute(
                "SELECT coalesce(tournament,'Sin asignar'),count(*) FROM games GROUP BY tournament"
            ),
        ),
        "## Ligas de origen",
        table(
            (
                "Liga",
                "Partidas",
                "Con parche",
                "Con picks",
                "Con bans",
                "Con posiciones",
            ),
            db.execute(
                "SELECT league,count(*),count(patch),sum(picks),sum(bans),sum(positions) FROM coverage GROUP BY league ORDER BY league"
            ),
        ),
    ]
    return "\n\n".join(report) + "\n"


def reports(db):
    last = db.execute("SELECT max(date) FROM games").fetchone()[0]
    if last is None:
        raise ValueError("Sin partidas para informar")
    cut = f"**Corte de los datos** · {last} (última partida incluida, no garantiza cobertura exhaustiva)."
    return {
        "RECENT_PATCH_COVERAGE.md": recent(db, cut),
        "DATA_QUALITY_REPORT.md": quality(db, cut),
    }


if __name__ == "__main__":
    with connect() as db:
        db.execute("BEGIN")
        for filename, content in reports(db).items():
            path = ROOT / filename
            temporary = path.with_suffix(".md.tmp")
            temporary.write_text(content, encoding="utf8", newline="\n")
            temporary.replace(path)
            print(path)
