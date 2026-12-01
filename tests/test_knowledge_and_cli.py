"""Knowledge registry, lesson review, and the command-line interface end to end."""

import json

import pytest

import helpers
from rockagent import knowledge
from rockagent.cli import main
from rockagent.errors import TransitionError, ValidationError


def test_lessons_start_proposed_and_need_a_named_reviewer(store):
    experiment, _ = helpers.concluded_experiment(store)
    lesson = knowledge.propose_lesson(store, "SYNTHETIC lesson", "assistant", experiment_id=experiment["id"])
    assert lesson["status"] == "proposed" and lesson["reviewed_by"] is None
    assert store.load("experiments", experiment["id"])["lessons_learned"] == [lesson["id"]]
    assert knowledge.lessons(store, "accepted") == []
    with pytest.raises(ValidationError, match="propose_lesson"):
        knowledge.add_entry(store, "lessons", {"text": "x", "status": "accepted"}, "assistant")
    with pytest.raises(TransitionError):
        knowledge.review_lesson(store, lesson["id"], accept=True, by="")
    accepted = knowledge.review_lesson(store, lesson["id"], accept=True, by="Reviewer")
    assert accepted["status"] == "accepted" and accepted["reviewed_by"] == "Reviewer"
    with pytest.raises(TransitionError, match="already accepted"):
        knowledge.review_lesson(store, lesson["id"], accept=False, by="Other")


def test_one_result_does_not_change_the_governing_instructions(store):
    """A full experiment plus a lesson writes only to the registry and the catalog."""
    guide = store.root / "research_guide" / "RESEARCH_GUIDE.md"
    guide.parent.mkdir()
    guide.write_text("SYNTHETIC stand-in for the governing instructions\n")
    before = {p: p.read_bytes() for p in store.root.rglob("*") if p.is_file()}
    experiment, _ = helpers.concluded_experiment(store)
    lesson = knowledge.propose_lesson(store, "SYNTHETIC lesson", "assistant", experiment_id=experiment["id"])
    knowledge.review_lesson(store, lesson["id"], accept=True, by="Reviewer")
    after = {p: p.read_bytes() for p in store.root.rglob("*") if p.is_file()}
    changed = {p for p in after if before.get(p) != after[p]}
    assert guide not in changed
    assert changed and all(
        store.registry_dir in p.parents or p.parent == store.catalog_dir for p in changed
    )
    assert set(before) <= set(after)  # nothing was deleted


def test_tested_method_must_match_the_recorded_decision(store):
    experiment, run = helpers.concluded_experiment(store)
    entry = {"method": "baseline", "capability_id": "information_retrieval", "experiment_id": experiment["id"], "run_id": run["id"]}
    with pytest.raises(ValidationError, match="contradicts"):
        knowledge.add_entry(store, "tested_methods", {**entry, "outcome": "failure"}, "T")
    with pytest.raises(ValidationError, match="not a recorded run"):
        knowledge.add_entry(store, "tested_methods", {**entry, "run_id": "RUN-0042", "outcome": "success"}, "T")
    added = knowledge.add_entry(store, "tested_methods", {**entry, "outcome": "success"}, "T")
    assert added["id"] == "TM-0001"


def test_method_is_not_tested_until_its_experiment_is_concluded(store):
    from rockagent import evidence

    approved = helpers.approved_experiment(store)
    run = evidence.record_run(store, approved["id"], helpers.run_payload(), "Runner")
    with pytest.raises(ValidationError, match="no recorded decision"):
        knowledge.add_entry(
            store,
            "tested_methods",
            {"method": "baseline", "capability_id": "information_retrieval", "experiment_id": approved["id"], "run_id": run["id"], "outcome": "success"},
            "T",
        )


def test_data_sources_carry_provenance(store):
    with pytest.raises(ValidationError, match="provenance"):
        knowledge.add_entry(store, "data_sources", {"name": "rules", "description": "SYNTHETIC"}, "T")
    with pytest.raises(ValidationError, match="needs 'evidence'"):
        knowledge.add_entry(store, "data_sources", {"name": "rules", "description": "SYNTHETIC", "provenance": "observed"}, "T")
    knowledge.add_entry(store, "data_sources", {"name": "rules", "description": "SYNTHETIC", "provenance": "assumed"}, "T")
    knowledge.add_entry(store, "unresolved_questions", {"question": "SYNTHETIC?"}, "T")
    assert [e["id"] for e in store.load_knowledge("data_sources")] == ["DS-0001"]


def test_capability_history_is_reported_in_order(store):
    _, run = helpers.concluded_experiment(store)
    from rockagent import capability as cap

    cap.transition(store, "information_retrieval", "validated_limited", by="T", reason="r", run_id=run["id"], use_case="u", method="m")
    steps = [(e["from"], e["to"]) for e in knowledge.capability_validation_history(store)]
    assert steps == [
        ("cataloged", "planned"),
        ("planned", "implemented_unvalidated"),
        ("implemented_unvalidated", "validated_limited"),
    ]


