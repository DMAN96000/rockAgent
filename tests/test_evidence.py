"""Run and evidence registration, and reproducible configuration serialization."""

import json

import pytest

import helpers
from rockagent import evidence
from rockagent.canon import canonical_json, fingerprint_file, sha256_obj
from rockagent.errors import EvidenceError, ValidationError


def test_complete_run_is_registered_and_linked(store):
    approved = helpers.approved_experiment(store)
    run = evidence.record_run(store, approved["id"], helpers.run_payload(), "Runner")
    assert run["id"] == "RUN-0001"
    assert run["experiment_proposal_sha256"] == approved["approval"]["proposal_sha256"]
    assert run["evidence_status"] == "complete" and run["evidence_gaps"] == []
    assert run["data_kind"] == "real"
    assert run["source"] == "manually_supplied"
    assert run["attestation"] == "user_reported"  # hashes were supplied, not computed here
    assert run["config_sha256"] == sha256_obj(run["config"])
    experiment = store.load("experiments", approved["id"])
    assert experiment["observed_results"] == ["RUN-0001"]
    assert experiment["status"] == "results_recorded"


@pytest.mark.parametrize(
    "missing, gap",
    [
        ("config", "experiment configuration"),
        ("input_data", "no input data"),
        ("code_version", "code version"),
        ("environment", "dependency environment"),
        ("command", "execution command"),
        ("logs", "no logs"),
        ("artifacts", "no produced artifacts"),
        ("human_judgments", "requires human judgments"),
    ],
)
def test_each_missing_evidence_item_is_named(store, missing, gap):
    approved = helpers.approved_experiment(store)
    payload = helpers.run_payload()
    del payload[missing]
    run = evidence.record_run(store, approved["id"], payload, "Runner")
    assert run["evidence_status"] == "incomplete"
    assert any(gap in item for item in run["evidence_gaps"]), run["evidence_gaps"]


def test_uncommitted_code_and_missing_hashes_are_gaps(store):
    approved = helpers.approved_experiment(store)
    payload = helpers.run_payload()
    payload["code_version"]["dirty"] = True
    del payload["input_data"][0]["sha256"]
    run = evidence.record_run(store, approved["id"], payload, "Runner")
    assert any("uncommitted" in gap for gap in run["evidence_gaps"])
    assert any("no fingerprint" in gap for gap in run["evidence_gaps"])


def test_inputs_must_declare_whether_they_are_synthetic(store):
    approved = helpers.approved_experiment(store)
    payload = helpers.run_payload()
    del payload["input_data"][0]["synthetic"]
    with pytest.raises(ValidationError, match="explicitly"):
        evidence.record_run(store, approved["id"], payload, "Runner")


def test_one_synthetic_input_makes_the_run_synthetic(store):
    approved = helpers.approved_experiment(store)
    payload = helpers.run_payload()
    payload["input_data"].append({"name": "padding", "sha256": helpers.SYNTHETIC_SHA, "synthetic": True})
    assert evidence.record_run(store, approved["id"], payload, "Runner")["data_kind"] == "synthetic"


@pytest.mark.parametrize(
    "records, message",
    [
        ([], "non-empty"),
        ([{"metric": "accuracy", "value": 0.9}], "not a metric defined in the proposal"),
        ([{"metric": "precision_at_5", "value": "high"}], "must be a number"),
        ([{"metric": "precision_at_5", "value": 0.7}, {"metric": "precision_at_5", "value": 0.9}], "more than once"),
    ],
)
def test_evaluation_records_must_match_the_proposal(store, records, message):
    approved = helpers.approved_experiment(store)
    payload = helpers.run_payload()
    payload["evaluation_records"] = records
    with pytest.raises(ValidationError, match=message):
        evidence.record_run(store, approved["id"], payload, "Runner")
    assert store.list("runs") == []


def test_files_present_are_hashed_and_source_data_is_untouched(store, tmp_path):
    files = tmp_path / "evidence"
    files.mkdir()
    for name in ("SYNTHETIC_corpus.csv", "run.log", "results.csv", "judgments.csv"):
        (files / name).write_text(f"SYNTHETIC fixture content of {name}\n")
    corpus = files / "SYNTHETIC_corpus.csv"
    before = (corpus.read_bytes(), corpus.stat().st_mtime_ns)
    payload = helpers.run_payload()
    payload["input_data"] = [{"name": "corpus", "path": corpus.name, "synthetic": True}]
    for key in ("logs", "artifacts", "human_judgments"):
        del payload[key][0]["sha256"]
    approved = helpers.approved_experiment(store)
    run = evidence.record_run(store, approved["id"], payload, "Runner", files_root=files)
    assert run["attestation"] == "locally_verified"
    assert run["input_data"][0]["fingerprint_source"] == "computed"
    assert run["input_data"][0]["sha256"] == fingerprint_file(corpus)["sha256"]
    assert (corpus.read_bytes(), corpus.stat().st_mtime_ns) == before


def test_reported_hash_that_contradicts_the_file_is_refused(store, tmp_path):
    (tmp_path / "run.log").write_text("SYNTHETIC log\n")
    approved = helpers.approved_experiment(store)
    with pytest.raises(EvidenceError, match="does not match"):
        evidence.record_run(store, approved["id"], helpers.run_payload(), "Runner", files_root=tmp_path)
    assert store.list("runs") == []


# --- reproducible configuration serialization ---------------------------------


def test_canonical_form_ignores_key_order_and_whitespace():
    a = {"top_k": 5, "tokenizer": {"lowercase": True, "min_len": 2}, "stopwords": ["a", "the"]}
    b = json.loads('{ "stopwords": ["a", "the"],\n "tokenizer": {"min_len": 2, "lowercase": true}, "top_k": 5 }')
    assert canonical_json(a) == canonical_json(b)
    assert sha256_obj(a) == sha256_obj(b)
    assert canonical_json(a) == '{"stopwords":["a","the"],"tokenizer":{"lowercase":true,"min_len":2},"top_k":5}'


def test_any_change_in_configuration_changes_the_fingerprint():
    base = {"top_k": 5, "stopwords": ["a", "the"]}
    assert sha256_obj(base) != sha256_obj({**base, "top_k": 10})
    assert sha256_obj(base) != sha256_obj({**base, "stopwords": ["the", "a"]})  # list order is meaningful
    with pytest.raises(ValueError):
        canonical_json({"threshold": float("nan")})


def test_records_round_trip_through_disk_with_stable_fingerprints(store):
    approved = helpers.approved_experiment(store)
    reloaded = store.load("experiments", approved["id"])
    assert reloaded == approved
    assert sha256_obj(reloaded["proposal"]) == approved["approval"]["proposal_sha256"]
    first = evidence.record_run(store, approved["id"], helpers.run_payload(), "Runner")
    payload = helpers.run_payload()
    payload["config"] = dict(reversed(list(payload["config"].items())))
    second = evidence.record_run(store, approved["id"], payload, "Runner")
    assert first["config_sha256"] == second["config_sha256"]
    assert store.load("runs", first["id"]) == first
