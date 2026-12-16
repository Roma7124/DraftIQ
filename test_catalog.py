import json

import pytest

import catalog


def test_corrupt(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "root", tmp_path)
    (tmp_path / "manifest.json").write_text(
        json.dumps({"version": "test", "sha256": "invalid"})
    )
    (tmp_path / "test").mkdir()
    (tmp_path / "test/champion.json").write_text("{}")
    with pytest.raises(ValueError):
        catalog.load()