# --- command line -------------------------------------------------------------


def run_cli(store, capsys, *argv, expect=0):
    code = main(["--root", str(store.root), *argv])
    captured = capsys.readouterr()
    assert code == expect, captured.err or captured.out
    return captured.out if expect == 0 else captured.err


def test_cli_walks_the_whole_workflow(store, capsys, tmp_path):
    out = run_cli(store, capsys, "question", "start", "--title", "SYNTHETIC rules", "--question", "SYNTHETIC?",
                  "--decision", "SYNTHETIC decision", "--task-type", "similarity_retrieval")
    assert out.startswith("# Q-0001")
    out = run_cli(store, capsys, "recommend", "Q-0001")
    assert "Capability needed now: Information retrieval and text similarity" in out
    assert "Nothing has been executed" in out
    assert out.count("Is this available") == 3

    manifest = store.load_capability("information_retrieval")
    statuses = {
        f"information_retrieval.{r['id']}": {"status": "met", "provenance": "user_claimed"}
        for r in manifest["minimum_data_requirements"]
    }
    patch = tmp_path / "patch.json"
    patch.write_text(json.dumps({"requirement_status": statuses}))
    run_cli(store, capsys, "question", "update", "Q-0001", "--from", str(patch))

    out = run_cli(store, capsys, "experiment", "propose", "Q-0001")
    assert "DRAFT PROPOSAL" in out and "Not ready for approval" in out
    err = run_cli(store, capsys, "experiment", "approve", "EXP-0001", "--by", "Approver", expect=2)
    assert "no hypotheses" in err

    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps(helpers.synthetic_proposal()))
    out = run_cli(store, capsys, "experiment", "update", "EXP-0001", "--from", str(proposal))
    assert "Ready for approval" in out
    out = run_cli(store, capsys, "next-build", "EXP-0001")
    assert "NOT IN EFFECT" in out

    out = run_cli(store, capsys, "experiment", "approve", "EXP-0001", "--by", "Approver")
    assert "Capabilities now planned: information_retrieval" in out
    out = run_cli(store, capsys, "next-build", "EXP-0001")
    assert "this specification is in effect" in out and "Build this step, and only this step." in out
    assert run_cli(store, capsys, "next-build", "NB-0002") == out

    run_cli(store, capsys, "capability", "transition", "information_retrieval", "implemented_unvalidated",
            "--module", "synthetic/baseline.py", "--code-version", "abc1234", "--by", "Builder", "--reason", "SYNTHETIC build")
    results = tmp_path / "results.json"
    results.write_text(json.dumps(helpers.run_payload()))
    out = run_cli(store, capsys, "run", "record", "EXP-0001", "--from", str(results), "--by", "Runner")
    assert "Evidence: complete" in out
    out = run_cli(store, capsys, "experiment", "show", "EXP-0001")
    assert "RUN-0001: precision_at_5=0.7" in out and "Supports: success" in out

    conclusion = tmp_path / "conclusion.json"
    conclusion.write_text(json.dumps({
        "run_id": "RUN-0001", "interpretation": "SYNTHETIC interpretation", "limitations": ["SYNTHETIC"],
        "decision": {"outcome": "success", "action": "SYNTHETIC action"},
    }))
    run_cli(store, capsys, "experiment", "conclude", "EXP-0001", "--from", str(conclusion), "--by", "Decider")
    out = run_cli(store, capsys, "capability", "transition", "information_retrieval", "validated_limited",
                  "--run", "RUN-0001", "--use-case", "SYNTHETIC use case", "--method", "baseline",
                  "--by", "Decider", "--reason", "SYNTHETIC")
    assert "validation: validated_limited" in out

    run_cli(store, capsys, "lesson", "propose", "--text", "SYNTHETIC lesson", "--experiment", "EXP-0001")
    out = run_cli(store, capsys, "review")
    assert "EXP-0001 [concluded]" in out and "1 run(s), success" in out
    assert "## Lessons: proposed\n- L-0001: SYNTHETIC lesson (from EXP-0001)" in out
    run_cli(store, capsys, "lesson", "accept", "L-0001", "--by", "Reviewer")
    assert "## Lessons: accepted\n- L-0001" in run_cli(store, capsys, "review")
    listing = json.loads(run_cli(store, capsys, "--json", "capability", "list"))
    assert {r["id"]: r["status"] for r in listing}["information_retrieval"] == "validated_limited"


def test_cli_refuses_with_a_reason_and_nonzero_exit(store, capsys):
    err = run_cli(store, capsys, "experiment", "show", "EXP-0007", expect=2)
    assert "EXP-0007 not found" in err
    err = run_cli(store, capsys, "capability", "transition", "optimization", "reusable", "--by", "T", "--reason", "r", expect=2)
    assert "cannot go from 'cataloged' to 'reusable'" in err
    err = run_cli(store, capsys, "experiment", "show", "../../etc/passwd", expect=2)
    assert "not a valid" in err
