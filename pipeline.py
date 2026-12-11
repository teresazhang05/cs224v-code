"""Review a trace, then test a selected correction with task-specific adapters."""

from copy import deepcopy
import json
from statistics import mean

from jsonschema import ValidationError, validate

from prompts import PROMPTS
from schemas import SCHEMAS


def _validate(value, schema):
    # Adapters return JSON data, including finite numbers rather than NaN/Inf.
    json.dumps(value, allow_nan=False)
    try:
        validate(value, schema)
    except ValidationError as error:
        raise ValueError(error.message) from error


def _call(call_agent, role, payload, schema_name):
    schema = SCHEMAS[schema_name]
    result = call_agent(role, PROMPTS[role], deepcopy(payload), deepcopy(schema))
    _validate(result, schema)
    return deepcopy(result)


def _step_ids(trace):
    _validate(trace, SCHEMAS["trace"])
    ids = [step["id"] for step in trace["steps"]]
    if len(set(ids)) != len(ids) or {"task", "final"}.intersection(ids):
        raise ValueError("Step IDs must be unique; task and final are reserved.")
    return ids


def _check_findings(report, allowed):
    ids = [finding["id"] for finding in report["findings"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Finding IDs must be unique within a report.")
    for finding in report["findings"]:
        cited = {item["step_id"] for item in finding["evidence"]}
        if not cited.issubset(allowed):
            raise ValueError("A finding cites an unknown evidence ID.")
        first = finding["first_observed"]
        if first is not None and first not in allowed:
            raise ValueError("The first observed occurrence has an unknown ID.")
        if finding["status"] == "supported" and not cited:
            raise ValueError("Supported findings need evidence.")


def audit(trace, call_agent):
    """Run separate forward/backward reviews, then task-wide review and synthesis."""
    allowed = set(_step_ids(trace)) | {"task", "final"}
    reviews = {}
    for role in ("forward", "backward"):
        reviews[role] = _call(call_agent, role, {"trace": trace}, "review")
        _check_findings(reviews[role], allowed)

    reviews["patterns"] = _call(
        call_agent, "patterns", {"trace": trace, "reviews": reviews}, "review"
    )
    _check_findings(reviews["patterns"], allowed)
    report = _call(
        call_agent, "consolidate", {"trace": trace, "reviews": reviews}, "review"
    )
    _check_findings(report, allowed)
    return {"trace_id": trace["id"], "reviews": reviews, "report": report}


def _summarize(trials):
    summary = {}
    for condition in ("unchanged", "corrected"):
        outcomes = [row["outcome"] for row in trials if row["condition"] == condition]
        completed = [row for row in outcomes if row["status"] == "completed"]
        target = [row["target_pass"] for row in completed if row["target_pass"] is not None]
        preserved = [row["preservation_pass"] for row in completed
                     if row["preservation_pass"] is not None]
        scores = [row["final_score"] for row in completed if row["final_score"] is not None]
        summary[condition] = {
            "attempted": len(outcomes),
            "completed": len(completed),
            "target_passes": sum(target),
            "target_assessed": len(target),
            "preservation_passes": sum(preserved),
            "preservation_assessed": len(preserved),
            "mean_score": mean(scores) if scores else None,
            "scored": len(scores),
        }
    return summary


def test_correction(trace, finding, checkpoint, call_agent, replay, repeats=3):
    """Propose/check a correction and compare fresh continuations of one state.

    call_agent starts a separate context for each role. replay restores the
    environment and measures both conditions using the same supplied checks.
    """
    ids = _step_ids(trace)
    if checkpoint not in ids:
        raise ValueError("Checkpoint must name a recorded step.")
    if type(repeats) is not int or repeats < 1:
        raise ValueError("repeats must be a positive integer.")
    _validate({"findings": [finding], "unexamined": [], "evidence_requests": []},
              SCHEMAS["review"])
    _check_findings({"findings": [finding]}, set(ids) | {"task", "final"})
    if finding["status"] != "supported":
        raise ValueError("Select a supported finding before proposing a correction.")

    prefix = {
        "id": trace["id"],
        "task": trace["task"],
        "steps": deepcopy(trace["steps"][:ids.index(checkpoint) + 1]),
    }
    # Select a target retrospectively without passing its later history to repair.
    target = {"id": finding["id"], "requirement": finding["requirement"]}
    correction = _call(call_agent, "repair", {
        "prefix": prefix, "checkpoint": checkpoint, "target": target,
    }, "correction")
    if correction["finding_id"] != finding["id"] or correction["checkpoint"] != checkpoint:
        raise ValueError("The correction changed the selected finding or checkpoint.")
    allowed = {step["id"] for step in prefix["steps"]} | {"task"}
    if not set(correction["evidence"]).issubset(allowed):
        raise ValueError("A correction cites evidence outside the checkpoint prefix.")

    result = {"correction": correction, "check": None, "trials": [],
              "summary": {}, "analysis": None}
    if not correction["eligible"]:
        return result
    if (correction["kind"] == "none" or not correction["evidence"]
            or any(not correction[key].strip()
                   for key in ("change", "target_check", "preservation_check"))):
        raise ValueError("An eligible correction needs an edit, evidence, and checks.")

    check = _call(call_agent, "check", {
        "prefix": prefix, "target": target, "correction": correction,
    }, "check")
    result["check"] = check
    if check["decision"] != "approve" or check["required_changes"]:
        return result

    checks = {"target": correction["target_check"],
              "preservation": correction["preservation_check"]}
    for run in range(1, repeats + 1):
        for condition in ("unchanged", "corrected"):
            edit = correction if condition == "corrected" else None
            outcome = replay(deepcopy(prefix), deepcopy(edit), run, deepcopy(checks))
            _validate(outcome, SCHEMAS["outcome"])
            result["trials"].append({"condition": condition, "run": run,
                                     "outcome": deepcopy(outcome)})

    result["summary"] = _summarize(result["trials"])
    result["analysis"] = _call(call_agent, "analysis", {
        "correction": correction, "trials": result["trials"],
        "summary": result["summary"],
    }, "analysis")
    return result
