"""Experiment-schema validation, proposal/result separation, record preservation."""

import copy

import pytest

import helpers
from rockagent import evidence, experiment as exp
from rockagent.canon import sha256_obj
from rockagent.errors import FrozenRecordError, TransitionError, ValidationError


# --- schema validation --------------------------------------------------------


def test_empty_proposal_is_a_valid_draft_with_open_decisions():
    errors, gaps = exp.validate_proposal(exp.empty_proposal())
    assert errors == []
    for expected in ("business_question is empty", "no hypotheses", "no metrics", "no success_thresholds",
                     "no failure_thresholds", "no stopping_conditions", "no execution_plan"):
        assert expected in gaps


def test_complete_proposal_has_no_errors_or_gaps():
    assert exp.validate_proposal(helpers.synthetic_proposal()) == ([], [])


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda p: p.update(results={"precision": 0.9}), "unknown proposal field 'results'"),
        (lambda p: p.pop("stopping_conditions"), "proposal field 'stopping_conditions' is missing"),
        (lambda p: p["success_thresholds"].append({"metric": "recall", "op": ">=", "value": 0.5}), "undefined metric 'recall'"),
        (lambda p: p["success_thresholds"][0].update(op="about"), "op must be one of"),
        (lambda p: p["success_thresholds"][0].update(value="high"), "value must be a number"),
        (lambda p: p["metrics"][0].update(direction="up"), "direction must be one of"),
        (lambda p: p["available_data"][0].update(provenance="trust me"), "provenance must be one of"),
        (lambda p: p["available_data"][0].update(provenance="observed"), "needs 'evidence'"),
        (lambda p: p["evaluation_set"].update(size=0), "positive whole number"),
        (lambda p: p["metrics"].append(dict(p["metrics"][0])), "metric ids must be unique"),
    ],
)
def test_structural_errors_are_reported(mutate, message):
    proposal = helpers.synthetic_proposal()
    mutate(proposal)
    errors, _ = exp.validate_proposal(proposal)
    assert any(message in error for error in errors), errors


def test_structurally_invalid_proposal_cannot_be_stored(store):
    proposal = helpers.synthetic_proposal()
    proposal["observed_results"] = [{"precision_at_5": 0.9}]
    with pytest.raises(ValidationError, match="unknown proposal field"):
        exp.new_experiment(store, title="SYNTHETIC", proposal=proposal)
    assert store.list("experiments") == []


def test_hypothesis_without_falsification_blocks_approval(store):
    draft = helpers.draft_experiment(store)
    proposal = copy.deepcopy(draft["proposal"])
    proposal["hypotheses"][0]["falsified_if"] = ""
    exp.update_proposal(store, draft["id"], proposal)
    with pytest.raises(ValidationError, match="falsify"):
        exp.approve(store, draft["id"], "Approver")


# --- proposals versus executed results ----------------------------------------


def test_new_experiment_is_a_generated_proposal_with_no_results(store):
    draft = helpers.draft_experiment(store)
    assert draft["status"] == "draft"
    assert draft["proposal_provenance"] == "generated_proposal"
    assert draft["approval"] is None
    assert draft["observed_results"] == []
    assert draft["interpretation"] is None and draft["decision"] is None


def test_results_cannot_be_recorded_against_a_draft(store):
    draft = helpers.draft_experiment(store)
    with pytest.raises(TransitionError, match="approved"):
        evidence.record_run(store, draft["id"], helpers.run_payload(), "Runner")
    assert store.list("runs") == []


def test_no_interpretation_or_decision_without_results(store):
    approved = helpers.approved_experiment(store)
    with pytest.raises(TransitionError, match="recorded results first"):
        exp.conclude(
            store,
            approved["id"],
            {"run_id": "RUN-0001", "interpretation": "looks good", "decision": {"outcome": "success", "action": "ship"}},
            "Decider",
        )


def test_approval_needs_a_named_person(store):
    draft = helpers.draft_experiment(store)
    with pytest.raises(TransitionError):
        exp.approve(store, draft["id"], "")


def test_run_payload_cannot_carry_an_interpretation(store):
    approved = helpers.approved_experiment(store)
    payload = helpers.run_payload()
    payload["interpretation"] = "the method works"
    with pytest.raises(ValidationError, match="recorded separately"):
        evidence.record_run(store, approved["id"], payload, "Runner")


def test_decision_must_cite_one_of_the_experiments_runs(store):
    first = helpers.approved_experiment(store)
    second = helpers.approved_experiment(store, title="SYNTHETIC other")
    evidence.record_run(store, first["id"], helpers.run_payload(), "Runner")
    other_run = evidence.record_run(store, second["id"], helpers.run_payload(), "Runner")
    with pytest.raises(ValidationError, match="one of this experiment's runs"):
        exp.conclude(
            store,
            first["id"],
            {"run_id": other_run["id"], "interpretation": "x", "decision": {"outcome": "success", "action": "x"}},
            "Decider",
        )


