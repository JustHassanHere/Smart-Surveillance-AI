import argparse
from pathlib import Path

from .data import load_dataset, read_json
from .evaluator import evaluate
from .experiments import sweep, write_reports
from .fake import fake_pipeline


def main():
    parser = argparse.ArgumentParser(description="Task 05 | offline mock evaluation")
    parser.add_argument("--out", type=Path, default=Path("."))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--split", choices=("dev", "test"))
    group.add_argument("--all-splits", action="store_true", help="Also refresh results/dev and results/test")
    args = parser.parse_args()
    try:
        generate(args.out, args.split)
        if args.all_splits:
            for split in ("dev", "test"):
                generate(args.out / "results" / split, split)
    except PermissionError as exc:
        raise SystemExit(f"Cannot update {exc.filename}. Close the report or use --out with a new folder.") from exc
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(f"Evaluation failed: {exc}") from exc


def generate(out, split):
    config = read_json("config.json")
    data = load_dataset(config["interval_seconds"], split)
    report = dict(schema_version="3.0", mode="mock", config=config,
                  note="Synthetic mock responses, latency and illustrative budget. No real performance claims.",
                  baseline=evaluate(data, fake_pipeline, config),
                  experiments=sweep(fake_pipeline, config, split), scenarios={})
    for case in read_json("predictions.json")["scenarios"]:
        trial = dict(config, inference=dict(config["inference"], scenario=case))
        report["scenarios"][case] = evaluate(data, fake_pipeline, trial)
    write_reports(out, report)
    print(f"TASK 05 | MOCK ONLY | {split or 'all sources'}")
    print("Interval   Max side   Frames   Event TP / FP / FN   Empty FN   Missing costs")
    for r in report["experiments"]:
        e, f = r["events"], r["frames"]
        print(f"{r['interval_seconds']:>5}s {r['max_side']:>10} {f['sampled']:>8}"
              f" {e['tp']:>7} / {e['fp']:>2} / {e['fn']:>2} {f['fn']:>12}"
              f" {r['performance']['missing_cost_count']:>12}")
    print(f"Saved report.pdf, report.csv, report.json and diagnostics.csv in {out.resolve()}")


if __name__ == "__main__":
    main()
