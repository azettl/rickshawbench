"""Preserve original token counters without guessing provider conventions."""

COUNTERS = ("input_tokens", "output_tokens", "reasoning_tokens")


def check_usage(usage: dict) -> None:
    for key in COUNTERS:
        value = usage[key]
        if (value["count"] is None) != (value["missing"] is not None):
            raise ValueError(f"{key} must have either a count or a missing reason")
        if usage["source"] == "unavailable" and value["count"] is not None:
            raise ValueError("Measured usage needs a source")
    output = usage["output_tokens"]["count"]
    reasoning = usage["reasoning_tokens"]["count"]
    if (usage["output_includes_reasoning"] is True and output is not None
            and reasoning is not None and reasoning > output):
        raise ValueError("Reasoning subset exceeds reported output")


def total_tokens(usage: dict) -> int | None:
    """Return a non-overlapping total only when the reporting semantics permit it."""
    check_usage(usage)
    inputs, outputs, reasoning = (usage[k]["count"] for k in COUNTERS)
    if inputs is None or outputs is None:
        return None
    if usage["output_includes_reasoning"] is True or reasoning == 0:
        return inputs + outputs
    if usage["output_includes_reasoning"] is False and reasoning is not None:
        return inputs + outputs + reasoning
    return None


def aggregate(calls: list[dict]) -> dict:
    """Combine disjoint calls from one adapter. Never sum cumulative snapshots."""
    if not calls:
        return {"source": "unavailable", "output_includes_reasoning": None,
                **{k: {"count": None, "missing": "unreported"} for k in COUNTERS}}
    conventions = {(u["source"], u["output_includes_reasoning"]) for u in calls}
    if len(conventions) != 1:
        raise ValueError("Mixed reporting conventions within one attempt")
    for call in calls:
        check_usage(call)
    source, includes = conventions.pop()
    result = {"source": source, "output_includes_reasoning": includes}
    for key in COUNTERS:
        reasons = {call[key]["missing"] for call in calls}
        if reasons == {None}:
            result[key] = {"count": sum(call[key]["count"] for call in calls), "missing": None}
        else:
            result[key] = {"count": None, "missing": reasons.pop() if len(reasons) == 1 else "partial"}
    return result
