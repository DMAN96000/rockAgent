"""Capability-status transitions, and prevention of false validation claims."""

import json

import pytest

import helpers
from rockagent import capability as cap
from rockagent import evidence, experiment as exp
from rockagent.errors import TransitionError

CAP = "information_retrieval"


def move(store, to, **kwargs):
    kwargs.setdefault("by", "Tester")
    kwargs.setdefault("reason", "SYNTHETIC test")
    return cap.transition(store, CAP, to, **kwargs)


def test_real_catalog_is_valid_and_dormant(store):
    manifests = store.list_capabilities()
    assert len(manifests) == 10
    for manifest in manifests:
        assert cap.validate_manifest(manifest) == []
        assert manifest["status"] == "cataloged"
        view = cap.status_view(manifest)
        assert view["implementation_status"] == "not_implemented"
        assert view["validation_status"] == "not_validated"


@pytest.mark.parametrize("target", ["implemented_unvalidated", "validated_limited", "reusable", "rejected"])
def test_cataloged_cannot_skip_ahead(store, target):
    with pytest.raises(TransitionError):
        move(store, target)
    assert store.load_capability(CAP)["status"] == "cataloged"


def test_every_change_needs_who_and_why(store):
    with pytest.raises(TransitionError):
        move(store, "unavailable", by="")
    with pytest.raises(TransitionError):
        move(store, "unavailable", reason=" ")


def test_planned_requires_an_approved_experiment_that_needs_it(store):
    with pytest.raises(TransitionError):
        move(store, "planned")
    draft = helpers.draft_experiment(store)
    with pytest.raises(TransitionError, match="approved"):
        move(store, "planned", experiment_id=draft["id"])
    other = helpers.approved_experiment(store, "statistical_analysis")
    with pytest.raises(TransitionError, match="does not list"):
        move(store, "planned", experiment_id=other["id"])


def test_approval_marks_required_capability_planned(store):
    helpers.approved_experiment(store)
    manifest = store.load_capability(CAP)
    assert manifest["status"] == "planned"
    assert manifest["history"][-1]["from"] == "cataloged"
    assert store.load_capability("statistical_analysis")["status"] == "cataloged"


def test_registering_code_needs_a_code_reference_and_validates_nothing(store):
    experiment = helpers.approved_experiment(store)
    with pytest.raises(TransitionError, match="module"):
        move(store, "implemented_unvalidated")
    helpers.register_implementation(store, experiment)
    view = cap.status_view(store.load_capability(CAP))
    assert view["implementation_status"] == "implemented"
    assert view["validation_status"] == "not_validated"
    assert view["validated_scopes"] == []


def test_code_alone_cannot_be_marked_validated(store):
    experiment = helpers.approved_experiment(store)
    helpers.register_implementation(store, experiment)
    with pytest.raises(TransitionError, match="run"):
        move(store, "validated_limited", use_case="rules", method="baseline")
    assert store.load_capability(CAP)["status"] == "implemented_unvalidated"


def test_validation_needs_a_concluded_success(store):
    experiment = helpers.approved_experiment(store)
    helpers.register_implementation(store, experiment)
    run = evidence.record_run(store, experiment["id"], helpers.run_payload(), "Runner")
    with pytest.raises(TransitionError, match="no recorded decision"):
        move(store, "validated_limited", run_id=run["id"], use_case="rules", method="baseline")


def test_synthetic_run_cannot_validate(store):
    experiment = helpers.approved_experiment(store)
    helpers.register_implementation(store, experiment)
    run = evidence.record_run(store, experiment["id"], helpers.run_payload(synthetic=True), "Runner")
    assert run["data_kind"] == "synthetic"
    conclusion = {
        "run_id": run["id"],
        "interpretation": "SYNTHETIC",
        "limitations": [],
        "decision": {"outcome": "success", "action": "SYNTHETIC"},
    }
    with pytest.raises(TransitionError, match="not real data"):
        exp.conclude(store, experiment["id"], conclusion, "Decider")
    conclusion["decision"]["outcome"] = "inconclusive"
    exp.conclude(store, experiment["id"], conclusion, "Decider")
    with pytest.raises(TransitionError):
        move(store, "validated_limited", run_id=run["id"], use_case="rules", method="baseline")
    assert store.load_capability(CAP)["status"] == "implemented_unvalidated"


