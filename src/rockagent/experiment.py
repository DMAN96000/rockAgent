"""Experiment specification and lifecycle.

An experiment record has two parts that are never mixed:

* the ``proposal`` (question, hypotheses, baseline, metrics, thresholds, plan),
  which is a generated proposal until a named person approves it, and is frozen
  by hash at approval;
* what happened afterwards (``observed_results``, ``interpretation``,
  ``decision``), which can only be added through recorded runs.

Lifecycle: draft -> approved -> results_recorded -> concluded, or -> stopped.
"""

from __future__ import annotations

import operator

from .canon import now_iso, sha256_obj
from .errors import FrozenRecordError, TransitionError, ValidationError
from .provenance import DATA_PROVENANCE

STATUSES = ("draft", "approved", "results_recorded", "concluded", "stopped")
OUTCOMES = ("success", "failure", "inconclusive")
OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt}
DIRECTIONS = ("higher_is_better", "lower_is_better")
DISPOSITIONS = ("baseline", "deferred", "excluded")


def empty_proposal() -> dict:
    return {
        "business_question": "",
        "decision_supported": "",
        "available_data": [],
        "unavailable_data": [],
        "data_limitations": [],
        "assumptions": [],
        "hypotheses": [],
        "baseline": {"capability_id": "", "method": "", "description": ""},
        "candidate_methods": [],
        "evaluation_set": {
            "description": "",
            "size": None,
            "construction": "",
            "requires_human_judgments": False,
            "judgment_protocol": "",
        },
        "metrics": [],
        "success_thresholds": [],
        "failure_thresholds": [],
        "stopping_conditions": [],
        "capability_requirements": [],
        "execution_plan": [],
    }


def _text(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _objects(proposal, key, required, errors) -> list:
    """Check ``proposal[key]`` is a list of objects carrying the required text fields."""
    items = proposal.get(key)
    if not isinstance(items, list):
        errors.append(f"{key} must be a list")
        return []
    good = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"{key}[{index}] must be an object")
            continue
        missing = [name for name in required if not _text(item.get(name))]
        if missing:
            errors.append(f"{key}[{index}] is missing {', '.join(missing)}")
        good.append(item)
    return good


def _strings(proposal, key, errors) -> list:
    items = proposal.get(key)
    if not isinstance(items, list) or not all(_text(item) for item in items):
        errors.append(f"{key} must be a list of non-empty strings")
        return []
    return items


