from test_series import Session

from competitive.database import connect, set_target
from contextual_policy import alternatives, reserve_options
from recommend import Options


def test_reservation_stresses_single_losses_without_locking_flex():
    fixed = {"top": ["TOP"], "adc": ["ADC"], "mid": ["MID"]}
    pick = {"id": "jungle", "options": [{"role": "JG"}]}
    assert reserve_options(fixed, {"a": ["SUP"]}, pick, "SUP") == {
        "JG": {"role": "SUP", "options": ["a"], "singleLoss": ["a"]}
    }
    assert reserve_options(fixed, {"a": ["SUP"], "b": ["SUP"]}, pick, "SUP") == {
        "JG": {"role": "SUP", "options": ["a", "b"], "singleLoss": []}
    }
    assert not reserve_options(fixed, {"a": ["MID"]}, pick, "SUP")


def test_empirical_relation_changes_contextual_choice_not_baseline():
    def item(cid, role, wins, n, stable=True):
        return {
            "id": cid,
            "reason": "Presencia",
            "count": 10,
            "options": [{"role": role, "grade": "A", "source": "confirmed"}],
            "context": [],
            "relations": [
                {
                    "role": role,
                    "type": "indirect",
                    "stable": stable,
                    "wins": wins,
                    "n": n,
                    "delta_a": 10,
                }
            ],
        }

    baseline = [item("top", "TOP", 0, 0)]
    left = item("jungle", "JG", 9, 12)
    right = item("mid", "MID", 4, 6)
    state = {"turns": [{"op": "pick"}], "history": []}
    opts = Options(rev=0, policy="A")
    assert (
        alternatives(baseline, baseline + [left, right], [], state, opts, None)[1]["id"]
        == "jungle"
    )
    left["relations"][0]["stable"] = False
    assert (
        alternatives(baseline, baseline + [left, right], [], state, opts, None)[1]["id"]
        == "mid"
    )
    assert [x["id"] for x in baseline] == ["top"]


def test_decision_receipt_and_pool_survive_edit_and_restart(tmp_path):
    a = Session(tmp_path)
    with connect(tmp_path / "test.db", write=True) as db:
        set_target(db, "16.10")
    q = {"rev": a.s["rev"], "mode": "meta", "capture": True}
    r = a.client.post("/api/recommendations", json=q).json()
    assert r["items"] and r["receipt"]
    selected = r["items"][0]["id"]
    original_pool = a.s["team"]["TOP"]["pool"]
    a.update(
        action={"op": "ban", "id": selected, "ours": True},
        advice_receipt=r["receipt"],
        accept_advice=True,
    )
    t = a.s["history"][0]["audit"]
    assert t["final"]["origin"] == "accepted"
    assert t["shown"]["choices"][0]["id"] == selected
    assert t["shown"]["scope"]["meta"]["patches"] == ["16.10"]
    a.update(team={**a.s["team"], "TOP": {**a.s["team"]["TOP"], "pool": {"99": "S"}}})
    t = Session(tmp_path).s["history"][0]["audit"]
    assert t["shown"]["pools"]["team"]["TOP"]["pool"] == original_pool
    assert t["final"]["origin"] == "accepted"


def test_lab_reads_without_draft_and_does_not_change_priority(tmp_path):
    a = Session(tmp_path)
    before = a.s
    q = {"a": 1, "b": 2, "role": "TOP", "other_role": "JG", "patch": "16.10"}
    one = a.client.get("/api/draft-lab", params=q)
    two = a.client.get("/api/draft-lab", params={**q, "window": "180d"})
    assert one.status_code == two.status_code == 200
    assert one.json()["champions"] == two.json()["champions"]
    assert a.client.get("/api/state").json() == before


def test_manual_match_and_manual_other_have_distinct_origins(tmp_path):
    a = Session(tmp_path)
    for use_offer in (True, False):
        r = a.client.post(
            "/api/recommendations",
            json={"rev": a.s["rev"], "mode": "meta", "capture": True},
        ).json()
        shown = {x["id"] for x in r["items"]}
        used = {x["id"] for x in a.s["history"]}
        cid = (
            min(shown)
            if use_offer
            else next(str(i) for i in range(1, 101) if str(i) not in used | shown)
        )
        turn = a.s["turns"][len(a.s["history"])]
        a.update(action={**turn, "id": cid}, advice_receipt=r["receipt"])
        result = a.s["history"][-1]["audit"]["final"]
        assert result["origin"] == ("manual_match" if use_offer else "manual_other")
