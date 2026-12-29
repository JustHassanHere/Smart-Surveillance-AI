from copy import deepcopy
import json

import pytest

from ai_evaluation import evaluate, fake_pipeline, load_dataset, match_events
from ai_evaluation.data import read_json


def config(case="perfect"):
    cfg = read_json("config.json")
    cfg["inference"]["scenario"] = case
    return cfg


@pytest.fixture
def checkout():
    return load_dataset()[:1]


@pytest.mark.parametrize("case,counts", [
    ("perfect", (1,0,0)), ("missed",(0,0,1)), ("extra",(1,1,0)),
    ("duplicate",(1,1,0)), ("wrong_zone",(0,1,1)),
])
def test_event_scenarios(checkout, case, counts):
    e = evaluate(checkout, fake_pipeline, config(case))["events"]
    assert (e["tp"], e["fp"], e["fn"]) == counts
    assert len(e["missed"]) == counts[2] and len(e["extra"]) == counts[1]
    if case == "perfect":
        assert e["precision"] == e["recall"] == e["f1"] == 1.0
        assert e["detection_delay_seconds"] == [0]
    if case == "duplicate":
        assert e["precision"] == .5 and e["f1"] == pytest.approx(2/3)
    if case == "missed":
        assert e["precision"] is None and e["recall"] == 0


def test_fixture_truth_is_independent(checkout):
    seq = checkout[0]
    before = fake_pipeline(seq, config())
    for frame in seq["frames"]:
        del frame["expected_facts"]
    del seq["expected_events"]
    assert fake_pipeline(seq, config()) == before
    obs = before["observations"]
    assert len(obs) == 13
    assert obs[-1]["facts"] == {} and obs[-1]["status"] == "unknown"
    assert obs[-2]["facts"] == {"occupied": True}
    opened, closed = before["events"]
    assert opened["event_id"] == closed["event_id"]
    assert opened["observed_at"] == "2026-12-19T09:05:00Z"
    assert closed["observed_at"] == "2026-12-19T09:05:30Z"
    assert closed["end_reason"] == "restored"
    assert opened["evidence_frame_id"] == "checkout-0300"


def test_unknown_positive_unknown_truth(checkout):
    f = evaluate(checkout, fake_pipeline, config("unknown_frame"))["frames"]
    assert f["unknown"] == 2 and f["excluded_truth"] == 1
    assert f["tp"] == 10 and f["fn"] == 1 and f["recall"] == 10/11
    assert f["unknown_rate"] == 2/13 and f["error_rate"] == 0


def test_empty_dataset():
    r = evaluate([], fake_pipeline, config())
    assert r["events"]["tp"] == r["frames"]["sampled"] == 0
    for field in ("precision", "recall", "f1"):
        assert r["events"][field] is None and r["frames"][field] is None
    assert r["events"]["mean_delay_seconds"] is None
    assert r["frames"]["unknown_rate"] is None
    assert r["performance"]["known_cost_usd"] is None
    assert r["performance"]["p95_latency_ms"] is None
    json.dumps(r, allow_nan=False)


def test_absent_cost(checkout):
    p = evaluate(checkout, fake_pipeline, config("absent_cost"))["performance"]
    assert p["known_cost_usd"] is None and p["missing_cost_count"] == 13
    assert p["total_cost_usd"] is None
    p = evaluate(checkout, fake_pipeline, config())["performance"]
    assert p["known_cost_usd"] == p["total_cost_usd"] == 0


def test_injected_costs_sampling_nonmutation(checkout):
    def adapter(seq, cfg):
        result = fake_pipeline(seq, cfg)
        rows = result["observations"]
        rows[0].update(cost_usd=.25, latency_ms=None)
        rows[1].update(cost_usd=None)
        rows[2]["facts"] = {}
        rows.pop(3)
        rows.reverse()
        rows.append(dict(rows[0], frame_id="checkout-0015", cost_usd=33))
        seq["frames"][0]["image_bgr"][:] = 0
        seq["rules"].clear()
        cfg["inference"].clear()
        return result

    cfg = config()
    r = evaluate(checkout, adapter, cfg)
    assert checkout[0]["frames"][0]["image_bgr"].any()
    assert checkout[0]["rules"] and cfg == config()
    f, p = r["frames"], r["performance"]
    assert f["sampled"] == 13 and f["missing"] == 1 and f["fn"] == 2
    assert f["errors"] == 1 and f["error_rate"] == 1/13
    assert p["known_cost_usd"] == .25 and p["missing_cost_count"] == 2
    assert p["latency_count"] == 11 and p["total_cost_usd"] is None


def test_matching_nearest_tie_delay_and_one_to_one(checkout):
    base = checkout[0]["expected_events"][0]
    early = dict(base, event_id="early", start_at="2026-12-19T08:59:30Z",
                 observed_at="2026-12-19T09:05:07Z",duration_seconds=337)
    late = dict(base, event_id="late",start_at="2026-12-19T09:00:30Z",
                observed_at="2026-12-19T09:05:30Z")
    far = dict(base, event_id="far",start_at="2026-12-19T09:01:00Z")
    matches, missed, extra = match_events([base],[far,late,early])
    assert matches[0]["predicted_event_id"] == "early"
    assert matches[0]["detection_delay_seconds"] == 7
    assert not missed and len(extra) == 2
    pairs, missed, _ = match_events([base,dict(base,event_id="second")],[far])
    assert len(pairs) == len(missed) == 1
    assert not match_events([base],[dict(far,start_at="2026-12-19T09:01:01Z")])[0]


@pytest.mark.parametrize("key", ["camera_id","zone_id","rule_id"])
def test_identity_fields(checkout,key):
    expected = checkout[0]["expected_events"]
    prediction = deepcopy(expected)
    prediction[0][key] = "different"
    matches, missed, extra = match_events(expected,prediction)
    assert not matches and len(missed) == len(extra) == 1


def test_duplicate_input(checkout):
    checkout[0]["frames"].append(checkout[0]["frames"][0])
    with pytest.raises(ValueError,match="frame ID"):
        evaluate(checkout,fake_pipeline,config())
