from test_oracle import fixture, ingest

from competitive.database import connect
from competitive.report import reports, tier


def test_report_is_historical_and_not_a_fallback(tmp_path):
    games = []
    for i in (1, 7, 9, 10, 17, 23, None):
        data = fixture(str(i))
        for r in data:
            r["patch"] = f"16.{i}" if i else ""
        games.extend(data)
    ingest(tmp_path, games)
    with connect(tmp_path / "test.db") as db:
        result = reports(db)
        recent = result["RECENT_PATCH_COVERAGE.md"]
        assert result == reports(db)
        assert "16.01" not in recent and "16.01" in result["DATA_QUALITY_REPORT.md"]
        assert recent.index("16.23") < recent.index("16.10") < recent.index("16.09")
        assert "| Desconocido | 1 |" in result["DATA_QUALITY_REPORT.md"]
        assert tier("LCS", 2026) == "Tier 1"
        assert tier("LCS", 2027) == "Sin verificar"
        assert tier("NACL", 2026) == "Tier 2"