def validate_proposal(proposal) -> tuple:
    """Return ``(errors, gaps)``.

    ``errors`` are structural problems that are never acceptable, even in a
    draft. ``gaps`` are parts a draft may leave open but an approved experiment
    may not.
    """
    errors, gaps = [], []
    template = empty_proposal()
    if not isinstance(proposal, dict):
        return ["proposal must be an object"], gaps
    for key in proposal:
        if key not in template:
            errors.append(f"unknown proposal field '{key}'")
    for key in template:
        if key not in proposal:
            errors.append(f"proposal field '{key}' is missing")
    if errors:
        return errors, gaps

    for key in ("business_question", "decision_supported"):
        if not isinstance(proposal[key], str):
            errors.append(f"{key} must be text")
        elif not proposal[key].strip():
            gaps.append(f"{key} is empty")

    data = _objects(proposal, "available_data", ("name", "description"), errors)
    for item in data:
        if item.get("provenance") not in DATA_PROVENANCE:
            errors.append(
                f"available_data '{item.get('name')}': provenance must be one of "
                + ", ".join(DATA_PROVENANCE)
            )
        elif item["provenance"] == "observed" and not _text(item.get("evidence")):
            errors.append(
                f"available_data '{item.get('name')}': provenance 'observed' needs 'evidence' "
                "saying how it was inspected"
            )
        if not isinstance(item.get("fields", []), list):
            errors.append(f"available_data '{item.get('name')}': fields must be a list")
    if not data:
        gaps.append("available_data is empty")
    _objects(proposal, "unavailable_data", ("name", "impact"), errors)
    _strings(proposal, "data_limitations", errors)
    _strings(proposal, "assumptions", errors)

    hypotheses = _objects(proposal, "hypotheses", ("id", "statement"), errors)
    if not hypotheses:
        gaps.append("no hypotheses")
    for item in hypotheses:
        if not _text(item.get("falsified_if")):
            gaps.append(f"hypothesis '{item.get('id')}' does not say what would falsify it")

    baseline = proposal["baseline"]
    if not isinstance(baseline, dict):
        errors.append("baseline must be an object")
        baseline = {}
    for key in ("capability_id", "method", "description"):
        if not _text(baseline.get(key)):
            gaps.append(f"baseline.{key} is empty")

    for item in _objects(proposal, "candidate_methods", ("capability_id", "method", "rationale"), errors):
        if item.get("disposition") not in DISPOSITIONS:
            errors.append(
                f"candidate method '{item.get('method')}': disposition must be one of "
                + ", ".join(DISPOSITIONS)
            )

    evaluation = proposal["evaluation_set"]
    if not isinstance(evaluation, dict):
        errors.append("evaluation_set must be an object")
        evaluation = {}
    if not isinstance(evaluation.get("requires_human_judgments"), bool):
        errors.append("evaluation_set.requires_human_judgments must be true or false")
    size = evaluation.get("size")
    if size is not None and (not isinstance(size, int) or isinstance(size, bool) or size <= 0):
        errors.append("evaluation_set.size must be a positive whole number")
    for key in ("description", "construction"):
        if not _text(evaluation.get(key)):
            gaps.append(f"evaluation_set.{key} is empty")
    if size is None:
        gaps.append("evaluation_set.size is not set")
    if evaluation.get("requires_human_judgments") and not _text(evaluation.get("judgment_protocol")):
        gaps.append("evaluation_set.judgment_protocol is empty although human judgments are required")

    metrics = _objects(proposal, "metrics", ("id", "name"), errors)
    metric_ids = [item.get("id") for item in metrics]
    if len(set(metric_ids)) != len(metric_ids):
        errors.append("metric ids must be unique")
    for item in metrics:
        if item.get("direction") not in DIRECTIONS:
            errors.append(f"metric '{item.get('id')}': direction must be one of {', '.join(DIRECTIONS)}")
        if not _text(item.get("definition")):
            gaps.append(f"metric '{item.get('id')}' has no definition")
    if not metrics:
        gaps.append("no metrics")

    for key in ("success_thresholds", "failure_thresholds"):
        items = proposal[key]
        if not isinstance(items, list):
            errors.append(f"{key} must be a list")
            continue
        if not items:
            gaps.append(f"no {key}")
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"{key}[{index}] must be an object")
                continue
            if item.get("metric") not in metric_ids:
                errors.append(f"{key}[{index}] refers to undefined metric '{item.get('metric')}'")
            if item.get("op") not in OPS:
                errors.append(f"{key}[{index}]: op must be one of {', '.join(OPS)}")
            if not _number(item.get("value")):
                errors.append(f"{key}[{index}]: value must be a number")

    if not _strings(proposal, "stopping_conditions", errors):
        gaps.append("no stopping_conditions")
    requirements = _objects(proposal, "capability_requirements", ("capability_id", "reason"), errors)
    if not requirements:
        gaps.append("no capability_requirements")
    for item in requirements:
        if "build_spec" in item and not isinstance(item["build_spec"], dict):
            errors.append(f"capability requirement '{item.get('capability_id')}': build_spec must be an object")
    required_ids = [item.get("capability_id") for item in requirements]
    if _text(baseline.get("capability_id")) and baseline["capability_id"] not in required_ids:
        gaps.append("the baseline's capability is not listed in capability_requirements")
    if not _strings(proposal, "execution_plan", errors):
        gaps.append("no execution_plan")
    return errors, gaps


def approval_blockers(store, experiment) -> tuple:
    """Return ``(blockers, warnings)`` from the catalog and the question's data readiness."""
    from .recommend import readiness  # local import: recommend builds on this module

    blockers, warnings = [], []
    proposal = experiment["proposal"]
    question = None
    if experiment.get("question_id") and store.exists("questions", experiment["question_id"]):
        question = store.load("questions", experiment["question_id"])
    for requirement in proposal.get("capability_requirements", []):
        capability_id = requirement.get("capability_id")
        if not store.capability_exists(capability_id):
            blockers.append(f"capability '{capability_id}' is not in the catalog")
            continue
        capability = store.load_capability(capability_id)
        if capability["status"] == "rejected":
            blockers.append(f"capability '{capability_id}' was rejected; choose another method or reopen it")
        elif capability["status"] == "unavailable":
            reason = (capability.get("blocked") or {}).get("reason", "no reason recorded")
            blockers.append(f"capability '{capability_id}' is unavailable: {reason}")
        elif capability["status"] in ("cataloged", "planned"):
            warnings.append(
                f"capability '{capability_id}' is {capability['status']}: it must be built before "
                "the experiment can run"
            )
        elif capability["status"] == "implemented_unvalidated":
            warnings.append(f"capability '{capability_id}' has code but no real-data validation")
        if question is None:
            continue
        for item in readiness(question, capability)["requirements"]:
            label = f"{capability_id}.{item['id']} ({item['description']})"
            if item["status"] == "unmet":
                blockers.append(f"minimum data requirement is not met: {label}")
            elif item["status"] == "unknown":
                blockers.append(f"minimum data requirement has not been assessed: {label}")
            elif item["provenance"] != "observed":
                warnings.append(f"data requirement is {item['provenance']}, not inspected: {label}")
    for item in proposal.get("available_data", []):
        if item.get("provenance") in ("user_claimed", "assumed"):
            warnings.append(f"available data '{item.get('name')}' is {item['provenance']}, not inspected")
    return blockers, warnings


