"""Fixture-backed mock. This module never reads a label or an expected event."""
from .data import read_json, sampled, utc


def fake_pipeline(sequence, config):
    database = read_json("predictions.json")
    sid = sequence["sequence_id"]
    step, side = config["interval_seconds"], config["max_side"]
    key = f"{step}x{side}"
    case = config.get("inference", {}).get("scenario", "perfect")
    if sid not in database["sequences"] or key not in database["settings"]:
        raise ValueError(f"No prediction fixture for {sid} with setting {key}")
    if case != "sweep" and case not in database["scenarios"]:
        raise ValueError(f"No prediction fixture for scenario {case}")
    fixture = database["sequences"][sid]
    setting = database["settings"][key]
    variant = database["scenarios"].get(case, {})
    profile = setting["profile"] if case == "sweep" else "perfect"
    if any(r["sampling_interval_seconds"] != step for r in sequence["rules"]):
        raise ValueError("Set each rule sampling interval to interval_seconds")
    observations, events = [], []
    frames = list(sampled(sequence["frames"], step))
    if not frames:
        return {"observations": [], "events": []}
    origin = utc(frames[0]["meta"]["timestamp"])
    metadata = {}
    for frame in frames:
        meta = frame["meta"]
        t = (utc(meta["timestamp"]) - origin).total_seconds()
        metadata[t] = meta
        answer = next(v for at,v in reversed(fixture["answers"]) if at <= t)
        answer = fixture.get("overrides", {}).get(profile, {}).get(str(int(t)), answer)
        if t == 0 and "override" in variant:
            answer = variant["override"]
        if meta["quality"] == "unusable":
            answer = "unknown"
        status = answer if answer in ("error", "unknown") else "ok"
        observations.append(dict(meta, status=status,
            reason=None if status == "ok" else meta.get("reason") or f"mock {status}",
            facts={"occupied":answer == "occupied"} if status == "ok" else {},
            provider="mock", model="mock-v1", input_tokens=0, output_tokens=0,
            cost_usd=None if variant.get("null_cost") else 0.0, latency_ms=setting["latency_ms"]))

    schedule = fixture.get("profiles", {}).get(profile, fixture["open_close"])[str(step)]
    scenario = variant.get("event")

    def emit(times, suffix, wrong_zone=False):
        start, opened, closed = times
        if start not in metadata or opened not in metadata:
            return
        m = metadata[start]
        common = dict(schema_version="3.0", event_id=f"mock-{sid}-{step}-{suffix}",
                      camera_id=m["camera_id"], zone_id="other-zone" if wrong_zone else m["zone_id"],
                      rule_id="demo-empty", start_at=m["timestamp"])
        for at, action in [(opened, "opened"), (closed, "closed")]:
            if at not in metadata:
                continue
            evidence = metadata[at]
            why = None
            if action == "closed":
                why = "unknown" if sid == "checkout" and at == 360 else "restored"
            events.append(dict(common, action=action, observed_at=evidence["timestamp"],
                               duration_seconds=at-start, evidence_frame_id=evidence["frame_id"],
                               end_reason=why))

    if schedule and scenario != "miss":
        emit(schedule, "base", scenario == "wrong_zone")
        if scenario == "duplicate":
            emit(schedule, "copy")
    if scenario == "extra":
        emit([60, 360, None], "extra")
    events.sort(key=lambda e: (e["observed_at"], e["event_id"]))
    return {"observations": observations, "events": events}
