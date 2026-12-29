"""Offline parameter study. Do not send labels to a vision provider."""
import csv
from copy import deepcopy
from pathlib import Path
import json
from tempfile import TemporaryDirectory

from .data import load_dataset, read_json
from .evaluator import evaluate
from .fake import fake_pipeline
from .pdf import render_pdf


def sweep(pipeline=fake_pipeline, config=None, split=None):
    base = deepcopy(config) if config is not None else read_json("config.json")
    mock = pipeline is fake_pipeline
    if mock:
        base["inference"] = dict(provider="mock", model="mock-v1", scenario="sweep")
        settings = read_json("predictions.json")["settings"]
    reports = []
    for seconds in (15, 30, 60):
        dataset = load_dataset(seconds, split)
        for side in (384, 512, 768):
            cfg = dict(base, interval_seconds=seconds, max_side=side)
            r = evaluate(dataset, pipeline, cfg)
            r["split"] = split or "all"
            if mock:
                profile = settings[f"{seconds}x{side}"]
                r["mock_profile"] = profile["profile"]
                r["mock_budget_usd"] = round(profile["simulated_usd_per_call"] * r["frames"]["sampled"], 8)
            reports.append(r)
    return reports


def summarize(report):
    e, f, perf = report["events"], report["frames"], report["performance"]
    return dict(mode=report["mode"], split=report["split"], interval_seconds=report["interval_seconds"],
                max_side=report["max_side"], frames=f["sampled"],
                event_tp=e["tp"], event_fp=e["fp"], event_fn=e["fn"],
                event_precision=e["precision"], event_recall=e["recall"], event_f1=e["f1"],
                mean_delay_seconds=e["mean_delay_seconds"], empty_tp=f["tp"], empty_fp=f["fp"],
                empty_fn=f["fn"], empty_precision=f["precision"], empty_recall=f["recall"],
                empty_f1=f["f1"], unknown_rate=f["unknown_rate"], error_rate=f["error_rate"],
                **perf, mock_budget_usd=report.get("mock_budget_usd"))


def diagnostics(report):
    """Trace misses back to samples. Mark excluded labels separately from failures."""
    split = report["experiments"][0]["split"]
    for case, r in ([("sweep", item) for item in report["experiments"]]
                    + list(report["scenarios"].items())):
        key = dict(mode=r["mode"], split=split, case=case, interval_seconds=r["interval_seconds"],
                   max_side=r["max_side"])
        for issue in r["frames"]["problems"]:
            yield {**key, **issue}
        for kind in ("missed", "extra"):
            sequence_ids = (seq["sequence_id"] for seq in r["sequences"]
                            for _ in seq[kind + "_event_ids"])
            for sid, event in zip(sequence_ids, r["events"][kind], strict=True):
                yield dict(**key, sequence_id=sid, issue=kind+"_opening", event_id=event["event_id"],
                           frame_id=event["evidence_frame_id"], timestamp=event["observed_at"],
                           zone_id=event["zone_id"])
        for pair in r["events"]["matches"]:
            if pair["detection_delay_seconds"] or pair["start_error_seconds"]:
                yield dict(**key, sequence_id=pair["sequence_id"], issue="timing_difference",
                           frame_id=pair["predicted_frame_id"], event_id=pair["predicted_event_id"],
                           delay_seconds=pair["detection_delay_seconds"],
                           start_error_seconds=pair["start_error_seconds"])


def write_reports(out, report):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rows = [summarize(r) for r in report["experiments"]]
    fields = ("mode split case interval_seconds max_side sequence_id issue frame_id timestamp "
              "expected_occupied predicted_occupied status reason event_id zone_id "
              "delay_seconds start_error_seconds").split()
    # Complete every export before replacing the last successful report.
    with TemporaryDirectory(dir=out) as tmp:
        staging = Path(tmp)
        (staging / "report.json").write_text(
            json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        for filename, columns, data in (("report.csv", list(rows[0]), rows),
                                        ("diagnostics.csv", fields, diagnostics(report))):
            with (staging / filename).open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=columns)
                writer.writeheader()
                writer.writerows(data)
        render_pdf(staging / "report.pdf", report)
        for path in staging.iterdir():
            path.replace(out / path.name)
