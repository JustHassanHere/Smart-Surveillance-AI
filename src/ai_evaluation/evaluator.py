"""Score observations and opened events from an injected black box."""
import math
from bisect import bisect_left
from collections import defaultdict
from copy import deepcopy
from statistics import mean, median

from .data import sampled, utc


def ratio(a, b):
    return a / b if b else None


def scores(tp, fp, fn):
    return dict(tp=tp, fp=fp, fn=fn, precision=ratio(tp, tp+fp), recall=ratio(tp, tp+fn),
                f1=ratio(2*tp, 2*tp+fp+fn))


def match_events(expected, predicted, tolerance=60):
    """Visit true openings chronologically. Break equal distances by earlier prediction."""
    if type(tolerance) not in (int, float) or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("Event tolerance must be a nonnegative number of seconds")

    def opens(rows):
        for event in rows:
            if event["action"] not in ("opened", "closed"):
                raise ValueError(f"Invalid event action for {event['event_id']}")
            if event["action"] == "opened":
                yield event

    def group(event):
        return event["camera_id"], event["zone_id"], event["rule_id"]

    # Parse each timestamp once. Only the neighbors of the insertion point can win.
    available = defaultdict(list)
    for order, event in enumerate(opens(predicted)):
        available[group(event)].append((utc(event["start_at"]), order, event))
    for bucket in available.values():
        bucket.sort()
    matched, missed = [], []
    for truth in sorted(opens(expected), key=lambda e: utc(e["start_at"])):
        start = utc(truth["start_at"])
        bucket = available[group(truth)]
        right = bisect_left(bucket, (start,))
        neighbors = []
        if right:
            neighbors.append(bisect_left(bucket, (bucket[right-1][0],)))
        if right < len(bucket):
            neighbors.append(right)

        def distance(index):
            when, order, _ = bucket[index]
            return abs((when-start).total_seconds()), when, order

        best = min(neighbors, key=distance, default=None)
        if best is None or distance(best)[0] > tolerance:
            missed.append(deepcopy(truth))
            continue
        actual, _, event = bucket.pop(best)
        delay = (utc(event["observed_at"]) - utc(truth["observed_at"])).total_seconds()
        matched.append(dict(expected_event_id=truth["event_id"], predicted_event_id=event["event_id"],
                            detection_delay_seconds=delay, start_error_seconds=(actual-start).total_seconds(),
                            expected_frame_id=truth.get("evidence_frame_id"),
                            predicted_frame_id=event.get("evidence_frame_id")))
    remaining = sorted(item for bucket in available.values() for item in bucket)
    return matched, missed, [deepcopy(e) for _, _, e in remaining]


