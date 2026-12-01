"""Knowledge and learning registry.

Sections: data sources, domain terminology, tested methods, failed approaches,
unresolved questions and lessons. Capability-validation history is read from the
catalog rather than stored twice.

Two rules keep the registry honest:

* an entry that says a method was tested must point at the run and the recorded
  decision it rests on;
* a lesson is always created as ``proposed``. Only an explicit review by a named
  person makes it ``accepted``, and nothing here edits the research guide.
"""

from __future__ import annotations

from .canon import now_iso
from .errors import TransitionError, ValidationError
from .provenance import DATA_PROVENANCE

SECTIONS = {
    "data_sources": ("DS", ("name", "description", "provenance")),
    "terminology": ("TERM", ("term", "definition", "provenance")),
    "tested_methods": ("TM", ("method", "capability_id", "experiment_id", "run_id", "outcome")),
    "failed_approaches": ("FA", ("approach", "experiment_id", "why")),
    "unresolved_questions": ("UQ", ("question",)),
    "lessons": ("L", ("text",)),
}
LESSON_STATUSES = ("proposed", "accepted", "rejected")


def _text(value) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _next_id(entries, prefix) -> str:
    numbers = [int(entry["id"].split("-")[1]) for entry in entries]
    return f"{prefix}-{max(numbers, default=0) + 1:04d}"


def _section(section):
    if section not in SECTIONS:
        raise ValidationError(f"unknown knowledge section '{section}' ({', '.join(SECTIONS)})")
    return SECTIONS[section]


def add_entry(store, section, entry, by) -> dict:
    prefix, required = _section(section)
    if section == "lessons":
        raise ValidationError("lessons are added with propose_lesson so that they start as proposed")
    if not isinstance(entry, dict):
        raise ValidationError("a knowledge entry must be an object")
    problems = [f"'{key}' is required" for key in required if not _text(entry.get(key))]
    reserved = [key for key in ("id", "added_by", "added_at") if key in entry]
    problems += [f"'{key}' is set by the registry" for key in reserved]
    if "provenance" in required and entry.get("provenance") not in DATA_PROVENANCE:
        problems.append(f"'provenance' must be one of {', '.join(DATA_PROVENANCE)}")
    if entry.get("provenance") == "observed" and not _text(entry.get("evidence")):
        problems.append("provenance 'observed' needs 'evidence' saying how it was inspected")
    if problems:
        raise ValidationError(problems)

    if section in ("tested_methods", "failed_approaches"):
        experiment = store.load("experiments", entry["experiment_id"])
        if _text(entry.get("run_id")) and entry["run_id"] not in experiment["observed_results"]:
            raise ValidationError(f"{entry['run_id']} is not a recorded run of {experiment['id']}")
    if section == "tested_methods":
        decision = experiment.get("decision")
        if not decision or decision["run_id"] != entry["run_id"]:
            raise ValidationError(
                f"{experiment['id']} has no recorded decision based on {entry['run_id']}; a method "
                "is 'tested' only once its experiment is concluded"
            )
        if entry["outcome"] != decision["outcome"]:
            raise ValidationError(
                f"outcome '{entry['outcome']}' contradicts the recorded decision '{decision['outcome']}'"
            )

    entries = store.load_knowledge(section)
    record = {"id": _next_id(entries, prefix), **entry, "added_by": by, "added_at": now_iso()}
    entries.append(record)
    store.save_knowledge(section, entries)
    return record


def propose_lesson(store, text, by, experiment_id=None) -> dict:
    """Record a lesson. It is always ``proposed``; there is no way to create it accepted."""
    if not _text(text):
        raise ValidationError("a lesson needs text")
    experiment = store.load("experiments", experiment_id) if experiment_id else None
    lessons = store.load_knowledge("lessons")
    lesson = {
        "id": _next_id(lessons, "L"),
        "text": text,
        "status": "proposed",
        "source_experiment": experiment_id,
        "proposed_by": by,
        "proposed_at": now_iso(),
        "reviewed_by": None,
        "reviewed_at": None,
        "review_note": None,
    }
    lessons.append(lesson)
    store.save_knowledge("lessons", lessons)
    if experiment is not None:
        experiment["lessons_learned"].append(lesson["id"])
        experiment["history"].append(
            {"at": lesson["proposed_at"], "action": "lesson_proposed", "by": by, "lesson_id": lesson["id"]}
        )
        store.update("experiments", experiment)
    return lesson


def review_lesson(store, lesson_id, *, accept, by, note=None) -> dict:
    if not _text(by):
        raise TransitionError("reviewing a lesson needs the name of the reviewer (--by)")
    lessons = store.load_knowledge("lessons")
    for lesson in lessons:
        if lesson["id"] == lesson_id:
            break
    else:
        raise ValidationError(f"lesson {lesson_id} not found")
    if lesson["status"] != "proposed":
        raise TransitionError(f"{lesson_id} was already {lesson['status']} by {lesson['reviewed_by']}")
    lesson.update(
        status="accepted" if accept else "rejected",
        reviewed_by=by,
        reviewed_at=now_iso(),
        review_note=note,
    )
    store.save_knowledge("lessons", lessons)
    return lesson


def lessons(store, status=None) -> list:
    return [l for l in store.load_knowledge("lessons") if status is None or l["status"] == status]


def capability_validation_history(store) -> list:
    """Every recorded status change in the catalog, oldest first."""
    events = [
        {"capability_id": manifest["id"], **event}
        for manifest in store.list_capabilities()
        for event in manifest["history"]
    ]
    return sorted(events, key=lambda event: event["at"])
