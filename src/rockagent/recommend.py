"""Research questions and the recommendation workflow.

The workflow is deliberately mechanical and explainable. It matches a question's
task types against the catalog, checks minimum data requirements, looks at each
capability's status, and says which single capability is needed now, what to do
about it, and why every other capability is deferred. Judgment about framing,
hypotheses and thresholds belongs to the research guide and the person using it;
nothing here executes an analysis, and everything it produces is a
recommendation or a generated proposal, never a result.
"""

from __future__ import annotations

from .canon import now_iso
from .capability import status_view
from .errors import ValidationError
from .experiment import empty_proposal, new_experiment, validate_proposal
from .provenance import DATA_PROVENANCE, validate_statement

REQUIREMENT_STATUSES = ("met", "unmet", "unknown")
QUESTION_FIELDS = (
    "title",
    "question",
    "decision_supported",
    "task_types",
    "statements",
    "data",
    "unavailable_data",
    "requirement_status",
    "constraints",
)


def _text(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


# --- research questions -------------------------------------------------------


def validate_question(question, store=None) -> list:
    problems = []
    for key in ("title", "question", "decision_supported"):
        if not isinstance(question.get(key), str):
            problems.append(f"'{key}' must be text")
    if not _text(question.get("title")) or not _text(question.get("question")):
        problems.append("a research question needs a title and the question itself")
    for key in ("task_types", "constraints"):
        if not isinstance(question.get(key), list) or not all(_text(i) for i in question[key]):
            problems.append(f"'{key}' must be a list of text")
    statements = question.get("statements")
    if not isinstance(statements, list):
        problems.append("'statements' must be a list")
    else:
        for statement in statements:
            problems += validate_statement(statement, store)
    data = question.get("data")
    if not isinstance(data, list):
        problems.append("'data' must be a list")
    else:
        for item in data:
            if not isinstance(item, dict) or not _text(item.get("name")) or not _text(item.get("description")):
                problems.append("each data entry needs 'name' and 'description'")
            elif item.get("provenance") not in DATA_PROVENANCE:
                problems.append(f"data '{item['name']}': provenance must be one of {', '.join(DATA_PROVENANCE)}")
            elif item["provenance"] == "observed" and not _text(item.get("evidence")):
                problems.append(f"data '{item['name']}': provenance 'observed' needs 'evidence'")
    unavailable = question.get("unavailable_data")
    if not isinstance(unavailable, list) or not all(
        isinstance(i, dict) and _text(i.get("name")) and _text(i.get("impact")) for i in unavailable
    ):
        problems.append("'unavailable_data' must be a list of objects with 'name' and 'impact'")
    statuses = question.get("requirement_status")
    if not isinstance(statuses, dict):
        problems.append("'requirement_status' must be an object")
    else:
        for key, value in statuses.items():
            if not isinstance(value, dict) or value.get("status") not in REQUIREMENT_STATUSES:
                problems.append(f"requirement_status '{key}': status must be one of {', '.join(REQUIREMENT_STATUSES)}")
            elif value["status"] == "met" and value.get("provenance") not in DATA_PROVENANCE:
                problems.append(
                    f"requirement_status '{key}': a met requirement must say whether that is "
                    + ", ".join(DATA_PROVENANCE)
                )
            elif value.get("provenance") == "observed" and not _text(value.get("note")):
                problems.append(f"requirement_status '{key}': 'observed' needs a note saying how it was inspected")
    return problems


def start_question(store, *, title, question, decision_supported="", task_types=(), by="unspecified") -> dict:
    record = {
        "title": title,
        "question": question,
        "decision_supported": decision_supported,
        "task_types": list(task_types),
        "statements": [],
        "data": [],
        "unavailable_data": [],
        "requirement_status": {},
        "constraints": [],
        "history": [{"at": now_iso(), "action": "created", "by": by}],
    }
    problems = validate_question(record, store)
    if problems:
        raise ValidationError(problems)
    return store.create("questions", record)


def update_question(store, question_id, changes, by="unspecified") -> dict:
    """Replace whole fields of a question. ``requirement_status`` entries are merged."""
    record = store.load("questions", question_id)
    unknown = [key for key in changes if key not in QUESTION_FIELDS]
    if unknown:
        raise ValidationError([f"unknown question field '{key}'" for key in unknown])
    for key, value in changes.items():
        if key == "requirement_status" and isinstance(value, dict):
            record[key] = {**record[key], **value}
        else:
            record[key] = value
    problems = validate_question(record, store)
    if problems:
        raise ValidationError(problems)
    record["history"].append({"at": now_iso(), "action": "updated", "by": by, "fields": sorted(changes)})
    return store.update("questions", record)


# --- readiness and matching ---------------------------------------------------


def known_task_types(capabilities) -> dict:
    known = {}
    for capability in capabilities:
        for task_type in capability["task_types"]:
            known.setdefault(task_type, []).append(capability["id"])
    return known


def readiness(question, capability) -> dict:
    """Compare what is known about the data with a capability's minimum requirements.

    blocked     at least one requirement is known to be unmet;
    unknown     at least one requirement has not been assessed;
    unverified  all are said to be met, but not all were inspected;
    ready       all are met and were inspected.
    """
    items = []
    for requirement in capability["minimum_data_requirements"]:
        recorded = question["requirement_status"].get(f"{capability['id']}.{requirement['id']}", {})
        items.append(
            {
                "id": requirement["id"],
                "description": requirement["description"],
                "status": recorded.get("status", "unknown"),
                "provenance": recorded.get("provenance"),
                "note": recorded.get("note"),
            }
        )
    statuses = {item["status"] for item in items}
    if "unmet" in statuses:
        state = "blocked"
    elif "unknown" in statuses:
        state = "unknown"
    elif all(item["provenance"] == "observed" for item in items):
        state = "ready"
    else:
        state = "unverified"
    return {"capability_id": capability["id"], "state": state, "requirements": items}


def clarifying_questions(question, capability=None) -> list:
    """Only what is needed to proceed: framing gaps and unassessed minimum data."""
    asks = []
    if not _text(question["decision_supported"]):
        asks.append("What decision will this analysis support, and who makes it?")
    if not question["task_types"]:
        asks.append("What kind of analysis is this? Set at least one task type (see 'capability list').")
    if capability is not None:
        for item in readiness(question, capability)["requirements"]:
            if item["status"] == "unknown":
                asks.append(
                    f"Is this available, and has anyone inspected it? {item['description']} "
                    f"[{capability['id']}.{item['id']}]"
                )
    return asks


_ACTIONS = {
    "cataloged": "Not implemented. Propose the experiment; once you approve it, build only the "
    "baseline step below. Nothing should be built before approval.",
    "planned": "Selected for an approved experiment but not built. Implement the next step of its "
    "implementation sequence to the acceptance criteria below.",
    "implemented_unvalidated": "Code exists but has never passed a real-data evaluation. Do not build "
    "more; run the approved evaluation and record the run.",
    "validated_limited": "Validated for the scopes listed. Check whether this question falls inside "
    "one of them; if not, this is a new use case and needs its own experiment.",
    "reusable": "Validated across more than one use case. Reuse it, but still evaluate the baseline "
    "on this dataset before relying on it.",
    "rejected": "Tested and found unsuitable. Do not use it; see its history for the evidence and "
    "choose another approach.",
    "unavailable": "Blocked. Resolve the blocker before planning work that depends on it.",
}


def recommend(store, question, capability_id=None) -> dict:
    """Recommend the capability needed now and explain why the others are deferred."""
    capabilities = store.list_capabilities()
    known = known_task_types(capabilities)
    wanted = set(question["task_types"])
    unknown_types = sorted(wanted - set(known))

    def matches(capability):
        return sorted(wanted & set(capability["task_types"]))

    def rank(capability):
        state = readiness(question, capability)["state"]
        return (
            capability["status"] in ("rejected", "unavailable"),
            state == "blocked",
            -len(matches(capability)),
            len(capability["required_dependencies"]["baseline"]),
            capability["id"],
        )

    candidates = sorted((c for c in capabilities if matches(c)), key=rank)
    if capability_id is not None:
        chosen = store.load_capability(capability_id)
        selection = "chosen explicitly"
    elif candidates:
        chosen = candidates[0]
        selection = "best match in the catalog"
    else:
        chosen, selection = None, None

    primary = None
    if chosen is not None:
        view = status_view(chosen)
        ready = readiness(question, chosen)
        unbuilt = view["status"] in ("cataloged", "planned")
        next_step = chosen["implementation_sequence"][0] if unbuilt else None
        blocker = (chosen.get("blocked") or {}).get("reason")
        why = [
            f"It handles the question's task type(s): {', '.join(matches(chosen)) or 'none (chosen explicitly)'}.",
            f"Its baseline, {chosen['baseline_method']['name']}, is the simplest credible method for "
            "this kind of question; advanced methods stay dormant until the baseline has been evaluated.",
            f"Catalog status is '{view['status']}'. " + _ACTIONS[view["status"]] + (f" Blocker: {blocker}" if blocker else ""),
            f"Data readiness is '{ready['state']}'.",
        ]
        primary = {
            "capability_id": chosen["id"],
            "name": chosen["name"],
            "selection": selection,
            **view,
            "baseline_method": chosen["baseline_method"],
            "readiness": ready,
            "action": _ACTIONS[view["status"]],
            "why_now": why,
            "next_step": next_step,
            "evidence_required_before_activation": chosen["activation_evidence_required"],
        }

    deferred = []
    for capability in capabilities:
        if chosen is not None and capability["id"] == chosen["id"]:
            continue
        overlap = matches(capability)
        if overlap:
            reason = (
                f"Also handles {', '.join(overlap)}, but one capability is enough to establish a "
                f"baseline and '{chosen['id']}' was {selection}. Revisit only if the baseline "
                "experiment shows a specific need."
            )
        else:
            reason = (
                "No overlap with this question's task types; nothing about this question calls for it."
            )
        if capability["status"] in ("rejected", "unavailable"):
            reason += f" It is also {capability['status']}."
        deferred.append({"capability_id": capability["id"], "status": capability["status"], "reason": reason})

    notes = []
    if unknown_types:
        notes.append(
            "No cataloged capability handles: " + ", ".join(unknown_types) + ". Catalog a capability "
            "(manifest only) before proposing work on it."
        )
    if chosen is None:
        notes.append(
            "No capability matches this question. Either reframe the question or add a manifest to the "
            "catalog; do not implement anything yet."
        )
    return {
        "kind": "recommendation",
        "question_id": question["id"],
        "generated_at": now_iso(),
        "task_types": sorted(wanted),
        "primary": primary,
        "deferred": deferred,
        "clarifying_questions": clarifying_questions(question, chosen),
        "notes": notes,
    }


# --- experiment proposal and next-build specification -------------------------


def propose_experiment(store, question, capability_id=None, by="unspecified") -> dict:
    """Create a draft experiment from a question and the recommended capability.

    The draft is a starting skeleton. Hypotheses, the evaluation set, metric
    definitions, thresholds and stopping conditions are left open on purpose:
    they are design decisions, and ``experiment validate`` lists each one that
    is still missing.
    """
    primary = recommend(store, question, capability_id)["primary"]
    if primary is None:
        raise ValidationError(
            "no capability in the catalog matches this question; set task types or name a capability"
        )
    capability = store.load_capability(primary["capability_id"])
    proposal = empty_proposal()
    proposal.update(
        business_question=question["question"],
        decision_supported=question["decision_supported"],
        available_data=[dict(item) for item in question["data"]],
        unavailable_data=[dict(item) for item in question["unavailable_data"]],
        assumptions=[s["text"] for s in question["statements"] if s["kind"] == "assumption"],
        baseline={
            "capability_id": capability["id"],
            "method": capability["baseline_method"]["name"],
            "description": capability["baseline_method"]["description"],
        },
        candidate_methods=[
            {
                "capability_id": capability["id"],
                "method": method,
                "rationale": "Cataloged advanced method. Deferred until the baseline has been evaluated.",
                "disposition": "deferred",
            }
            for method in capability["advanced_methods"]
        ],
        capability_requirements=[
            {
                "capability_id": capability["id"],
                "reason": f"Provides the baseline method ({capability['baseline_method']['name']}).",
            }
        ],
    )
    return new_experiment(
        store,
        title=question["title"],
        proposal=proposal,
        question_id=question["id"],
        generated_by=by,
    )


_GENERAL_CRITERIA = [
    "Source data is opened read-only and is never modified, moved or copied into the repository.",
    "Given the same configuration and the same input data, the output is identical.",
    "Each execution emits a run-record JSON that 'rockagent run record' accepts with "
    "evidence_status 'complete': configuration, input fingerprints, code commit, dependency "
    "versions, command, logs, artifacts and evaluation records.",
    "Automated tests use synthetic fixtures only, each labelled synthetic, and assert that a run on "
    "them is recorded with data_kind 'synthetic'.",
    "Only the baseline method is implemented. No interface, option or dependency is added for a "
    "deferred method.",
    "After the build the capability is 'implemented_unvalidated'. Nothing in code, documentation or "
    "output may describe it as validated.",
]


def next_build(store, experiment_id, by="unspecified") -> dict:
    """Generate the specification for what should be built next for an experiment."""
    experiment = store.load("experiments", experiment_id)
    proposal = experiment["proposal"]
    errors, gaps = validate_proposal(proposal)
    approved = experiment["status"] != "draft"
    items = []
    for requirement in proposal["capability_requirements"]:
        capability = store.load_capability(requirement["capability_id"])
        view = status_view(capability)
        # Version 1 tracks status per capability, so the only step it can ask for is the
        # first (baseline) one. Later steps each need their own approved experiment.
        step = capability["implementation_sequence"][0]
        build_needed = view["status"] in ("cataloged", "planned")
        if view["status"] in ("rejected", "unavailable"):
            instruction = _ACTIONS[view["status"]]
        elif not build_needed:
            instruction = "Nothing to build. " + _ACTIONS[view["status"]]
        elif not approved:
            instruction = (
                "Build nothing yet. This specification takes effect when the experiment is approved."
            )
        else:
            instruction = "Build this step, and only this step."
        spec = requirement.get("build_spec", {})
        items.append(
            {
                "capability_id": capability["id"],
                "capability_name": capability["name"],
                **view,
                "build_needed": build_needed,
                "instruction": instruction,
                "reason_needed": requirement["reason"],
                "step": step if build_needed else None,
                "method": proposal["baseline"]["method"]
                if proposal["baseline"]["capability_id"] == capability["id"]
                else None,
                "dependencies": capability["required_dependencies"]["baseline"],
                "security_and_approval": capability["security_and_approval"],
                "build_spec": spec,
                "acceptance_criteria": (step["acceptance_criteria"] if build_needed else [])
                + spec.get("acceptance_criteria", [])
                + (_GENERAL_CRITERIA if build_needed else []),
                "status_after_build": "implemented_unvalidated" if build_needed else view["status"],
            }
        )
    required = {item["capability_id"] for item in items}
    deferred_methods = [m for m in proposal["candidate_methods"] if m["disposition"] != "baseline"]
    deferred_capabilities = [
        {
            "capability_id": capability["id"],
            "status": capability["status"],
            "reason": "Not required by this experiment.",
        }
        for capability in store.list_capabilities()
        if capability["id"] not in required
    ]
    record = store.create(
        "next_builds",
        {
            "kind": "generated_proposal",
            "experiment_id": experiment_id,
            "experiment_title": experiment["title"],
            "experiment_status": experiment["status"],
            "generated_at": now_iso(),
            "generated_by": by,
            "effective": approved,
            "open_proposal_items": errors + gaps,
            "data_inputs": proposal["available_data"],
            "metrics": proposal["metrics"],
            "success_thresholds": proposal["success_thresholds"],
            "failure_thresholds": proposal["failure_thresholds"],
            "items": items,
            "deferred_methods": deferred_methods,
            "deferred_capabilities": deferred_capabilities,
        },
    )
    experiment["recommended_next_build"] = record["id"]
    experiment["history"].append(
        {"at": record["generated_at"], "action": "next_build_generated", "by": by, "next_build_id": record["id"]}
    )
    store.update("experiments", experiment)
    return record
