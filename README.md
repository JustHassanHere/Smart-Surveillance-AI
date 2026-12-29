# Smart Surveillance AI | Task 05

Standalone Python 3.11 evaluator for SAHABA Smart Retail AI, contract 3.0. It checks workstation occupancy predictions and five-minute empty-zone events against independent labels. All included results are offline simulations.

## Run the offline demo

Open this folder in PowerShell. On the prepared Windows computer, double-click **RUN EVALUATION.cmd** or run `.\.venv\Scripts\python.exe -m ai_evaluation`. The launcher refreshes the combined, development and test results and opens the combined PDF. The single Python command writes the combined report to the current folder.

| Output | What to check |
|---|---|
| [Printable overview](report.pdf) | Nine mock settings, example views and the effect of sampling on openings |
| [Experiment table](report.csv) | One row per interval and image size |
| [Diagnostics](diagnostics.csv) | Missed and extra events, frame IDs, ignored labels and timing differences |
| [Full report](report.json) | Per-sequence metrics, matches, costs and every scripted scenario |

For a quick check, filter diagnostics.csv to case `sweep`, 15 seconds, 512 pixels. The delayed checkout match is 15 seconds late. The on-time reception opening brings the average to 7.5 seconds. Rows marked `excluded_truth` have no binary label and are separate from scoring failures.

To regenerate all three sets with one command, run `python -m ai_evaluation --all-splits`. Close files open in Excel or a PDF viewer before replacing them. You can also select a fresh directory with `--out`.

From a clean copy on Windows, set up a separate environment first.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
python -m pytest -q
python -m ai_evaluation
```

If PowerShell blocks activation, replace `python` with `.\.venv\Scripts\python.exe` in the last three commands. On Linux use `python3.11 -m venv .venv` and `source .venv/bin/activate`. Dependency installation may need package index access. Tests and evaluation run offline. No keys, cameras, other packages from the team, or paid services are used.

The main results combine both splits. These two commands reproduce the separate source-group reports.

```powershell
python -m ai_evaluation --split dev --out results/dev
python -m ai_evaluation --split test --out results/test
```

## Rebuild the synthetic clips locally

The repository includes the staged JPEG views and their timing labels. After installing the test dependencies, run the following from the repository root to generate the two MP4 files locally. Tests generate and verify both clips in a temporary folder. The evaluator runs directly from the images and labels.

```powershell
python -m ai_evaluation.clips
```

Keep video recordings, local secrets and private materials out of Git.

## What to inspect

- [Checkout view](fixtures/media/checkout-empty.jpg) is the development workstation. In `fixtures/media/checkout.mp4`, jump to 05:00 for the five-minute threshold and 05:30 for the return.
- [Reception view](fixtures/media/reception-occupied.jpg) is the held-out workstation. In `fixtures/media/reception.mp4`, it becomes empty at 00:15 and occupied at 06:00.
- [Source register](sources.csv) records permissions, filenames, labels, groups, splits and dates. The clips are synthetic 1 fps sequences of staged still images, generated for this assignment. The two locations are separate source groups. The six distinct extracted views include clear, occupied and blocked examples. The additional empty studio photo uses Greg Zaal's [Poly Haven Studio](https://polyhaven.com/a/poly_haven_studio) under [CC0](https://polyhaven.com/license). No real people were filmed or identified.
- [Human-readable experiment notes](EXPERIMENTS.md) explain the settings and limitations. [Test split CSV](results/test/report.csv) contains only the reception sequence.

## Implementation and public interface

```python
import json
from pathlib import Path
from ai_evaluation import evaluate, fake_pipeline, load_dataset, sweep

config = json.loads(Path("fixtures/config.json").read_text(encoding="utf-8"))
dataset = load_dataset(config["interval_seconds"])
report = evaluate(dataset, fake_pipeline, config)
print(report["events"])
experiments = sweep(fake_pipeline, config, split="dev")
```

`evaluate(dataset, pipeline, config)` accepts the version 3.0 list of sequence dictionaries. The injected callable receives `(sequence, config)` and returns `{"observations": [...], "events": [...]}`. Supply rules and expected events for the selected interval. A mismatch stops scoring so an old sampling grid cannot silently change the result. A sampled prediction must also preserve its frame timestamp, schema, camera and zone. The lead can pass another callable without changing the scoring code. `sweep(pipeline, config, split=None)` builds the interval-specific cases and passes the selected interval and maximum side to the callable. Actual preprocessing, inference and event generation belong to that callable.

The evaluator copies caller inputs before invoking an adapter. It scores only the sampled frame IDs. The base sequence has a sample every 15 seconds. Each camera and zone uses its first timestamp as the clock origin. The next sample is the first frame at or after the next target. Gaps skip elapsed targets. All timestamps are UTC strings ending in Z.

`fixtures/labels.json` describes the local files and independently annotated periods. Endpoints are inclusive on the 15-second grid. Frames contain BGR image arrays, normalized ROI, metadata, and expected facts. A decodable but obstructed view has an empty ground-truth dictionary. The small label oracle derives expected events for the demo rule at each selected interval. The threshold is 300 seconds. A gap greater than 1.5 times the interval interrupts the run.

`fixtures/predictions.json` defines mock answers separately by sequence, selected interval and image setting. Its schedules specify opening start, opening observation and closing observation offsets. No label or expected event is consulted by the fake pipeline. This adapter accepts only registered sequence IDs and the nine settings. Its latencies, errors and mock budget are preset. Contract mock token counts and costs are zero. The absent-cost case uses null to verify missing values. The simulated budget is separate from logged costs.

## Reading the reports

The JSON includes the default perfect scenario, all nine experiments and the individual failure cases. CSV has one row per setting. Each result is labeled mock. JSON null and blank CSV cells indicate an undefined statistic.

- Only opened events count. For each expected opening in chronological order, select the closest unused prediction in the same sequence, camera, zone and rule within 60 seconds inclusive. Earlier starts win ties. Unmatched predictions are extra events. Unmatched truth events are missed. Delay is predicted observed_at minus expected observed_at, in seconds. Negative means early.
- Empty is the positive class. Unknown truth is excluded from binary metrics. An unknown, missing or errored answer on a truly empty frame counts as a false negative. An uncertain answer on occupied truth earns no true negative. Unknown and error rates use all sampled frames. A missing response counts as an error. A missing occupied fact on an otherwise successful answer counts as unknown.
- Precision is TP divided by TP + FP. Recall is TP divided by TP + FN. F1 is 2TP divided by 2TP + FP + FN. Zero denominators produce null. Costs use only known values and count missing entries. The complete total is null when any cost is unknown. Median and nearest-rank p95 use available latency values.

## Verification and limits

The tests cover report generation, inconsistent metadata, multiple clocks, perfect, missed, extra, duplicate, wrong-zone and missing observations, missing costs, empty data, tie handling, timestamp boundaries, known event delays, immutable inputs, source isolation, fixture independence and the offline sweep. Two additional hand-written synthetic timelines isolate delays and false openings without using video files.

No production accuracy, latency improvement or cost saving is inferred. The technical lead supplies the final integrated pipeline and runs the real evaluation.