def _event(action, by, **extra) -> dict:
    return {"at": now_iso(), "action": action, "by": by, **extra}


def new_experiment(store, *, title, proposal, question_id=None, generated_by="unspecified") -> dict:
    errors, _ = validate_proposal(proposal)
    if errors:
        raise ValidationError(errors)
    return store.create(
        "experiments",
        {
            "title": title,
            "question_id": question_id,
            "status": "draft",
            "proposal_provenance": "generated_proposal",
            "proposal": proposal,
            "approval": None,
            "observed_results": [],
            "interpretation": None,
            "limitations": [],
            "decision": None,
            "lessons_learned": [],
            "recommended_next_build": None,
            "history": [_event("created", generated_by)],
        },
    )


def update_proposal(store, experiment_id, proposal, by="unspecified") -> dict:
    experiment = store.load("experiments", experiment_id)
    if experiment["status"] != "draft":
        raise FrozenRecordError(
            f"{experiment_id} is {experiment['status']}; only a draft proposal can be edited. "
            "Create a new experiment to change the design."
        )
    errors, _ = validate_proposal(proposal)
    if errors:
        raise ValidationError(errors)
    experiment["proposal"] = proposal
    experiment["history"].append(_event("proposal_updated", by))
    return store.update("experiments", experiment)


def approve(store, experiment_id, by) -> dict:
    if not _text(by):
        raise TransitionError("approval needs the name of the person approving (--by)")
    experiment = store.load("experiments", experiment_id)
    if experiment["status"] != "draft":
        raise TransitionError(f"{experiment_id} is {experiment['status']}, not a draft")
    errors, gaps = validate_proposal(experiment["proposal"])
    blockers, _ = approval_blockers(store, experiment)
    if errors or gaps or blockers:
        raise ValidationError(errors + gaps + blockers)
    experiment["approval"] = {
        "by": by,
        "at": now_iso(),
        "proposal_sha256": sha256_obj(experiment["proposal"]),
    }
    experiment["status"] = "approved"
    experiment["proposal_provenance"] = "approved_proposal"
    experiment["history"].append(_event("approved", by))
    return store.update("experiments", experiment)


def verify_frozen(experiment) -> None:
    approval = experiment.get("approval")
    if not approval:
        raise TransitionError(f"{experiment['id']} has not been approved")
    if sha256_obj(experiment["proposal"]) != approval["proposal_sha256"]:
        raise FrozenRecordError(
            f"{experiment['id']}: the proposal no longer matches the version that was approved"
        )


def threshold_outcome(proposal, run) -> dict:
    """Compare a run's evaluation records with the proposal's thresholds.

    failure      - any failure threshold is triggered;
    success      - every success threshold is met and none of the above;
    inconclusive - anything else, including a thresholded metric that was not reported.
    """
    values = {record["metric"]: record["value"] for record in run.get("evaluation_records", [])}
    checks, missing = [], []
    for kind in ("failure_thresholds", "success_thresholds"):
        for threshold in proposal.get(kind, []):
            metric = threshold["metric"]
            if metric not in values:
                missing.append(metric)
                continue
            checks.append(
                {
                    "kind": kind[:-1],
                    "metric": metric,
                    "op": threshold["op"],
                    "threshold": threshold["value"],
                    "observed": values[metric],
                    "holds": OPS[threshold["op"]](values[metric], threshold["value"]),
                }
            )
    failures = [c for c in checks if c["kind"] == "failure_threshold" and c["holds"]]
    successes = [c for c in checks if c["kind"] == "success_threshold"]
    if failures:
        outcome = "failure"
    elif missing or not successes:
        outcome = "inconclusive"
    elif all(c["holds"] for c in successes):
        outcome = "success"
    else:
        outcome = "inconclusive"
    return {"outcome": outcome, "checks": checks, "missing_metrics": sorted(set(missing))}