def test_incomplete_evidence_cannot_support_success(store):
    experiment = helpers.approved_experiment(store)
    helpers.register_implementation(store, experiment)
    payload = helpers.run_payload()
    del payload["code_version"], payload["logs"]
    run = evidence.record_run(store, experiment["id"], payload, "Runner")
    assert run["evidence_status"] == "incomplete"
    assert exp.supported_outcome(store.load("experiments", experiment["id"]), run)["outcome"] == "inconclusive"
    with pytest.raises(TransitionError, match="evidence is incomplete"):
        exp.conclude(
            store,
            experiment["id"],
            {"run_id": run["id"], "interpretation": "x", "decision": {"outcome": "success", "action": "x"}},
            "Decider",
        )


def test_metrics_below_threshold_cannot_be_called_success(store):
    experiment = helpers.approved_experiment(store)
    helpers.register_implementation(store, experiment)
    run = evidence.record_run(store, experiment["id"], helpers.run_payload(precision=0.5), "Runner")
    with pytest.raises(TransitionError, match="not supported"):
        exp.conclude(
            store,
            experiment["id"],
            {"run_id": run["id"], "interpretation": "x", "decision": {"outcome": "success", "action": "x"}},
            "Decider",
        )


def test_full_path_to_validated_limited_records_scope(store):
    experiment, run = helpers.concluded_experiment(store)
    manifest = move(store, "validated_limited", run_id=run["id"], use_case="rule similarity", method="baseline")
    assert manifest["status"] == "validated_limited"
    scope = cap.status_view(manifest)["validated_scopes"]
    assert scope == [
        {"use_case": "rule similarity", "method": "baseline", "experiment_id": experiment["id"], "run_id": run["id"]}
    ]
    assert manifest["validations"][0]["dataset_fingerprints"] == [helpers.SYNTHETIC_SHA]


def test_reusable_needs_a_second_use_case(store):
    _, run = helpers.concluded_experiment(store)
    move(store, "validated_limited", run_id=run["id"], use_case="rule similarity", method="baseline")
    with pytest.raises(TransitionError, match="two experiments"):
        move(store, "reusable")
    with pytest.raises(TransitionError, match="already recorded"):
        cap.add_validation(store, CAP, run_id=run["id"], use_case="other", method="baseline", by="T", reason="r")

    _, second = helpers.concluded_experiment(store, title="SYNTHETIC second use case")
    cap.add_validation(store, CAP, run_id=second["id"], use_case="rule similarity", method="baseline", by="T", reason="r")
    with pytest.raises(TransitionError):  # two experiments, still one use case
        move(store, "reusable")

    _, third = helpers.concluded_experiment(store, title="SYNTHETIC third")
    cap.add_validation(store, CAP, run_id=third["id"], use_case="policy search", method="baseline", by="T", reason="r")
    assert move(store, "reusable")["status"] == "reusable"


def test_rejection_needs_a_concluded_failure_and_can_be_reopened(store):
    _, run = helpers.concluded_experiment(store, outcome="failure")
    with pytest.raises(TransitionError):
        move(store, "validated_limited", run_id=run["id"], use_case="u", method="m")
    assert move(store, "rejected", run_id=run["id"])["status"] == "rejected"
    with pytest.raises(TransitionError):
        move(store, "validated_limited", run_id=run["id"], use_case="u", method="m")
    assert move(store, "implemented_unvalidated")["status"] == "implemented_unvalidated"


def test_success_run_cannot_reject(store):
    _, run = helpers.concluded_experiment(store)
    with pytest.raises(TransitionError, match="not 'failure'"):
        move(store, "rejected", run_id=run["id"])


def test_withdrawing_validation_revokes_it(store):
    _, run = helpers.concluded_experiment(store)
    move(store, "validated_limited", run_id=run["id"], use_case="u", method="m")
    manifest = move(store, "implemented_unvalidated", reason="SYNTHETIC: judgments found to be flawed")
    assert cap.active_validations(manifest) == []
    assert cap.status_view(manifest)["validation_status"] == "not_validated"


def test_unavailable_returns_only_to_where_it_was(store):
    manifest = move(store, "unavailable", reason="SYNTHETIC: data access not approved")
    assert manifest["blocked"]["from"] == "cataloged"
    with pytest.raises(TransitionError, match="can only return"):
        move(store, "planned")
    manifest = move(store, "cataloged", reason="SYNTHETIC: access approved")
    assert manifest["blocked"] is None
    assert [h["to"] for h in manifest["history"]] == ["unavailable", "cataloged"]


def test_hand_edited_manifest_cannot_claim_validation(store):
    path = store.catalog_dir / f"{CAP}.json"
    manifest = json.loads(path.read_text())
    manifest["status"] = "validated_limited"
    problems = cap.validate_manifest(manifest)
    assert any("requires a recorded implementation" in p for p in problems)
    assert any("requires at least one validation record" in p for p in problems)