def evaluate(dataset, pipeline, config):
    """Return a JSON-compatible report. Expected events are supplied by the caller."""
    if not callable(pipeline):
        raise TypeError("pipeline must be callable")
    interval = config["interval_seconds"]
    seen, sequences, providers = set(), set(), set()
    matched, missed, extra, problems, breakdown = [], [], [], [], []
    latencies, costs = [], []
    tp = fp = fn = tn = unknown = errors = excluded = count = missing = 0
    for seq in dataset:
        sid = seq["sequence_id"]
        if not isinstance(sid, str) or not sid.strip() or sid in sequences:
            raise ValueError(f"Empty or repeated sequence ID: {sid}")
        sequences.add(sid)
        if any(rule["sampling_interval_seconds"] != interval for rule in seq["rules"]):
            raise ValueError(f"{sid}: expected events use a different sampling interval. "
                             f"Rebuild ground truth for {interval}s before scoring.")
        previous = tp, fp, fn, tn, unknown, errors
        for frame in seq["frames"]:
            fid = frame["meta"]["frame_id"]
            if not isinstance(fid, str) or not fid or fid in seen:
                raise ValueError(f"Invalid or repeated frame ID: {fid}")
            seen.add(fid)
        frames = {f["meta"]["frame_id"]:f for f in sampled(seq["frames"], interval)}
        # Preserve the full sequence interface even when a third-party adapter mutates it.
        payload = deepcopy(seq)
        result = pipeline(payload, deepcopy(config))
        observations = {}
        for obs in result["observations"]:
            fid = obs["frame_id"]
            if fid not in frames:
                continue
            if fid in observations:
                raise ValueError(f"Duplicate prediction for frame {fid}")
            expected_meta = frames[fid]["meta"]
            for field in ("schema_version", "camera_id", "zone_id", "timestamp"):
                if obs.get(field) != expected_meta[field]:
                    raise ValueError(f"{fid}: observation {field} differs from the sampled frame")
            observations[fid] = obs
        for fid, frame in frames.items():
            count += 1
            obs = observations.get(fid, {})
            if not obs:
                missing += 1
            else:
                providers.add(obs["provider"])
            status = obs.get("status", "error")
            if status not in ("ok", "unknown", "error"):
                raise ValueError(f"Invalid observation status for {fid}")
            value = obs.get("facts", {}).get("occupied") if status == "ok" else None
            label = frame["expected_facts"].get("occupied")
            if any(x is not None and type(x) is not bool for x in (value, label)):
                raise ValueError(f"Non-boolean occupancy for {fid}")
            if status == "error":
                errors += 1
            elif value is None:
                unknown += 1
            for field, collected in (("latency_ms", latencies), ("cost_usd", costs)):
                amount = obs.get(field)
                if amount is not None:
                    if type(amount) not in (float,int) or not math.isfinite(amount) or amount < 0:
                        raise ValueError(f"Invalid {field} for {fid}")
                    collected.append(amount)
            if label is None:
                excluded += 1
            elif label is False:
                if value is False:
                    tp += 1
                else:
                    fn += 1
            elif value is False:
                fp += 1
            elif value is True:
                tn += 1
            if value is None or (label is not None and value != label):
                issue = ("excluded_truth" if label is None else "missed_empty" if not label
                         else "false_empty" if value is False else "unresolved_occupied")
                problems.append(dict(sequence_id=sid, frame_id=fid, timestamp=frame["meta"]["timestamp"],
                                     expected_occupied=label, predicted_occupied=value,
                                     status=status if obs else "missing", issue=issue,
                                     reason=obs.get("reason") if obs else "No prediction returned"))
        pairs, lost, excess = match_events(seq["expected_events"], result["events"])
        matched.extend(dict(pair, sequence_id=sid) for pair in pairs)
        missed.extend(lost)
        extra.extend(excess)
        a, b, c, d, u, err = previous
        breakdown.append(dict(sequence_id=sid, sampled=len(frames), unknown=unknown-u, errors=errors-err,
                              frames=dict(scores(tp-a, fp-b, fn-c), tn=tn-d),
                              events=scores(len(pairs), len(excess), len(lost)),
                              missed_event_ids=[e["event_id"] for e in lost],
                              extra_event_ids=[e["event_id"] for e in excess]))

    delays = [r["detection_delay_seconds"] for r in matched]
    events = scores(len(matched), len(extra), len(missed))
    events.update(matches=matched, missed=missed, extra=extra, detection_delay_seconds=delays,
                  mean_delay_seconds=mean(delays) if delays else None)
    frames = scores(tp, fp, fn)
    frames.update(tn=tn, sampled=count, unknown=unknown, errors=errors, missing=missing,
                  excluded_truth=excluded, unknown_rate=ratio(unknown,count),
                  error_rate=ratio(errors,count), problems=problems)
    performance = dict(latency_count=len(latencies), mean_latency_ms=mean(latencies) if latencies else None,
                       median_latency_ms=median(latencies) if latencies else None,
                       p95_latency_ms=sorted(latencies)[math.ceil(.95*len(latencies))-1] if latencies else None,
                       known_cost_usd=math.fsum(costs) if costs else None, known_cost_count=len(costs),
                       missing_cost_count=count-len(costs),
                       total_cost_usd=math.fsum(costs) if costs and len(costs)==count else None)
    mock = "mock" in providers or config.get("inference", {}).get("provider") == "mock"
    return dict(schema_version="3.0", mode="mock" if mock else "injected", sequence_count=len(sequences),
                interval_seconds=interval, max_side=config["max_side"], events=events,
                frames=frames, performance=performance, sequences=breakdown)
