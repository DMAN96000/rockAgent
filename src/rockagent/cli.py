"""Command-line entry point: ``rockagent`` or ``python -m rockagent``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import capability as cap
from . import evidence, experiment as exp, knowledge, recommend as rec
from .errors import RockAgentError, ValidationError
from .store import Store, find_root


def _load_json(path):
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    return json.loads(text)


def _bullets(items, indent="") -> list:
    return [f"{indent}- {item}" for item in items] or [f"{indent}- (none)"]


def _threshold(item) -> str:
    return f"{item['metric']} {item['op']} {item['value']}"


# --- rendering ----------------------------------------------------------------


def render_question(question) -> str:
    lines = [
        f"# {question['id']}: {question['title']}",
        "",
        f"Question: {question['question']}",
        f"Decision supported: {question['decision_supported'] or '(not stated)'}",
        f"Task types: {', '.join(question['task_types']) or '(none)'}",
        "",
        "## Statements",
    ]
    lines += _bullets(
        f"[{s['kind']}] {s['text']}" + (f" (source: {s['source']})" if s.get("source") else "")
        for s in question["statements"]
    )
    lines += ["", "## Data said to be available"]
    lines += _bullets(f"{d['name']} [{d['provenance']}]: {d['description']}" for d in question["data"])
    lines += ["", "## Data not available"]
    lines += _bullets(f"{d['name']}: {d['impact']}" for d in question["unavailable_data"])
    lines += ["", "## Constraints"] + _bullets(question["constraints"])
    return "\n".join(lines)


def _render_readiness(ready) -> list:
    lines = [f"Data readiness: {ready['state']}"]
    for item in ready["requirements"]:
        source = f", {item['provenance']}" if item["provenance"] else ""
        note = f" ({item['note']})" if item["note"] else ""
        lines.append(f"- [{item['status']}{source}] {item['id']}: {item['description']}{note}")
    return lines


def render_recommendation(result) -> str:
    lines = [
        f"# Recommendation for {result['question_id']}",
        "",
        "This is a recommendation generated from the catalog. Nothing has been executed.",
        "",
        f"Task types: {', '.join(result['task_types']) or '(none)'}",
    ]
    primary = result["primary"]
    if primary:
        lines += [
            "",
            f"## Capability needed now: {primary['name']} ({primary['capability_id']})",
            "",
            f"Status: {primary['status']} (implementation: {primary['implementation_status']}, "
            f"validation: {primary['validation_status']})",
            f"Baseline method: {primary['baseline_method']['name']}",
            "",
            "Why now:",
            *_bullets(primary["why_now"]),
            "",
            *_render_readiness(primary["readiness"]),
        ]
        if primary["validated_scopes"]:
            lines += ["", "Validated scopes:"] + _bullets(
                f"{s['use_case']} using {s['method']} ({s['experiment_id']}, {s['run_id']})"
                for s in primary["validated_scopes"]
            )
        if primary["next_step"]:
            step = primary["next_step"]
            lines += ["", f"Next implementation step: {step['title']}", step["description"], "", "Acceptance criteria:"]
            lines += _bullets(step["acceptance_criteria"])
        lines += ["", "Evidence required before activation:"] + _bullets(
            primary["evidence_required_before_activation"]
        )
    lines += ["", "## Deferred capabilities"]
    lines += _bullets(f"{d['capability_id']} [{d['status']}]: {d['reason']}" for d in result["deferred"])
    lines += ["", "## Clarifying questions"] + _bullets(result["clarifying_questions"])
    if result["notes"]:
        lines += ["", "## Notes"] + _bullets(result["notes"])
    return "\n".join(lines)


def render_experiment(store, experiment) -> str:
    p = experiment["proposal"]
    label = {
        "draft": "DRAFT PROPOSAL. Generated, not approved. Nothing has been executed.",
        "approved": "APPROVED PROPOSAL. Nothing has been executed yet.",
    }.get(experiment["status"], experiment["status"].upper().replace("_", " "))
    lines = [f"# {experiment['id']}: {experiment['title']}", "", f"Status: {label}"]
    if experiment["approval"]:
        a = experiment["approval"]
        lines.append(f"Approved by {a['by']} at {a['at']} (proposal sha256 {a['proposal_sha256'][:12]})")
    lines += [
        "",
        "## Proposal",
        "",
        f"Business question: {p['business_question'] or '(empty)'}",
        f"Decision supported: {p['decision_supported'] or '(empty)'}",
        "",
        "### Available data",
        *_bullets(
            f"{d['name']} [{d['provenance']}]: {d['description']}"
            + (f" Fields: {', '.join(d['fields'])}." if d.get("fields") else "")
            for d in p["available_data"]
        ),
        "",
        "### Unavailable data",
        *_bullets(f"{d['name']}: {d['impact']}" for d in p["unavailable_data"]),
        "",
        "### Data limitations",
        *_bullets(p["data_limitations"]),
        "",
        "### Assumptions",
        *_bullets(p["assumptions"]),
        "",
        "### Hypotheses",
        *_bullets(
            f"{h['id']}: {h['statement']} Falsified if: {h.get('falsified_if') or '(not stated)'}"
            for h in p["hypotheses"]
        ),
        "",
        "### Baseline",
        f"{p['baseline']['method'] or '(empty)'} ({p['baseline']['capability_id'] or 'no capability'}): "
        f"{p['baseline']['description']}",
        "",
        "### Candidate methods",
        *_bullets(f"[{m['disposition']}] {m['method']} ({m['capability_id']}): {m['rationale']}" for m in p["candidate_methods"]),
        "",
        "### Evaluation set",
        f"{p['evaluation_set']['description'] or '(empty)'}",
        f"Size: {p['evaluation_set']['size']}. Construction: {p['evaluation_set']['construction'] or '(empty)'}",
        f"Human judgments required: {p['evaluation_set']['requires_human_judgments']}. "
        f"{p['evaluation_set']['judgment_protocol']}",
        "",
        "### Metrics",
        *_bullets(f"{m['id']} ({m['direction']}): {m.get('definition') or '(no definition)'}" for m in p["metrics"]),
        "",
        "### Success thresholds (all must hold)",
        *_bullets(_threshold(t) for t in p["success_thresholds"]),
        "",
        "### Failure thresholds (any one triggers failure)",
        *_bullets(_threshold(t) for t in p["failure_thresholds"]),
        "",
        "### Stopping conditions",
        *_bullets(p["stopping_conditions"]),
        "",
        "### Capability requirements",
        *_bullets(f"{r['capability_id']}: {r['reason']}" for r in p["capability_requirements"]),
        "",
        "### Execution plan",
        *[f"{i}. {step}" for i, step in enumerate(p["execution_plan"], 1)],
        "",
        "## Observed results",
    ]
    if not experiment["observed_results"]:
        lines.append("None recorded. Any figure quoted for this experiment is not a result.")
    for run_id in experiment["observed_results"]:
        run = store.load("runs", run_id)
        support = exp.supported_outcome(experiment, run)
        values = ", ".join(f"{r['metric']}={r['value']}" for r in run["evaluation_records"])
        lines.append(
            f"- {run_id}: {values}. Data: {run['data_kind']}. Evidence: {run['evidence_status']} "
            f"({run['attestation']}). Supports: {support['outcome']}."
        )
    lines += ["", "## Interpretation"]
    lines.append(experiment["interpretation"]["text"] if experiment["interpretation"] else "None recorded.")
    lines += ["", "## Limitations", *_bullets(experiment["limitations"]), "", "## Decision"]
    if experiment["decision"]:
        d = experiment["decision"]
        lines.append(f"{d['outcome']} (by {d['by']}, based on {d['run_id']}): {d['action']}")
    else:
        lines.append("None recorded.")
    lines += ["", "## Lessons learned", *_bullets(experiment["lessons_learned"])]
    lines += ["", f"Recommended next build: {experiment['recommended_next_build'] or '(none generated)'}"]
    return "\n".join(lines)


def render_validation(store, experiment) -> str:
    errors, gaps = exp.validate_proposal(experiment["proposal"])
    blockers, warnings = exp.approval_blockers(store, experiment)
    ready = not (errors or gaps or blockers)
    lines = [f"# Validation of {experiment['id']}", ""]
    lines.append("Ready for approval." if ready else "Not ready for approval.")
    for title, items in (
        ("Structural errors", errors),
        ("Open design decisions", gaps),
        ("Approval blockers", blockers),
        ("Warnings (do not block approval)", warnings),
    ):
        lines += ["", f"## {title}", *_bullets(items)]
    return "\n".join(lines)


def render_run(run) -> str:
    lines = [
        f"# {run['id']} for {run['experiment_id']}",
        "",
        f"Recorded by {run['recorded_by']} at {run['recorded_at']} ({run['source']})",
        f"Data: {run['data_kind']}. Evidence: {run['evidence_status']}. Attestation: {run['attestation']}.",
        f"Command: {run['command'] or '(not supplied)'}",
        f"Code version: {(run['code_version'] or {}).get('commit', '(not supplied)')}",
        f"Config sha256: {run['config_sha256'] or '(not supplied)'}",
        "",
        "## Evaluation records",
        *_bullets(f"{r['metric']} = {r['value']}" for r in run["evaluation_records"]),
        "",
        "## Input data",
        *_bullets(
            f"{d.get('name') or d.get('path')}: sha256 {d.get('sha256', '(none)')} "
            f"[{d['fingerprint_source']}, synthetic={d['synthetic']}]"
            for d in run["input_data"]
        ),
        "",
        "## Evidence gaps",
        *_bullets(run["evidence_gaps"]),
    ]
    return "\n".join(lines)


def render_next_build(record) -> str:
    lines = [f"# {record['id']}: next-build specification for {record['experiment_id']}", ""]
    lines.append(f"Experiment: {record['experiment_title']} (status: {record['experiment_status']})")
    if record["effective"]:
        lines.append("The experiment is approved; this specification is in effect.")
    else:
        lines.append(
            "NOT IN EFFECT. The experiment has not been approved. This is a generated proposal; "
            "build nothing until it is."
        )
    if record["open_proposal_items"]:
        lines += ["", "Open items in the experiment proposal:"] + _bullets(record["open_proposal_items"])
    for item in record["items"]:
        lines += [
            "",
            f"## {item['capability_name']} ({item['capability_id']})",
            "",
            f"Current status: {item['status']} (implementation: {item['implementation_status']}, "
            f"validation: {item['validation_status']})",
            f"Why it is needed: {item['reason_needed']}",
            f"Instruction: {item['instruction']}",
        ]
        if not item["build_needed"]:
            continue
        spec = item["build_spec"]
        lines += [
            f"Step: {item['step']['title']}",
            item["step"]["description"],
            f"Method: {item['method'] or '(see step)'}",
            f"Status after build: {item['status_after_build']}",
        ]
        for title, key in (
            ("Module", "module"),
            ("Interface", "interface"),
            ("Inputs", "inputs"),
            ("Configuration", "configuration"),
            ("Behaviour", "behaviour"),
            ("Outputs", "outputs"),
            ("Tests", "tests"),
            ("Out of scope", "out_of_scope"),
            ("Open decisions", "open_decisions"),
        ):
            value = spec.get(key)
            if isinstance(value, str):
                lines += ["", f"### {title}", value]
            elif value:
                lines += ["", f"### {title}", *_bullets(value)]
        lines += ["", "### Dependencies", *_bullets(item["dependencies"])]
        lines += ["", "### Security and approval", *_bullets(item["security_and_approval"])]
        lines += ["", "### Acceptance criteria", *_bullets(item["acceptance_criteria"])]
    lines += ["", "## Metrics the build must compute"]
    lines += _bullets(f"{m['id']}: {m.get('definition') or '(no definition)'}" for m in record["metrics"])
    lines += ["", "## Thresholds the evaluation will be judged against"]
    lines += _bullets(
        [f"success: {_threshold(t)}" for t in record["success_thresholds"]]
        + [f"failure: {_threshold(t)}" for t in record["failure_thresholds"]]
    )
    lines += ["", "## Deferred methods (do not build)"]
    lines += _bullets(f"{m['method']}: {m['rationale']}" for m in record["deferred_methods"])
    lines += ["", "## Deferred capabilities (do not build)"]
    lines += _bullets(f"{c['capability_id']} [{c['status']}]" for c in record["deferred_capabilities"])
    return "\n".join(lines)


def render_capability(manifest) -> str:
    view = cap.status_view(manifest)
    lines = [
        f"# {manifest['name']} ({manifest['id']})",
        "",
        f"Status: {view['status']} (implementation: {view['implementation_status']}, "
        f"validation: {view['validation_status']})",
        f"Purpose: {manifest['purpose']}",
        f"Task types: {', '.join(manifest['task_types'])}",
        f"Baseline: {manifest['baseline_method']['name']}. {manifest['baseline_method']['description']}",
    ]
    if manifest.get("blocked"):
        lines.append(f"Blocked: {manifest['blocked']['reason']}")
    sections = (
        ("Appropriate use cases", manifest["appropriate_use_cases"]),
        ("Inappropriate use cases", manifest["inappropriate_use_cases"]),
        ("Minimum data requirements", [f"{r['id']}: {r['description']}" for r in manifest["minimum_data_requirements"]]),
        ("Optional data", manifest["optional_data"]),
        ("Possible advanced methods (dormant)", manifest["advanced_methods"]),
        ("Evaluation metrics", manifest["evaluation_metrics"]),
        ("Common failure modes", manifest["common_failure_modes"]),
        ("Dependencies for the baseline", manifest["required_dependencies"]["baseline"]),
        ("Dependencies for advanced methods", manifest["required_dependencies"]["advanced"]),
        ("Environment assumptions", manifest["environment_assumptions"]),
        ("Security and approval", manifest["security_and_approval"]),
        ("Implementation sequence", [f"{s['title']}: {s['description']}" for s in manifest["implementation_sequence"]]),
        ("Related skills", manifest["related_skills"]),
        ("Evidence required before activation", manifest["activation_evidence_required"]),
        (
            "Validated scopes",
            [f"{s['use_case']} using {s['method']} ({s['experiment_id']}, {s['run_id']})" for s in view["validated_scopes"]],
        ),
        (
            "Status history",
            [f"{h['at']}: {h['from']} -> {h['to']} by {h['by']}: {h['reason']}" for h in manifest["history"]],
        ),
    )
    for title, items in sections:
        lines += ["", f"## {title}", *_bullets(items)]
    return "\n".join(lines)


def render_review(store) -> str:
    lines = ["# Review of prior experiments and lessons", "", "## Experiments"]
    experiments = store.list("experiments")
    for e in experiments:
        decision = e["decision"]["outcome"] if e["decision"] else "no decision"
        lines.append(
            f"- {e['id']} [{e['status']}] {e['title']}: {len(e['observed_results'])} run(s), {decision}"
        )
    if not experiments:
        lines.append("- (none)")
    for status in knowledge.LESSON_STATUSES:
        lines += ["", f"## Lessons: {status}"]
        lines += _bullets(
            f"{l['id']}: {l['text']}" + (f" (from {l['source_experiment']})" if l["source_experiment"] else "")
            for l in knowledge.lessons(store, status)
        )
    lines += ["", "Proposed lessons are unreviewed and must not be treated as established."]
    for section, title, field in (
        ("tested_methods", "Tested methods", "method"),
        ("failed_approaches", "Failed approaches", "approach"),
        ("unresolved_questions", "Unresolved questions", "question"),
    ):
        lines += ["", f"## {title}"]
        lines += _bullets(f"{e['id']}: {e[field]}" for e in store.load_knowledge(section))
    lines += ["", "## Capability status history"]
    lines += _bullets(
        f"{h['at']}: {h['capability_id']} {h['from']} -> {h['to']} by {h['by']}: {h['reason']}"
        for h in knowledge.capability_validation_history(store)
    )
    return "\n".join(lines)


# --- commands -----------------------------------------------------------------


def _cmd_question(store, args):
    if args.action == "start":
        record = rec.start_question(
            store,
            title=args.title,
            question=args.question,
            decision_supported=args.decision or "",
            task_types=args.task_type or [],
            by=args.by,
        )
    elif args.action == "update":
        changes = _load_json(args.from_file) if args.from_file else {}
        if args.question:
            changes["question"] = args.question
        if args.decision:
            changes["decision_supported"] = args.decision
        if args.task_type:
            changes["task_types"] = args.task_type
        if not changes:
            raise ValidationError("nothing to update: give --from, --question, --decision or --task-type")
        record = rec.update_question(store, args.id, changes, by=args.by)
    else:
        record = store.load("questions", args.id)
    return record, render_question(record)


def _cmd_recommend(store, args):
    result = rec.recommend(store, store.load("questions", args.id), args.capability)
    return result, render_recommendation(result)


def _cmd_experiment(store, args):
    if args.action == "propose":
        record = rec.propose_experiment(store, store.load("questions", args.id), args.capability, by=args.by)
        text = render_experiment(store, record) + "\n\n" + render_validation(store, record)
    elif args.action == "update":
        record = exp.update_proposal(store, args.id, _load_json(args.from_file), by=args.by)
        text = render_validation(store, record)
    elif args.action == "validate":
        record = store.load("experiments", args.id)
        errors, gaps = exp.validate_proposal(record["proposal"])
        blockers, warnings = exp.approval_blockers(store, record)
        result = {"errors": errors, "open_design_decisions": gaps, "blockers": blockers, "warnings": warnings}
        return result, render_validation(store, record)
    elif args.action == "approve":
        record = exp.approve(store, args.id, args.by)
        planned = cap.plan_for_experiment(store, record, args.by)
        text = f"{record['id']} approved by {args.by}. Proposal frozen."
        if planned:
            text += f"\nCapabilities now planned: {', '.join(planned)}."
    elif args.action == "conclude":
        record = exp.conclude(store, args.id, _load_json(args.from_file), args.by)
        text = render_experiment(store, record)
    elif args.action == "stop":
        record = exp.stop(store, args.id, args.reason, args.by)
        text = f"{record['id']} stopped: {args.reason}"
    else:
        record = store.load("experiments", args.id)
        text = render_experiment(store, record)
    return record, text


def _cmd_run(store, args):
    if args.action == "record":
        files_root = args.files_root
        if files_root is None and args.from_file != "-":
            files_root = Path(args.from_file).resolve().parent
        run = evidence.record_run(store, args.id, _load_json(args.from_file), args.by, files_root=files_root)
    else:
        run = store.load("runs", args.id)
    return run, render_run(run)


def _cmd_next_build(store, args):
    if args.id.startswith("NB-"):
        record = store.load("next_builds", args.id)
    else:
        record = rec.next_build(store, args.id, by=args.by)
    return record, render_next_build(record)


def _cmd_capability(store, args):
    if args.action == "list":
        manifests = store.list_capabilities()
        rows = [cap.status_view(m) | {"id": m["id"], "task_types": m["task_types"]} for m in manifests]
        width = max(len(m["id"]) for m in manifests)
        text = "\n".join(
            f"{r['id']:<{width}}  {r['status']:<24} {', '.join(r['task_types'])}" for r in rows
        )
        return rows, text
    if args.action == "validate":
        problems = {m["id"]: cap.validate_manifest(m) for m in store.list_capabilities()}
        bad = {key: value for key, value in problems.items() if value}
        if bad:
            raise ValidationError([f"{key}: {p}" for key, value in bad.items() for p in value])
        return problems, f"{len(problems)} manifests are valid."
    if args.action == "transition":
        implementation = None
        if args.module or args.code_version:
            implementation = {"module": args.module, "code_version": args.code_version}
        manifest = cap.transition(
            store,
            args.id,
            args.status,
            by=args.by,
            reason=args.reason,
            experiment_id=args.experiment,
            run_id=args.run,
            implementation=implementation,
            use_case=args.use_case,
            method=args.method,
        )
    elif args.action == "add-validation":
        manifest = cap.add_validation(
            store, args.id, run_id=args.run, use_case=args.use_case, method=args.method, by=args.by, reason=args.reason
        )
    else:
        manifest = store.load_capability(args.id)
    return manifest, render_capability(manifest)


def _cmd_lesson(store, args):
    if args.action == "propose":
        lesson = knowledge.propose_lesson(store, args.text, args.by, experiment_id=args.experiment)
    else:
        lesson = knowledge.review_lesson(store, args.id, accept=args.action == "accept", by=args.by, note=args.note)
    return lesson, f"{lesson['id']} [{lesson['status']}]: {lesson['text']}"


def _cmd_knowledge(store, args):
    if args.action == "add":
        entry = knowledge.add_entry(store, args.section, _load_json(args.from_file), args.by)
        return entry, f"Added {entry['id']} to {args.section}."
    sections = [args.section] if args.section else list(knowledge.SECTIONS)
    result = {section: store.load_knowledge(section) for section in sections}
    lines = []
    for section, entries in result.items():
        lines += [f"## {section}"]
        lines += _bullets(
            f"{e['id']}: " + "; ".join(f"{k}={v}" for k, v in e.items() if k not in ("id", "added_at"))
            for e in entries
        )
    return result, "\n".join(lines)


def _cmd_review(store, args):
    result = {
        "experiments": store.list("experiments"),
        "lessons": knowledge.lessons(store),
        "capability_status_history": knowledge.capability_validation_history(store),
    }
    return result, render_review(store)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rockagent", description="Analytical research platform chassis.")
    parser.add_argument("--root", help="platform root (default: found from the current directory)")
    parser.add_argument("--json", action="store_true", help="print the record as JSON")
    commands = parser.add_subparsers(dest="command", required=True)

    def by(sub, required=False):
        sub.add_argument("--by", required=required, default=None if required else "unspecified", help="who is doing this")

    q = commands.add_parser("question", help="start, inspect or update a research question")
    qa = q.add_subparsers(dest="action", required=True)
    s = qa.add_parser("start")
    s.add_argument("--title", required=True)
    s.add_argument("--question", required=True)
    s.add_argument("--decision")
    s.add_argument("--task-type", action="append")
    by(s)
    s = qa.add_parser("show")
    s.add_argument("id")
    s = qa.add_parser("update")
    s.add_argument("id")
    s.add_argument("--from", dest="from_file", help="JSON file of fields to replace")
    s.add_argument("--question")
    s.add_argument("--decision")
    s.add_argument("--task-type", action="append")
    by(s)
    q.set_defaults(handler=_cmd_question)

    r = commands.add_parser("recommend", help="recommend the capability needed for a question")
    r.add_argument("id")
    r.add_argument("--capability")
    r.set_defaults(handler=_cmd_recommend)

    e = commands.add_parser("experiment", help="propose, inspect, approve and conclude experiments")
    ea = e.add_subparsers(dest="action", required=True)
    s = ea.add_parser("propose", help="create a draft proposal from a question")
    s.add_argument("id", help="question id")
    s.add_argument("--capability")
    by(s)
    for name in ("show", "validate"):
        s = ea.add_parser(name)
        s.add_argument("id")
    s = ea.add_parser("update", help="replace a draft proposal")
    s.add_argument("id")
    s.add_argument("--from", dest="from_file", required=True)
    by(s)
    s = ea.add_parser("approve", help="register an approved experiment and freeze its proposal")
    s.add_argument("id")
    by(s, required=True)
    s = ea.add_parser("conclude", help="record interpretation, limitations and decision")
    s.add_argument("id")
    s.add_argument("--from", dest="from_file", required=True)
    by(s, required=True)
    s = ea.add_parser("stop")
    s.add_argument("id")
    s.add_argument("--reason", required=True)
    by(s, required=True)
    e.set_defaults(handler=_cmd_experiment)

    n = commands.add_parser("run", help="record or inspect manually supplied execution results")
    na = n.add_subparsers(dest="action", required=True)
    s = na.add_parser("record")
    s.add_argument("id", help="experiment id")
    s.add_argument("--from", dest="from_file", required=True)
    s.add_argument("--files-root", help="where evidence files are, for hashing (default: beside --from)")
    by(s, required=True)
    s = na.add_parser("show")
    s.add_argument("id")
    n.set_defaults(handler=_cmd_run)

    b = commands.add_parser("next-build", help="generate (EXP id) or show (NB id) a next-build specification")
    b.add_argument("id")
    by(b)
    b.set_defaults(handler=_cmd_next_build)

    c = commands.add_parser("capability", help="inspect the catalog and change capability status")
    ca = c.add_subparsers(dest="action", required=True)
    ca.add_parser("list")
    ca.add_parser("validate")
    s = ca.add_parser("show")
    s.add_argument("id")
    for name in ("transition", "add-validation"):
        s = ca.add_parser(name)
        s.add_argument("id")
        if name == "transition":
            s.add_argument("status", choices=cap.STATUSES)
            s.add_argument("--experiment")
            s.add_argument("--module")
            s.add_argument("--code-version")
        s.add_argument("--run")
        s.add_argument("--use-case")
        s.add_argument("--method")
        s.add_argument("--reason", required=True)
        by(s, required=True)
    c.set_defaults(handler=_cmd_capability)

    l = commands.add_parser("lesson", help="propose or review lessons")
    la = l.add_subparsers(dest="action", required=True)
    s = la.add_parser("propose")
    s.add_argument("--text", required=True)
    s.add_argument("--experiment")
    by(s)
    for name in ("accept", "reject"):
        s = la.add_parser(name)
        s.add_argument("id")
        s.add_argument("--note")
        by(s, required=True)
    l.set_defaults(handler=_cmd_lesson)

    k = commands.add_parser("knowledge", help="add to or list the knowledge registry")
    ka = k.add_subparsers(dest="action", required=True)
    s = ka.add_parser("add")
    s.add_argument("section", choices=[name for name in knowledge.SECTIONS if name != "lessons"])
    s.add_argument("--from", dest="from_file", required=True)
    by(s)
    s = ka.add_parser("list")
    s.add_argument("section", nargs="?", choices=list(knowledge.SECTIONS))
    k.set_defaults(handler=_cmd_knowledge)

    v = commands.add_parser("review", help="review prior experiments, lessons and capability history")
    v.set_defaults(handler=_cmd_review)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        store = Store(args.root) if args.root else Store(find_root())
        record, text = args.handler(store, args)
    except ValidationError as error:
        print("Refused:", file=sys.stderr)
        for problem in error.problems:
            print(f"- {problem}", file=sys.stderr)
        return 2
    except (RockAgentError, FileNotFoundError, json.JSONDecodeError) as error:
        print(f"Refused: {error}", file=sys.stderr)
        return 2
    print(json.dumps(record, indent=2, ensure_ascii=False) if args.json else text)
    return 0