def test_threshold_outcomes():
    proposal = helpers.synthetic_proposal()

    def outcome(**metrics):
        return exp.threshold_outcome(proposal, helpers.run_payload(**metrics))["outcome"]

    assert outcome(precision=0.7, misleading=0.05) == "success"
    assert outcome(precision=0.5, misleading=0.05) == "inconclusive"
    assert outcome(precision=0.3, misleading=0.05) == "failure"
    assert outcome(precision=0.9, misleading=0.3) == "failure"
    partial = helpers.run_payload()
    partial["evaluation_records"].pop()
    assert exp.threshold_outcome(proposal, partial)["outcome"] == "inconclusive"


def test_stricter_human_judgment_needs_a_reason(store):
    approved = helpers.approved_experiment(store)
    run = evidence.record_run(store, approved["id"], helpers.run_payload(), "Runner")
    conclusion = {"run_id": run["id"], "interpretation": "x", "decision": {"outcome": "failure", "action": "x"}}
    with pytest.raises(TransitionError, match="override_reason"):
        exp.conclude(store, approved["id"], conclusion, "Decider")
    conclusion["decision"]["override_reason"] = "SYNTHETIC: reviewers found the matches unusable"
    concluded = exp.conclude(store, approved["id"], conclusion, "Decider")
    assert concluded["decision"]["outcome"] == "failure"
    assert concluded["decision"]["supported_outcome"] == "success"


# --- preservation of prior records --------------------------------------------


def test_approved_proposal_is_frozen(store):
    approved = helpers.approved_experiment(store)
    assert approved["approval"]["proposal_sha256"] == sha256_obj(approved["proposal"])
    changed = copy.deepcopy(approved["proposal"])
    changed["success_thresholds"][0]["value"] = 0.1
    with pytest.raises(FrozenRecordError):
        exp.update_proposal(store, approved["id"], changed)
    tampered = copy.deepcopy(approved)
    tampered["proposal"] = changed
    with pytest.raises(FrozenRecordError, match="frozen at approval"):
        store.update("experiments", tampered)
    assert store.load("experiments", approved["id"])["proposal"] == approved["proposal"]


def test_thresholds_cannot_be_moved_after_seeing_results(store):
    approved = helpers.approved_experiment(store)
    evidence.record_run(store, approved["id"], helpers.run_payload(precision=0.5), "Runner")
    record = store.load("experiments", approved["id"])
    record["proposal"]["success_thresholds"][0]["value"] = 0.5
    with pytest.raises(FrozenRecordError):
        store.update("experiments", record)


def test_results_history_and_decision_cannot_be_rewritten(store):
    experiment, run = helpers.concluded_experiment(store)
    for mutate in (
        lambda r: r.update(observed_results=[]),
        lambda r: r["history"].pop(0),
        lambda r: r["decision"].update(outcome="failure"),
        lambda r: r["interpretation"].update(text="different"),
        lambda r: r["approval"].update(by="Someone Else"),
    ):
        record = store.load("experiments", experiment["id"])
        mutate(record)
        with pytest.raises(FrozenRecordError):
            store.update("experiments", record)
    with pytest.raises(FrozenRecordError, match="immutable"):
        store.update("runs", {**run, "evaluation_records": []})
    assert store.load("runs", run["id"]) == run


def test_new_experiments_never_replace_old_ones(store):
    first = helpers.draft_experiment(store)
    second = helpers.draft_experiment(store, title="SYNTHETIC second")
    assert (first["id"], second["id"]) == ("EXP-0001", "EXP-0002")
    assert store.load("experiments", "EXP-0001")["title"] == first["title"]
    assert not hasattr(store, "delete")
    with pytest.raises(FileExistsError):
        open(store.registry_dir / "experiments" / "EXP-0001.json", "x")


def test_concluded_or_stopped_experiment_accepts_no_more_runs(store):
    experiment, _ = helpers.concluded_experiment(store)
    with pytest.raises(TransitionError):
        evidence.record_run(store, experiment["id"], helpers.run_payload(), "Runner")
    other = helpers.approved_experiment(store, title="SYNTHETIC stopped")
    stopped = exp.stop(store, other["id"], "SYNTHETIC: judges unavailable", "Decider")
    assert stopped["status"] == "stopped" and stopped["observed_results"] == []
    with pytest.raises(TransitionError):
        evidence.record_run(store, other["id"], helpers.run_payload(), "Runner")
