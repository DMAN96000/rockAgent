"""Recommendation workflow: next-build output, unavailable data, unimplemented capability."""

import pytest

import helpers
from rockagent import capability as cap
from rockagent import evidence, experiment as exp, recommend as rec
from rockagent.errors import ValidationError

CAP = "information_retrieval"


# --- questions and clarifying questions ---------------------------------------


def test_statements_keep_their_kind_and_results_need_a_run(store):
    q = helpers.question(store)
    good = [
        {"kind": "user_claim", "text": "SYNTHETIC: the corpus has 4,000 rules"},
        {"kind": "assumption", "text": "SYNTHETIC: rule text is in English"},
        {"kind": "observed_fact", "text": "SYNTHETIC: file has 3 columns", "source": "head -1 file.csv"},
    ]
    assert rec.update_question(store, q["id"], {"statements": good})["statements"] == good
    with pytest.raises(ValidationError, match="needs a 'source'"):
        rec.update_question(store, q["id"], {"statements": [{"kind": "observed_fact", "text": "x"}]})
    with pytest.raises(ValidationError, match="run_id"):
        rec.update_question(store, q["id"], {"statements": [{"kind": "executed_result", "text": "P@5 was 0.8"}]})
    with pytest.raises(ValidationError, match="not a recorded run"):
        rec.update_question(
            store, q["id"], {"statements": [{"kind": "executed_result", "text": "P@5 was 0.8", "run_id": "RUN-0009"}]}
        )
    with pytest.raises(ValidationError, match="is not one of"):
        rec.update_question(store, q["id"], {"statements": [{"kind": "fact", "text": "x"}]})


def test_only_necessary_clarifying_questions_are_asked(store):
    bare = rec.start_question(store, title="SYNTHETIC", question="SYNTHETIC?")
    asks = rec.recommend(store, bare)["clarifying_questions"]
    assert len(asks) == 2  # the decision and the task type; nothing about data yet
    assert rec.recommend(store, bare)["primary"] is None

    unknown = helpers.question(store, status=None)
    asks = rec.recommend(store, unknown)["clarifying_questions"]
    required = store.load_capability(CAP)["minimum_data_requirements"]
    assert len(asks) == len(required)
    assert all(f"[{CAP}." in ask for ask in asks)

    assert rec.recommend(store, helpers.question(store))["clarifying_questions"] == []


def test_readiness_states(store):
    manifest = store.load_capability(CAP)
    assert rec.readiness(helpers.question(store, status=None), manifest)["state"] == "unknown"
    assert rec.readiness(helpers.question(store, status="unmet"), manifest)["state"] == "blocked"
    claimed = helpers.question(store)
    assert rec.readiness(claimed, manifest)["state"] == "unverified"
    observed = {
        f"{CAP}.{r['id']}": {"status": "met", "provenance": "observed", "note": "SYNTHETIC: inspected"}
        for r in manifest["minimum_data_requirements"]
    }
    inspected = rec.update_question(store, claimed["id"], {"requirement_status": observed})
    assert rec.readiness(inspected, manifest)["state"] == "ready"
    with pytest.raises(ValidationError, match="must say whether"):
        rec.update_question(store, claimed["id"], {"requirement_status": {f"{CAP}.query_set": {"status": "met"}}})


# --- recommendation -----------------------------------------------------------


def test_recommendation_names_one_capability_and_defers_the_rest(store):
    result = rec.recommend(store, helpers.question(store))
    primary = result["primary"]
    assert result["kind"] == "recommendation"
    assert primary["capability_id"] == CAP
    assert primary["status"] == "cataloged" and primary["implementation_status"] == "not_implemented"
    assert primary["next_step"]["title"] == "Baseline retrieval and scoring"
    assert len(primary["why_now"]) == 4
    deferred = {item["capability_id"]: item for item in result["deferred"]}
    assert len(deferred) == 9 and CAP not in deferred
    assert all(item["reason"] for item in deferred.values())


def test_unknown_task_type_recommends_cataloging_not_building(store):
    q = rec.start_question(store, title="SYNTHETIC", question="SYNTHETIC?", decision_supported="d", task_types=["causal_inference"])
    result = rec.recommend(store, q)
    assert result["primary"] is None
    assert any("causal_inference" in note and "manifest only" in note for note in result["notes"])
    with pytest.raises(ValidationError, match="no capability in the catalog"):
        rec.propose_experiment(store, q)


# --- handling an unimplemented capability -------------------------------------


def test_unimplemented_capability_yields_a_build_step_not_a_result(store):
    q = helpers.question(store)
    result = rec.recommend(store, q)
    assert "Not implemented" in result["primary"]["action"]
    assert "Nothing should be built before approval" in result["primary"]["action"]
    draft = rec.propose_experiment(store, q)
    assert draft["status"] == "draft" and draft["observed_results"] == []
    assert draft["proposal"]["baseline"]["capability_id"] == CAP
    assert all(m["disposition"] == "deferred" for m in draft["proposal"]["candidate_methods"])
    _, gaps = exp.validate_proposal(draft["proposal"])
    assert "no hypotheses" in gaps and "no success_thresholds" in gaps  # design decisions are left open
    assert store.load_capability(CAP)["status"] == "cataloged"  # proposing changes nothing in the catalog


def test_results_for_an_unbuilt_capability_never_validate_it(store):
    approved = helpers.approved_experiment(store)
    assert store.load_capability(CAP)["status"] == "planned"
    run = evidence.record_run(store, approved["id"], helpers.run_payload(), "Runner")
    exp.conclude(
        store,
        approved["id"],
        {"run_id": run["id"], "interpretation": "x", "decision": {"outcome": "success", "action": "x"}},
        "Decider",
    )
    with pytest.raises(Exception, match="cannot go from 'planned' to 'validated_limited'"):
        cap.transition(store, CAP, "validated_limited", by="T", reason="r", run_id=run["id"], use_case="u", method="m")


