"""The label side of the harness. Does not import the prediction fixtures."""
import json
import sys
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path

import numpy as np
from PIL import Image


def fixtures():
    source = Path(__file__).resolve().parents[2] / "fixtures"
    if (source / "labels.json").is_file():
        return source
    return Path(sys.prefix) / "share" / "ai_evaluation" / "fixtures"


def read_json(name):
    return json.loads((fixtures() / name).read_text(encoding="utf-8"))


def utc(value):
    if not isinstance(value, str) or not value.endswith("Z"):
        raise ValueError(f"Expected UTC timestamp ending in Z, got {value!r}")
    return datetime.fromisoformat(value)


def sampled(frames, interval):
    """One clock per camera and zone, anchored at its first frame."""
    if type(interval) not in (int, float) or not isfinite(interval) or interval <= 0:
        raise ValueError("interval_seconds must be positive")
    due = {}
    step = timedelta(seconds=interval)
    if not step:
        raise ValueError("Sampling resolution must be at least one microsecond")
    for frame in sorted(frames, key=lambda f: utc(f["meta"]["timestamp"])):
        meta = frame["meta"]
        key = meta["camera_id"], meta["zone_id"]
        time = utc(meta["timestamp"])
        target = due.get(key, time)
        if time >= target:
            yield frame
            due[key] = target + ((time - target) // step + 1) * step


def expected_from_labels(frames, rule):
    """Annotation oracle for the single demo rule. No access to model answers."""
    step = rule["sampling_interval_seconds"]
    start = last = event_id = None
    result = []
    for f in sampled(frames, step):
        m = f["meta"]
        now = utc(m["timestamp"])
        value = f["expected_facts"].get("occupied")
        gap = last is not None and (now - last).total_seconds() > 1.5 * step
        last = now
        if gap or value is not False:
            if event_id:
                reason = "gap" if gap else "unknown" if value is None else "restored"
                result.append(dict(result[-1], action="closed", observed_at=m["timestamp"],
                                   evidence_frame_id=m["frame_id"], end_reason=reason,
                                   duration_seconds=(now - start).total_seconds()))
            start = event_id = None
        if value is False and rule["enabled"]:
            start = start or now
            duration = (now - start).total_seconds()
            if event_id is None and duration >= rule["duration_seconds"]:
                event_id = "expected-" + m["frame_id"]
                result.append(dict(schema_version="3.0", event_id=event_id, camera_id=m["camera_id"],
                                   zone_id=m["zone_id"], rule_id=rule["id"], action="opened",
                                   start_at=start.isoformat().replace("+00:00", "Z"),
                                   observed_at=m["timestamp"], duration_seconds=duration,
                                   evidence_frame_id=m["frame_id"], end_reason=None))
    return result


def load_dataset(interval_seconds=30, split=None):
    """Return the entire 15 s base grid, with truth specific to the requested interval."""
    sequences, groups, images = [], {}, {}
    if split not in (None, "dev", "test"):
        raise ValueError("split must be dev or test")
    for row in read_json("labels.json"):
        if groups.setdefault(row["group_id"], row["split"]) != row["split"]:
            raise ValueError("A source group may only appear in one split")
        if split and row["split"] != split:
            continue
        frames = []
        for t in range(0, row["last_s"] + 1, 15):
            labels = [(label, name) for a, b, label, name in row["labels"] if a <= t <= b]
            if len(labels) != 1 or labels[0][0] not in ("occupied", "empty", "unclear"):
                raise ValueError(f"Expected one valid label for {row['sequence_id']} at {t}s")
            label, filename = labels[0]
            if filename not in images:
                with Image.open(fixtures() / "media" / filename) as im:
                    images[filename] = np.asarray(im.convert("RGB"))[:, :, ::-1].copy()
            when = utc(row["start_at"]) + timedelta(seconds=t)
            seq = row["sequence_id"]
            meta = dict(schema_version="3.0", frame_id=f"{seq}-{t:04d}",
                        camera_id=row["camera_id"], zone_id=row["zone_id"],
                        zone_description=row["zone_description"],
                        timestamp=when.isoformat().replace("+00:00","Z"), quality="ok", reason=None)
            # Unclear is a human judgement on a decodable image.
            facts = {} if label == "unclear" else {"occupied": label == "occupied"}
            frames.append(dict(meta=meta, image_bgr=images[filename], roi=list(row["roi"]),
                               expected_facts=facts))
        rule = dict(id="demo-empty", fact="occupied", equals=False, duration_seconds=300,
                    sampling_interval_seconds=interval_seconds, enabled=True)
        sequences.append(dict(sequence_id=seq, frames=frames, rules=[rule],
                              expected_events=expected_from_labels(frames, rule)))
    return sequences
