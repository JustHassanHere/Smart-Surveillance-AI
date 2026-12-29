import csv
import json
from datetime import datetime, timedelta, timezone

import pytest

from ai_evaluation import evaluate, fake_pipeline, load_dataset, match_events
from ai_evaluation.__main__ import generate
from ai_evaluation.data import read_json, sampled


def at(seconds):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return (start + timedelta(seconds=seconds)).isoformat().replace("+00:00", "Z")


def test_mismatched_grid_is_rejected_before_pipeline():
    cfg = read_json("config.json")
    with pytest.raises(ValueError, match="different sampling interval"):
        evaluate(load_dataset(60), lambda *_: pytest.fail("unneeded call"), cfg)


@pytest.mark.parametrize("field", ["timestamp", "camera_id", "zone_id", "schema_version"])
def test_misrouted_prediction(field):
    def wrong(seq, cfg):
        result = fake_pipeline(seq, cfg)
        result["observations"][0][field] = "wrong"
        return result
    with pytest.raises(ValueError, match=field):
        evaluate(load_dataset()[:1], wrong, read_json("config.json"))


def test_extra_is_distinct_from_wrong_zone_and_duplicate():
    seq = load_dataset()[0]
    config = read_json("config.json")
    config["inference"]["scenario"] = "extra"
    event, other = [e for e in fake_pipeline(seq, config)["events"] if e["action"]=="opened"]
    assert event["zone_id"] == other["zone_id"]
    assert event["start_at"] != other["start_at"]


def test_mixed_camera_clocks_and_gaps():
    def sample(camera, t):
        return {"meta": dict(camera_id=camera, zone_id="desk", timestamp=at(t))}
    rows = [sample("A",t) for t in [99, 0, 2, 102, 120]] + [sample("B",t) for t in [18, 20, 49]]
    assert [f["meta"]["timestamp"] for f in sampled(rows, 30)] == [at(t) for t in [0,18,49,99,120]]


def test_ties_match_once_in_original_prediction_order():
    def opening(name, t):
        return dict(event_id=name, camera_id="a", zone_id="z", rule_id="rule", action="opened",
                    start_at=at(t), observed_at=at(t+300))
    expected = [opening("E1",50),opening("E2",51)]
    guesses = [opening("P1",48),opening("P2",48),opening("P3",52)]
    pairs, missed, extra = match_events(expected,guesses)
    assert [m["predicted_event_id"] for m in pairs] == ["P1","P3"]
    assert not missed and [m["event_id"] for m in extra] == ["P2"]


def test_reports_and_traces(tmp_path):
    generate(tmp_path, None)
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    pdf = (tmp_path / "report.pdf").read_bytes()
    assert pdf.startswith(b"%PDF") and pdf.rstrip().endswith(b"%%EOF")
    with (tmp_path/"diagnostics.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert all(r["mode"]=="mock" and r["sequence_id"] and r["frame_id"] for r in rows)
    assert any(r["issue"]=="timing_difference" and float(r["delay_seconds"])==15 for r in rows)
    for trial in report["experiments"]:
        group = [r for r in rows if r["case"]=="sweep" and
                 int(r["interval_seconds"])==trial["interval_seconds"] and int(r["max_side"])==trial["max_side"]]
        assert sum(r["issue"]=="missed_opening" for r in group)==trial["events"]["fn"]
        assert sum(r["issue"]=="missed_empty" for r in group)==trial["frames"]["fn"]
        assert sum(s["sampled"] for s in trial["sequences"])==trial["frames"]["sampled"]
        assert sum(s["events"]["tp"] for s in trial["sequences"])==trial["events"]["tp"]