@pytest.mark.parametrize(
    "status, phrase",
    [("implemented_unvalidated", "never passed a real-data evaluation"), ("validated_limited", "Validated for the scopes listed")],
)
def test_action_follows_capability_status(store, status, phrase):
    experiment, run = helpers.concluded_experiment(store)
    if status == "validated_limited":
        cap.transition(store, CAP, status, by="T", reason="r", run_id=run["id"], use_case="rule similarity", method="baseline")
    primary = rec.recommend(store, helpers.question(store))["primary"]
    assert primary["status"] == status
    assert phrase in primary["action"]
    assert primary["next_step"] is None
    if status == "validated_limited":
        assert primary["validated_scopes"][0]["use_case"] == "rule similarity"


# --- handling unavailable data ------------------------------------------------


def test_unmet_data_requirement_blocks_approval(store):
    draft = helpers.draft_experiment(store, status="unmet")
    blockers, _ = exp.approval_blockers(store, draft)
    assert len(blockers) == 3 and all("is not met" in b for b in blockers)
    with pytest.raises(ValidationError, match="minimum data requirement is not met"):
        exp.approve(store, draft["id"], "Approver")
    assert store.load("experiments", draft["id"])["status"] == "draft"
    assert store.load_capability(CAP)["status"] == "cataloged"


def test_unassessed_data_blocks_approval_and_claimed_data_warns(store):
    unknown = helpers.draft_experiment(store, status=None)
    blockers, _ = exp.approval_blockers(store, unknown)
    assert all("has not been assessed" in b for b in blockers) and blockers
    claimed = helpers.draft_experiment(store, status="met")
    blockers, warnings = exp.approval_blockers(store, claimed)
    assert blockers == []
    assert any("user_claimed, not inspected" in w for w in warnings)


def test_unavailable_data_is_carried_into_the_proposal(store):
    q = helpers.question(store)
    q = rec.update_question(
        store, q["id"], {"unavailable_data": [{"name": "supersession links", "impact": "SYNTHETIC: cannot filter superseded rules"}]}
    )
    draft = rec.propose_experiment(store, q)
    assert draft["proposal"]["unavailable_data"] == q["unavailable_data"]


def test_unavailable_or_rejected_capability_blocks_approval(store):
    draft = helpers.draft_experiment(store)
    cap.transition(store, CAP, "unavailable", by="T", reason="SYNTHETIC: scikit-learn not approved")
    blockers, _ = exp.approval_blockers(store, draft)
    assert any("unavailable: SYNTHETIC: scikit-learn not approved" in b for b in blockers)
    result = rec.recommend(store, store.load("questions", draft["question_id"]))
    assert "Blocked" in result["primary"]["action"]
    assert any("scikit-learn not approved" in line for line in result["primary"]["why_now"])


# --- next-build specification -------------------------------------------------


def test_next_build_for_a_draft_is_not_in_effect(store):
    draft = helpers.draft_experiment(store)
    spec = rec.next_build(store, draft["id"])
    assert spec["id"] == "NB-0001" and spec["kind"] == "generated_proposal"
    assert spec["effective"] is False
    item = spec["items"][0]
    assert item["capability_id"] == CAP and item["build_needed"] is True
    assert item["instruction"].startswith("Build nothing yet")
    assert item["status_after_build"] == "implemented_unvalidated"
    assert store.load("experiments", draft["id"])["recommended_next_build"] == "NB-0001"


def test_next_build_for_an_approved_experiment(store):
    approved = helpers.approved_experiment(store)
    spec = rec.next_build(store, approved["id"])
    item = spec["items"][0]
    assert spec["effective"] is True and spec["open_proposal_items"] == []
    assert item["status"] == "planned"
    assert item["instruction"] == "Build this step, and only this step."
    assert item["step"]["title"] == "Baseline retrieval and scoring"
    assert item["method"] == "baseline"
    criteria = " ".join(item["acceptance_criteria"])
    for phrase in ("read-only", "evidence_status 'complete'", "synthetic fixtures", "implemented_unvalidated"):
        assert phrase in criteria
    assert [m["id"] for m in spec["metrics"]] == ["precision_at_5", "misleading_rate"]
    assert {c["capability_id"] for c in spec["deferred_capabilities"]} == {
        m["id"] for m in store.list_capabilities()
    } - {CAP}


def test_next_build_merges_the_experiments_own_build_spec(store):
    q = helpers.question(store)
    proposal = helpers.synthetic_proposal()
    proposal["capability_requirements"][0]["build_spec"] = {
        "module": "synthetic/module.py",
        "acceptance_criteria": ["SYNTHETIC criterion"],
    }
    draft = exp.new_experiment(store, title="SYNTHETIC", proposal=proposal, question_id=q["id"])
    item = rec.next_build(store, draft["id"])["items"][0]
    assert item["build_spec"]["module"] == "synthetic/module.py"
    assert "SYNTHETIC criterion" in item["acceptance_criteria"]


def test_nothing_to_build_once_code_exists(store):
    experiment = helpers.approved_experiment(store)
    helpers.register_implementation(store, experiment)
    item = rec.next_build(store, experiment["id"])["items"][0]
    assert item["build_needed"] is False and item["step"] is None
    assert item["instruction"].startswith("Nothing to build")
    assert item["acceptance_criteria"] == []
