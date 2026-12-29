"""Independent timelines with hand-written expectations, no media or rule engine."""
from datetime import datetime, timedelta

import numpy as np

from ai_evaluation import evaluate

CONFIG = dict(interval_seconds=30, max_side=768, jpeg_quality=80, inference={"provider":"mock"})


def at(t):
    return (datetime(2026, 12, 19, 9) + timedelta(seconds=t)).isoformat() + "Z"


def event(identity, start, observed, action="opened"):
    return dict(schema_version="3.0", event_id=identity, camera_id="sim", zone_id="desk",
                rule_id="demo-empty", action=action, start_at=at(start), observed_at=at(observed),
                duration_seconds=observed-start, evidence_frame_id=f"T{observed}",
                end_reason="restored" if action=="closed" else None)


def make_sequence(name, times, empty_to, events):
    frames = []
    for t in times:
        meta = dict(schema_version="3.0", camera_id="sim", zone_id="desk",
                    zone_description="Synthetic desk", frame_id=f"T{t}", timestamp=at(t),
                    quality="ok", reason=None)
        frames.append(dict(meta=meta, image_bgr=np.zeros((2, 2, 3), dtype=np.uint8),
                           roi=[0,0,1,1], expected_facts={"occupied":t > empty_to}))
    return dict(sequence_id=name, frames=frames, expected_events=events,
                rules=[dict(id="demo-empty", fact="occupied", equals=False, duration_seconds=300,
                            sampling_interval_seconds=30, enabled=True)])


def fixed_answers(sequence, config):
    answers = {"late": (range(0,391,30), 360,
                        [event("D",30,360), event("D",30,390,"closed")]),
               "spurious": ([0,30,60,90,120,150,180,210,240,270,300], 300,
                            [event("S",0,300)])}
    times, final_empty, events = answers[sequence["sequence_id"]]
    observations = [dict(f["meta"], provider="mock", model="mock-v1", input_tokens=0, output_tokens=0,
                         cost_usd=0, latency_ms=12, status="ok", facts={"occupied":t > final_empty})
                    for f in sequence["frames"] for t in times if f["meta"]["frame_id"]==f"T{t}"]
    return dict(observations=observations, events=events)


def test_known_delay_and_close():
    seq = make_sequence("late", range(0,391,15), 330,
                        [event("truth",0,300), event("truth",0,360,"closed")])
    r = evaluate([seq],fixed_answers,CONFIG)
    assert r["events"]["detection_delay_seconds"] == [60]
    assert r["events"]["tp"] == 1 and r["events"]["fp"] == 0
    assert r["frames"]["fp"] == 1


def test_no_true_event_with_false_open_and_irregular_times():
    seq = make_sequence("spurious", [0,1,29,30,59,60,61,90,120,150,180,210,240,270,300], 270, [])
    r = evaluate([seq],fixed_answers,CONFIG)
    assert r["events"]["fp"] == 1 and r["events"]["recall"] is None
    assert r["frames"]["sampled"] == 11 and r["frames"]["fp"] == 1
