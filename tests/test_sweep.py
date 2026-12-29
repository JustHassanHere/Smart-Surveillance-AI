import csv
import json
from pathlib import Path
import subprocess
import sys

from ai_evaluation import fake_pipeline, load_dataset, sweep
from ai_evaluation.data import read_json, sampled


def test_samples_and_labels():
    for interval, total, reception_open in [(15,55,315),(30,29,330),(60,16,None)]:
        data = load_dataset(interval)
        assert sum(len(list(sampled(s["frames"],interval))) for s in data) == total
        assert data[0]["expected_events"][0]["duration_seconds"] == 300
        assert data[0]["expected_events"][1]["end_reason"] == ("unknown" if interval==60 else "restored")
        events = data[1]["expected_events"]
        if reception_open:
            assert events[0]["observed_at"] == f"2026-12-19T10:05:{reception_open%60:02d}Z"
        else:
            assert events == []


def test_split_and_media(tmp_path):
    import av
    from ai_evaluation.clips import build_clips

    root = Path(__file__).resolve().parents[1]
    with (root / "sources.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    build_clips(tmp_path / "fixtures/media")
    for r in rows:
        name = Path(r["local_filename"])
        if name.suffix == ".mp4":
            with av.open(str(tmp_path / name)) as video:
                assert sum(1 for _ in video.decode(video=0)) == {"checkout":375,"reception":435}[name.stem]
        else:
            assert (root / name).stat().st_size > 0
    assert len([r for r in rows if r["local_filename"].endswith(".mp4")]) >= 2
    assert len([r for r in rows if r["local_filename"].endswith(".jpg")]) >= 6
    assert {r["group_id"] for r in rows if r["split"]=="dev"}.isdisjoint(
        {r["group_id"] for r in rows if r["split"]=="test"})
    assert len(load_dataset(split="dev")) == 2 and len(load_dataset(split="test")) == 1


def test_injected_sweep():
    calls = []
    def adapter(seq, cfg):
        assert all(r["sampling_interval_seconds"] == cfg["interval_seconds"] for r in seq["rules"])
        calls.append((cfg["interval_seconds"], cfg["max_side"]))
        return fake_pipeline(seq, cfg)
    cfg = read_json("config.json")
    reports = sweep(adapter,cfg,split="test")
    assert len(reports) == len(set(calls)) == 9
    assert all(r["frames"]["fn"] == 0 for r in reports)
    assert cfg == read_json("config.json")


def test_standalone_command(tmp_path):
    subprocess.run([sys.executable,"-m","ai_evaluation","--out",str(tmp_path)],check=True,cwd=tmp_path)
    data = json.loads((tmp_path/"report.json").read_text(encoding="utf-8"))
    with (tmp_path/"report.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == len(data["experiments"]) == 9
    assert all(r["mode"] == "mock" for r in rows)
    assert data["baseline"]["events"]["f1"] == 1
    assert data["experiments"][0]["events"]["fn"] == 2
    assert data["experiments"][1]["events"]["mean_delay_seconds"] == 7.5
    assert data["experiments"][-1]["events"]["tp"] == 1
