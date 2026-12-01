"""Run records: the evidence behind every claim about an experiment.

A run ties results to the experiment configuration, input-data fingerprints,
code version, dependency environment, execution command, logs, produced
artifacts, evaluation records and (where applicable) human judgments.

Results are supplied by whoever executed the work. The platform does not execute
anything in version 1, so it records what it was given and is explicit about how
much of it could be checked:

* ``evidence_status``  complete / incomplete, with the gaps listed;
* ``attestation``      locally_verified (every file was hashed here) or
                       user_reported (some fingerprints were taken on trust);
* ``data_kind``        real / synthetic / unknown. Each input must declare
                       ``synthetic`` explicitly, so synthetic data can never be
                       substituted silently.
"""

from __future__ import annotations

from pathlib import Path

from .canon import fingerprint_file, now_iso, sha256_obj
from .errors import EvidenceError, TransitionError, ValidationError
from .experiment import verify_frozen

RUN_FIELDS = (
    "config",
    "input_data",
    "code_version",
    "environment",
    "command",
    "logs",
    "artifacts",
    "evaluation_records",
    "human_judgments",
    "started_at",
    "finished_at",
    "notes",
)


def _text(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _fingerprinted(entries, label, files_root, problems, gaps) -> tuple:
    """Hash the files that are present; note which hashes had to be taken on trust."""
    result, all_computed = [], True
    if entries is None:
        entries = []
    if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
        problems.append(f"{label} must be a list of objects")
        return [], False
    for index, entry in enumerate(entries):
        entry = dict(entry)
        name = entry.get("name") or entry.get("path") or f"{label}[{index}]"
        local = None
        if _text(entry.get("path")) and files_root is not None:
            candidate = Path(files_root) / entry["path"]
            local = candidate if candidate.is_file() else None
        if local is not None:
            computed = fingerprint_file(local)
            if entry.get("sha256") and entry["sha256"] != computed["sha256"]:
                raise EvidenceError(
                    f"{label} '{name}': reported sha256 does not match the file at {local}"
                )
            entry.update(computed, fingerprint_source="computed")
        elif _text(entry.get("sha256")):
            entry["fingerprint_source"] = "reported"
            all_computed = False
        else:
            entry["fingerprint_source"] = "missing"
            all_computed = False
            gaps.append(f"{label} '{name}' has no fingerprint (sha256)")
        result.append(entry)
    return result, all_computed


def record_run(store, experiment_id, payload, recorded_by, files_root=None) -> dict:
    """Record manually supplied execution results against an approved experiment."""
    if not _text(recorded_by):
        raise ValidationError("a run needs the name of the person supplying it (--by)")
    experiment = store.load("experiments", experiment_id)
    if experiment["status"] not in ("approved", "results_recorded"):
        raise TransitionError(
            f"{experiment_id} is {experiment['status']}: results can only be recorded against an "
            "approved experiment that has not been concluded or stopped"
        )
    verify_frozen(experiment)
    if not isinstance(payload, dict):
        raise ValidationError("run results must be a JSON object")

    problems, gaps = [], []
    for key in payload:
        if key not in RUN_FIELDS:
            problems.append(
                f"'{key}' is not a run field. Interpretations and decisions are recorded "
                "separately with 'experiment conclude'."
            )

    proposal = experiment["proposal"]
    defined = {metric["id"] for metric in proposal["metrics"]}
    records = payload.get("evaluation_records")
    if not isinstance(records, list) or not records:
        problems.append("evaluation_records must be a non-empty list")
        records = []
    seen = set()
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            problems.append(f"evaluation_records[{index}] must be an object")
            continue
        metric, value = record.get("metric"), record.get("value")
        if metric not in defined:
            problems.append(
                f"evaluation_records[{index}]: '{metric}' is not a metric defined in the proposal "
                f"({', '.join(sorted(defined))})"
            )
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            problems.append(f"evaluation_records[{index}]: value must be a number")
        if metric in seen:
            problems.append(f"evaluation_records: metric '{metric}' is reported more than once")
        seen.add(metric)

    inputs = payload.get("input_data")
    if isinstance(inputs, list):
        for index, entry in enumerate(inputs):
            if isinstance(entry, dict) and not isinstance(entry.get("synthetic"), bool):
                problems.append(
                    f"input_data[{index}] must state 'synthetic': true or false explicitly"
                )
    inputs, inputs_ok = _fingerprinted(inputs, "input_data", files_root, problems, gaps)
    logs, logs_ok = _fingerprinted(payload.get("logs"), "logs", files_root, problems, gaps)
    artifacts, artifacts_ok = _fingerprinted(payload.get("artifacts"), "artifacts", files_root, problems, gaps)
    judgments, judgments_ok = _fingerprinted(
        payload.get("human_judgments"), "human_judgments", files_root, problems, gaps
    )
    if problems:
        raise ValidationError(problems)

    if not isinstance(payload.get("config"), dict) or not payload["config"]:
        gaps.append("experiment configuration (config) was not supplied")
    if not inputs:
        gaps.append("no input data was listed")
    code = payload.get("code_version")
    if not isinstance(code, dict) or not _text(code.get("commit")):
        gaps.append("code version (code_version.commit) was not supplied")
    elif code.get("dirty"):
        gaps.append("code was run from a working tree with uncommitted changes")
    if not isinstance(payload.get("environment"), dict) or not payload["environment"]:
        gaps.append("dependency environment was not supplied")
    if not _text(payload.get("command")):
        gaps.append("execution command was not supplied")
    if not logs:
        gaps.append("no logs were supplied")
    if not artifacts:
        gaps.append("no produced artifacts were supplied")
    needs_judgments = proposal["evaluation_set"]["requires_human_judgments"]
    if needs_judgments and not judgments:
        gaps.append("the experiment requires human judgments and none were supplied")

    if not inputs:
        data_kind = "unknown"
    elif any(entry["synthetic"] for entry in inputs):
        data_kind = "synthetic"
    else:
        data_kind = "real"
    verified = inputs_ok and logs_ok and artifacts_ok and (judgments_ok or not judgments)

    config = payload.get("config") if isinstance(payload.get("config"), dict) else None
    run = store.create(
        "runs",
        {
            "experiment_id": experiment_id,
            "experiment_proposal_sha256": experiment["approval"]["proposal_sha256"],
            "recorded_at": now_iso(),
            "recorded_by": recorded_by,
            "source": "manually_supplied",
            "config": config,
            "config_sha256": sha256_obj(config) if config else None,
            "input_data": inputs,
            "code_version": code if isinstance(code, dict) else None,
            "environment": payload.get("environment"),
            "command": payload.get("command"),
            "logs": logs,
            "artifacts": artifacts,
            "evaluation_records": records,
            "human_judgments": judgments,
            "started_at": payload.get("started_at"),
            "finished_at": payload.get("finished_at"),
            "notes": payload.get("notes"),
            "data_kind": data_kind,
            "evidence_gaps": gaps,
            "evidence_status": "incomplete" if gaps else "complete",
            "attestation": "locally_verified" if verified and not gaps else "user_reported",
        },
    )
    experiment["observed_results"].append(run["id"])
    experiment["status"] = "results_recorded"
    experiment["history"].append(
        {"at": run["recorded_at"], "action": "run_recorded", "by": recorded_by, "run_id": run["id"]}
    )
    store.update("experiments", experiment)
    return run
