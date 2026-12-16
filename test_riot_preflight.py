import pytest

from riot_preflight import ACCOUNT, MATCH, PLATFORM, ProbeError, probe


def test_bounded_probe():
    calls = []

    def get(host, path, params):
        calls.append((host, path, params))
        if path.startswith("/riot/"):
            return {"gameName": "DÉMO", "tagLine": "TEST", "puuid": "test"}
        if path.endswith("/ids"):
            return [f"LA2_{params['queue']}{i}" for i in range(2)]
        if path.startswith(MATCH):
            return {
                "metadata": {"matchId": path[len(MATCH) :], "participants": ["test"]},
                "info": {
                    "queueId": int(path[-4:-1]),
                    "participants": [{"puuid": "test"}],
                },
            }
        return []

    assert probe(get, 100, 200, "DÉMO#TEST") == {
        "matches": {420: 2, 440: 2},
        "ranks": 0,
        "masteries": 0,
    }
    assert len(calls) == 9
    assert calls[0][:2] == (
        ACCOUNT,
        "/riot/account/v1/accounts/by-riot-id/D%C3%89MO/TEST",
    )
    assert [host for host, _, _ in calls] == [ACCOUNT] * 7 + [PLATFORM] * 2


def test_refuses_oversized_list_without_fetching_details():
    count = 0

    def get(host, path, params):
        nonlocal count
        count += 1
        if count == 1:
            return {"gameName": "DÉMO", "tagLine": "TEST", "puuid": "test"}
        return ["LA2_1", "LA2_2", "LA2_3"]

    with pytest.raises(ProbeError):
        probe(get, 100, 200, "DÉMO#TEST")
    assert count == 2
