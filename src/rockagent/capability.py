"""Capability manifests and their status lifecycle.

``status`` is the single source of truth. "Implementation status" and
"validation status" are views derived from it (see ``status_view``), so the two
can never drift apart and "code exists" can never be read as "method is
validated".

    cataloged -> planned -> implemented_unvalidated -> validated_limited -> reusable
                                      |                      |                |
                                      +------> rejected <----+----------------+
    any status -> unavailable -> (back to the status it was blocked from)

Every forward step needs evidence held elsewhere in the registry:

* planned                  an approved experiment that requires the capability;
* implemented_unvalidated  a code reference (module and code version);
* validated_limited        a concluded experiment whose decision is "success",
                           resting on a real-data run with complete evidence;
* reusable                 validations from at least two experiments covering
                           two different use cases;
* rejected                 a concluded experiment whose decision is "failure".
"""

from __future__ import annotations

from .canon import now_iso
from .errors import TransitionError, ValidationError
from .experiment import supported_outcome

STATUSES = (
    "cataloged",
    "planned",
    "implemented_unvalidated",
    "validated_limited",
    "reusable",
    "rejected",
    "unavailable",
)

ALLOWED = {
    "cataloged": {"planned", "unavailable"},
    "planned": {"implemented_unvalidated", "cataloged", "unavailable"},
    "implemented_unvalidated": {"validated_limited", "rejected", "unavailable"},
    "validated_limited": {"reusable", "implemented_unvalidated", "rejected", "unavailable"},
    "reusable": {"validated_limited", "rejected", "unavailable"},
    "rejected": {"cataloged", "implemented_unvalidated"},
    "unavailable": set(),  # may only return to the status it was blocked from
}

_TEXT = ("id", "name", "purpose")
_TEXT_LISTS = (
    "task_types",
    "appropriate_use_cases",
    "inappropriate_use_cases",
    "optional_data",
    "advanced_methods",
    "evaluation_metrics",
    "common_failure_modes",
    "environment_assumptions",
    "security_and_approval",
    "activation_evidence_required",
)


