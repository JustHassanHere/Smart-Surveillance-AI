# Mock optimization experiments

## Question

How do the evaluation counts change when the lead chooses a different sampling interval or image size? These experiments test the evaluation harness. All predictions, timings and budgets are scripted.

## Method

Three source groups supply 55 labeled points at the 15-second base rate. The development groups are the green checkout and the CC0 studio. The test group is the blue reception desk. The sweep samples by timestamp, updates the rule interval and recomputes expected openings from the labels for each interval. The mock consumes its own answer file. JPEG quality is fixed at 80.

The 384 setting injects an unknown checkout response and a reception error at 120 seconds. The 512 setting delays the checkout's first empty prediction by one sample. The 768 setting uses the perfect fixture. These differences are deliberate stress cases. No image size was measured to be faster or more accurate.

## Combined results

| Mock interval | Max side | Frames | Event TP | FP | FN | Empty-frame FN | Mean delay (s) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 15 | 384 | 55 | 0 | 0 | 2 | 2 | n/a |
| 15 | 512 | 55 | 2 | 0 | 0 | 1 | 7.5 |
| 15 | 768 | 55 | 2 | 0 | 0 | 0 | 0 |
| 30 | 384 | 29 | 0 | 0 | 2 | 2 | n/a |
| 30 | 512 | 29 | 1 | 0 | 1 | 1 | 0 |
| 30 | 768 | 29 | 2 | 0 | 0 | 0 | 0 |
| 60 | 384 | 16 | 0 | 0 | 1 | 2 | n/a |
| 60 | 512 | 16 | 0 | 0 | 1 | 1 | n/a |
| 60 | 768 | 16 | 1 | 0 | 0 | 0 | 0 |

## What the counts show

The reception desk first appears empty at second 15, 30 or 60 depending on the sample grid. With 60-second sampling, the desk is occupied again at second 360. The last empty sample at 300 is only 240 seconds after the first empty sample. Consequently that split has no expected opening at 60 seconds. A perfect pooled event score at that interval covers only one opening.

With 15-second sampling and the delayed checkout prediction, the matched openings are 15 and 0 seconds late. Their mean is 7.5 seconds. With 30-second sampling the delayed opening disappears because the worker has returned at second 330. The zero delay in that row describes one remaining match and must be read alongside the missed event.

The fixture assigns 90, 145 or 240 ms per frame and illustrative budgets of USD 0.00008, 0.00015 or 0.00031 per call respectively. The CSV mock_budget_usd column multiplies these arbitrary inputs by the sampled counts. No provider was billed. The all-missing-cost case demonstrates null handling separately.

## Next experiment for the lead

Run the same nine settings with a real injected callable on consented and independently annotated footage. Use more locations and more than two positive events, report results by split, and compare observed delay and missed events before making a recommendation. The present mock fixtures cannot establish a preferred production setting.
