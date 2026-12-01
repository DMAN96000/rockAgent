"""Builders for structural tests.

EVERYTHING HERE IS SYNTHETIC. No value below describes a real dataset, a real
run or a real result. Where a payload declares ``"synthetic": False`` it does so
only to exercise the code path that handles real data.
"""

from rockagent import capability as cap
from rockagent import evidence, experiment as exp, recommend as rec

SYNTHETIC_SHA = "0" * 64


def synthetic_proposal(capability_id="information_retrieval"):
    proposal = exp.empty_proposal()
    proposal.update(
        business_question="SYNTHETIC: does the baseline rank relevant items first?",
        decision_supported="SYNTHETIC: whether to keep the baseline",
        available_data=[
            {
                "name": "synthetic_corpus",
                "description": "SYNTHETIC fixture corpus",
                "fields": ["doc_id", "text"],
                "provenance": "user_claimed",
            }
        ],
        hypotheses=[{"id": "H1", "statement": "SYNTHETIC hypothesis", "falsified_if": "precision < 0.4"}],
        baseline={"capability_id": capability_id, "method": "baseline", "description": "SYNTHETIC baseline"},
        evaluation_set={
            "description": "SYNTHETIC evaluation set",
            "size": 30,
            "construction": "SYNTHETIC",
            "requires_human_judgments": True,
            "judgment_protocol": "SYNTHETIC protocol",
        },
        metrics=[
            {"id": "precision_at_5", "name": "Precision@5", "definition": "SYNTHETIC", "direction": "higher_is_better"},
            {"id": "misleading_rate", "name": "Misleading rate", "definition": "SYNTHETIC", "direction": "lower_is_better"},
        ],
        success_thresholds=[
            {"metric": "precision_at_5", "op": ">=", "value": 0.6},
            {"metric": "misleading_rate", "op": "<=", "value": 0.1},
        ],
        failure_thresholds=[
            {"metric": "precision_at_5", "op": "<", "value": 0.4},
            {"metric": "misleading_rate", "op": ">", "value": 0.2},
        ],
        stopping_conditions=["SYNTHETIC stopping condition"],
        capability_requirements=[{"capability_id": capability_id, "reason": "SYNTHETIC reason"}],
        execution_plan=["SYNTHETIC step"],
    )
    return proposal


def question(store, capability_id="information_retrieval", status="met", title="SYNTHETIC question"):
    """A question whose minimum data requirements for one capability all have ``status``."""
    manifest = store.load_capability(capability_id)
    record = rec.start_question(
        store,
        title=title,
        question="SYNTHETIC: which historical items resemble a new one?",
        decision_supported="SYNTHETIC decision",
        task_types=manifest["task_types"][:1],
    )
    if status is None:
        return record
    entry = {"status": status}
    if status == "met":
        entry["provenance"] = "user_claimed"
    statuses = {f"{capability_id}.{r['id']}": dict(entry) for r in manifest["minimum_data_requirements"]}
    return rec.update_question(store, record["id"], {"requirement_status": statuses})


def draft_experiment(store, capability_id="information_retrieval", status="met", title="SYNTHETIC experiment"):
    q = question(store, capability_id, status, title)
    return exp.new_experiment(store, title=title, proposal=synthetic_proposal(capability_id), question_id=q["id"])


def approved_experiment(store, capability_id="information_retrieval", title="SYNTHETIC experiment"):
    draft = draft_experiment(store, capability_id, "met", title)
    approved = exp.approve(store, draft["id"], "Test Approver")
    cap.plan_for_experiment(store, approved, "Test Approver")
    return approved


def run_payload(precision=0.7, misleading=0.05, synthetic=False):
    """A SYNTHETIC run payload with every evidence item present."""
    return {
        "config": {"top_k": 5, "method": "baseline"},
        "input_data": [{"name": "synthetic_corpus", "sha256": SYNTHETIC_SHA, "synthetic": synthetic}],
        "code_version": {"commit": "abc1234", "dirty": False},
        "environment": {"python": "3.13", "dependencies": {}},
        "command": "python -m synthetic.baseline --config config.json",
        "logs": [{"path": "run.log", "sha256": SYNTHETIC_SHA}],
        "artifacts": [{"path": "results.csv", "sha256": SYNTHETIC_SHA}],
        "evaluation_records": [
            {"metric": "precision_at_5", "value": precision},
            {"metric": "misleading_rate", "value": misleading},
        ],
        "human_judgments": [{"path": "judgments.csv", "sha256": SYNTHETIC_SHA, "judges": 2}],
    }


def register_implementation(store, experiment, capability_id="information_retrieval"):
    return cap.transition(
        store,
        capability_id,
        "implemented_unvalidated",
        by="Test Builder",
        reason="SYNTHETIC: baseline built",
        experiment_id=experiment["id"],
        implementation={"module": "synthetic/baseline.py", "code_version": "abc1234"},
    )


def concluded_experiment(store, outcome="success", capability_id="information_retrieval", title="SYNTHETIC experiment", **metrics):
    """Approve, build, run and conclude one experiment. Returns (experiment, run)."""
    experiment = approved_experiment(store, capability_id, title)
    if store.load_capability(capability_id)["status"] == "planned":
        register_implementation(store, experiment, capability_id)
    if outcome == "failure":
        metrics.setdefault("precision", 0.2)
    run = evidence.record_run(store, experiment["id"], run_payload(**metrics), "Test Runner")
    experiment = exp.conclude(
        store,
        experiment["id"],
        {
            "run_id": run["id"],
            "interpretation": "SYNTHETIC interpretation",
            "limitations": ["SYNTHETIC limitation"],
            "decision": {"outcome": outcome, "action": "SYNTHETIC action"},
        },
        "Test Decider",
    )
    return experiment, run