def _text(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def validate_manifest(manifest) -> list:
    problems = []
    if not isinstance(manifest, dict):
        return ["manifest must be an object"]
    for key in _TEXT:
        if not _text(manifest.get(key)):
            problems.append(f"'{key}' must be non-empty text")
    for key in _TEXT_LISTS:
        value = manifest.get(key)
        if not isinstance(value, list) or not value or not all(_text(item) for item in value):
            problems.append(f"'{key}' must be a non-empty list of text")
    requirements = manifest.get("minimum_data_requirements")
    if not isinstance(requirements, list) or not requirements:
        problems.append("'minimum_data_requirements' must be a non-empty list")
    else:
        ids = [item.get("id") if isinstance(item, dict) else None for item in requirements]
        if not all(_text(i) for i in ids) or len(set(ids)) != len(ids):
            problems.append("each minimum data requirement needs a unique 'id'")
        if not all(isinstance(item, dict) and _text(item.get("description")) for item in requirements):
            problems.append("each minimum data requirement needs a 'description'")
    baseline = manifest.get("baseline_method")
    if not isinstance(baseline, dict) or not _text(baseline.get("name")) or not _text(baseline.get("description")):
        problems.append("'baseline_method' needs 'name' and 'description'")
    dependencies = manifest.get("required_dependencies")
    if not isinstance(dependencies, dict) or not all(
        isinstance(dependencies.get(key), list) for key in ("baseline", "advanced")
    ):
        problems.append("'required_dependencies' needs 'baseline' and 'advanced' lists")
    sequence = manifest.get("implementation_sequence")
    if not isinstance(sequence, list) or not sequence:
        problems.append("'implementation_sequence' must be a non-empty list of steps")
    else:
        for index, step in enumerate(sequence):
            if not isinstance(step, dict) or not _text(step.get("title")) or not _text(step.get("description")):
                problems.append(f"implementation_sequence[{index}] needs 'title' and 'description'")
            elif not isinstance(step.get("acceptance_criteria"), list) or not step["acceptance_criteria"]:
                problems.append(f"implementation_sequence[{index}] needs 'acceptance_criteria'")
    if not isinstance(manifest.get("related_skills"), list):
        problems.append("'related_skills' must be a list")
    status = manifest.get("status")
    if status not in STATUSES:
        problems.append(f"'status' must be one of {', '.join(STATUSES)}")
    for key in ("validations", "history"):
        if not isinstance(manifest.get(key), list):
            problems.append(f"'{key}' must be a list")
    if problems:
        return problems

    # A manifest edited by hand must not be able to claim more than its records show.
    implemented = isinstance(manifest.get("implementation"), dict)
    active = active_validations(manifest)
    if status in ("implemented_unvalidated", "validated_limited", "reusable") and not implemented:
        problems.append(f"status '{status}' requires a recorded implementation")
    if status == "validated_limited" and not active:
        problems.append("status 'validated_limited' requires at least one validation record")
    if status == "reusable" and not _spans_two_use_cases(active):
        problems.append("status 'reusable' requires validations for two use cases in two experiments")
    if status == "unavailable" and not isinstance(manifest.get("blocked"), dict):
        problems.append("status 'unavailable' requires a recorded blocker")
    return problems


def active_validations(manifest) -> list:
    return [v for v in manifest.get("validations", []) if not v.get("revoked")]


def _spans_two_use_cases(validations) -> bool:
    experiments = {v["experiment_id"] for v in validations}
    use_cases = {v["use_case"].strip().lower() for v in validations}
    return len(experiments) >= 2 and len(use_cases) >= 2


def status_view(manifest) -> dict:
    """Derive implementation status and validation status from the lifecycle status."""
    status = manifest["status"]
    implemented = isinstance(manifest.get("implementation"), dict)
    validation = {
        "validated_limited": "validated_limited",
        "reusable": "reusable",
        "rejected": "rejected",
    }.get(status, "not_validated")
    return {
        "status": status,
        "implementation_status": "implemented" if implemented else "not_implemented",
        "validation_status": validation,
        "validated_scopes": [
            {key: v[key] for key in ("use_case", "method", "experiment_id", "run_id")}
            for v in active_validations(manifest)
        ]
        if status in ("validated_limited", "reusable")
        else [],
    }


def _linked_experiment(store, manifest, experiment_id):
    if not experiment_id:
        raise TransitionError("this change needs the experiment it rests on (--experiment)")
    experiment = store.load("experiments", experiment_id)
    required = [r["capability_id"] for r in experiment["proposal"]["capability_requirements"]]
    if manifest["id"] not in required:
        raise TransitionError(f"{experiment_id} does not list '{manifest['id']}' as a required capability")
    return experiment


def _decided_run(store, manifest, run_id, outcome):
    """Return (experiment, run) if the run backs a recorded decision with this outcome."""
    if not run_id:
        raise TransitionError("this change needs the run it rests on (--run)")
    run = store.load("runs", run_id)
    experiment = _linked_experiment(store, manifest, run["experiment_id"])
    decision = experiment.get("decision")
    if not decision or decision.get("run_id") != run_id:
        raise TransitionError(
            f"{experiment['id']} has no recorded decision based on {run_id}; conclude the experiment first"
        )
    if run.get("data_kind") != "real":
        raise TransitionError(f"{run_id} used {run.get('data_kind')} data; only real data can support this")
    if decision["outcome"] != outcome:
        raise TransitionError(
            f"the recorded decision for {experiment['id']} is '{decision['outcome']}', not '{outcome}'"
        )
    return experiment, run


def _validation_record(store, manifest, *, run_id, use_case, method, by) -> dict:
    if not _text(use_case) or not _text(method):
        raise TransitionError("a validation must name the use case and the method it covers")
    experiment, run = _decided_run(store, manifest, run_id, "success")
    support = supported_outcome(experiment, run)
    if support["outcome"] != "success":
        raise TransitionError(
            f"{run_id} does not support validation: " + "; ".join(support["caveats"] or ["thresholds not met"])
        )
    if any(v["run_id"] == run_id for v in active_validations(manifest)):
        raise TransitionError(f"{run_id} is already recorded as a validation")
    return {
        "experiment_id": experiment["id"],
        "run_id": run_id,
        "use_case": use_case,
        "method": method,
        "dataset_fingerprints": [entry.get("sha256") for entry in run["input_data"]],
        "attestation": run["attestation"],
        "validated_by": by,
        "validated_at": now_iso(),
        "revoked": False,
    }


def transition(
    store,
    capability_id,
    to,
    *,
    by,
    reason,
    experiment_id=None,
    run_id=None,
    implementation=None,
    use_case=None,
    method=None,
) -> dict:
    """Move a capability to a new status, or refuse with the reason."""
    manifest = store.load_capability(capability_id)
    current = manifest["status"]
    if to not in STATUSES:
        raise TransitionError(f"'{to}' is not a status ({', '.join(STATUSES)})")
    if not _text(by) or not _text(reason):
        raise TransitionError("a status change needs who is making it (--by) and why (--reason)")

    if current == "unavailable":
        origin = manifest["blocked"]["from"]
        if to != origin:
            raise TransitionError(
                f"'{capability_id}' was blocked while '{origin}' and can only return to that status"
            )
        manifest["blocked"] = None
    elif to not in ALLOWED[current]:
        allowed = ", ".join(sorted(ALLOWED[current])) or "none"
        raise TransitionError(
            f"'{capability_id}' cannot go from '{current}' to '{to}' (allowed: {allowed})"
        )
    elif to == "unavailable":
        manifest["blocked"] = {"from": current, "reason": reason, "by": by, "at": now_iso()}
    elif to == "planned":
        experiment = _linked_experiment(store, manifest, experiment_id)
        if experiment["status"] not in ("approved", "results_recorded"):
            raise TransitionError(
                f"{experiment_id} is {experiment['status']}; a capability is planned only for an "
                "approved experiment"
            )
    elif to == "implemented_unvalidated" and current == "planned":
        if not isinstance(implementation, dict) or not all(
            _text(implementation.get(key)) for key in ("module", "code_version")
        ):
            raise TransitionError("registering an implementation needs its module and code version")
        manifest["implementation"] = {**implementation, "registered_by": by, "registered_at": now_iso()}
    elif to == "implemented_unvalidated":
        # Reopened after rejection, or validation withdrawn: nothing validated remains.
        if not isinstance(manifest.get("implementation"), dict):
            raise TransitionError(f"'{capability_id}' has no recorded implementation to return to")
        for validation in manifest["validations"]:
            validation["revoked"] = True
    elif to == "validated_limited" and current == "implemented_unvalidated":
        manifest["validations"].append(
            _validation_record(store, manifest, run_id=run_id, use_case=use_case, method=method, by=by)
        )
    elif to == "reusable":
        if not _spans_two_use_cases(active_validations(manifest)):
            raise TransitionError(
                f"'{capability_id}' is validated for one use case; 'reusable' needs validations from "
                "two experiments covering two different use cases"
            )
    elif to == "rejected":
        experiment, _ = _decided_run(store, manifest, run_id, "failure")
        experiment_id = experiment["id"]
        for validation in manifest["validations"]:
            validation["revoked"] = True
    elif to == "cataloged" and current == "rejected":
        manifest["implementation"] = None

    manifest["status"] = to
    manifest["history"].append(
        {
            "at": now_iso(),
            "from": current,
            "to": to,
            "by": by,
            "reason": reason,
            "experiment_id": experiment_id,
            "run_id": run_id,
        }
    )
    problems = validate_manifest(manifest)
    if problems:
        raise ValidationError(problems)
    return store.save_capability(manifest)


def add_validation(store, capability_id, *, run_id, use_case, method, by, reason) -> dict:
    """Record a further validated use case for a capability that is already validated."""
    manifest = store.load_capability(capability_id)
    if manifest["status"] not in ("validated_limited", "reusable"):
        raise TransitionError(
            f"'{capability_id}' is '{manifest['status']}'; use a status transition for its first validation"
        )
    if not _text(by) or not _text(reason):
        raise TransitionError("a validation needs who is recording it (--by) and why (--reason)")
    record = _validation_record(store, manifest, run_id=run_id, use_case=use_case, method=method, by=by)
    manifest["validations"].append(record)
    manifest["history"].append(
        {
            "at": record["validated_at"],
            "from": manifest["status"],
            "to": manifest["status"],
            "by": by,
            "reason": reason,
            "experiment_id": record["experiment_id"],
            "run_id": run_id,
        }
    )
    return store.save_capability(manifest)


def plan_for_experiment(store, experiment, by) -> list:
    """After approval, mark the experiment's still-cataloged capabilities as planned."""
    planned = []
    for requirement in experiment["proposal"]["capability_requirements"]:
        manifest = store.load_capability(requirement["capability_id"])
        if manifest["status"] == "cataloged":
            transition(
                store,
                manifest["id"],
                "planned",
                by=by,
                reason=f"Required by approved experiment {experiment['id']}",
                experiment_id=experiment["id"],
            )
            planned.append(manifest["id"])
    return planned