def supported_outcome(experiment, run) -> dict:
    """The strongest outcome the evidence allows.

    Metrics alone are not enough: a run on synthetic data, or one whose evidence
    is incomplete, can support nothing stronger than "inconclusive".
    """
    result = threshold_outcome(experiment["proposal"], run)
    caveats = []
    if run.get("data_kind") != "real":
        caveats.append(f"input data is {run.get('data_kind')}, not real data")
    if run.get("evidence_status") != "complete":
        caveats.append("evidence is incomplete: " + "; ".join(run.get("evidence_gaps", [])))
    result["metric_outcome"] = result["outcome"]
    if caveats:
        result["outcome"] = "inconclusive"
    result["caveats"] = caveats
    return result


def conclude(store, experiment_id, conclusion, by) -> dict:
    """Record interpretation, limitations and decision for an experiment with results."""
    if not _text(by):
        raise TransitionError("a conclusion needs the name of the person deciding (--by)")
    experiment = store.load("experiments", experiment_id)
    if experiment["status"] != "results_recorded":
        raise TransitionError(
            f"{experiment_id} is {experiment['status']}: an interpretation or decision needs "
            "recorded results first"
        )
    verify_frozen(experiment)
    allowed = {"run_id", "interpretation", "limitations", "decision"}
    problems = [f"unknown conclusion field '{key}'" for key in conclusion if key not in allowed]
    run_id = conclusion.get("run_id")
    if run_id not in experiment["observed_results"]:
        problems.append(f"run_id must be one of this experiment's runs: {experiment['observed_results']}")
    if not _text(conclusion.get("interpretation")):
        problems.append("interpretation is empty")
    limitations = conclusion.get("limitations", [])
    if not isinstance(limitations, list) or not all(_text(item) for item in limitations):
        problems.append("limitations must be a list of non-empty strings")
    decision = conclusion.get("decision")
    if not isinstance(decision, dict) or decision.get("outcome") not in OUTCOMES:
        problems.append(f"decision.outcome must be one of {', '.join(OUTCOMES)}")
    elif not _text(decision.get("action")):
        problems.append("decision.action must say what will be done")
    if problems:
        raise ValidationError(problems)

    supported = supported_outcome(experiment, store.load("runs", run_id))
    claimed = decision["outcome"]
    if claimed == "success" and supported["outcome"] != "success":
        reasons = supported["caveats"] or [f"thresholds give '{supported['metric_outcome']}'"]
        raise TransitionError(
            f"{experiment_id}: 'success' is not supported by {run_id} ({'; '.join(reasons)})"
        )
    if claimed == "failure" and supported["outcome"] != "failure" and not _text(decision.get("override_reason")):
        raise TransitionError(
            f"{experiment_id}: thresholds give '{supported['outcome']}', not 'failure'. A stricter "
            "human judgment is allowed but needs decision.override_reason."
        )
    now = now_iso()
    experiment["interpretation"] = {
        "text": conclusion["interpretation"],
        "by": by,
        "at": now,
        "based_on_runs": [run_id],
    }
    experiment["limitations"] = limitations
    experiment["decision"] = {
        "outcome": claimed,
        "action": decision["action"],
        "override_reason": decision.get("override_reason"),
        "by": by,
        "at": now,
        "run_id": run_id,
        "supported_outcome": supported["outcome"],
        "threshold_checks": supported["checks"],
    }
    experiment["status"] = "concluded"
    experiment["history"].append(_event("concluded", by, outcome=claimed, run_id=run_id))
    return store.update("experiments", experiment)


def stop(store, experiment_id, reason, by) -> dict:
    """Stop an experiment because a stopping condition was met. No results are implied."""
    if not _text(by) or not _text(reason):
        raise TransitionError("stopping an experiment needs --by and --reason")
    experiment = store.load("experiments", experiment_id)
    if experiment["status"] in ("concluded", "stopped"):
        raise TransitionError(f"{experiment_id} is already {experiment['status']}")
    experiment["status"] = "stopped"
    experiment["history"].append(_event("stopped", by, reason=reason))
    return store.update("experiments", experiment)
