"""File-backed record store.

Records are JSON files. The store has no delete operation, never reuses an
identifier, refuses to overwrite on create, and refuses updates that would
rewrite history, an approved proposal, recorded results or a recorded decision.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .canon import sha256_obj
from .errors import FrozenRecordError, NotFound, RockAgentError, ValidationError

RECORD_KINDS = {"questions": "Q", "experiments": "EXP", "runs": "RUN", "next_builds": "NB"}
_RECORD_ID = re.compile(r"^[A-Z]+-\d{4}$")
_NAME = re.compile(r"^[a-z][a-z0-9_]*$")


def find_root(start=None) -> Path:
    env = os.environ.get("ROCKAGENT_ROOT")
    if env:
        return Path(env)
    here = Path(start or Path.cwd()).resolve()
    for candidate in (here, *here.parents):
        if (candidate / "catalog" / "capabilities").is_dir():
            return candidate
    raise RockAgentError(
        "No platform root found: run inside the repository, pass --root, or set ROCKAGENT_ROOT."
    )


def _write(path: Path, obj, *, exclusive: bool) -> None:
    text = json.dumps(obj, indent=2, ensure_ascii=False) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if exclusive:
        with open(path, "x", encoding="utf-8") as handle:
            handle.write(text)
        return
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _is_prefix(old, new) -> bool:
    return isinstance(new, list) and new[: len(old)] == old


def _check_preserved(kind: str, old: dict, new: dict) -> None:
    rid = old["id"]
    if kind == "runs":
        raise FrozenRecordError(f"{rid}: run records are immutable; record a new run instead")
    if not _is_prefix(old.get("history", []), new.get("history")):
        raise FrozenRecordError(f"{rid}: history may only be appended to")
    if kind != "experiments":
        return
    if old.get("approval"):
        if new.get("approval") != old["approval"]:
            raise FrozenRecordError(f"{rid}: approval cannot be changed")
        if sha256_obj(new.get("proposal")) != old["approval"]["proposal_sha256"]:
            raise FrozenRecordError(f"{rid}: the proposal was frozen at approval and cannot change")
    if not _is_prefix(old.get("observed_results", []), new.get("observed_results")):
        raise FrozenRecordError(f"{rid}: recorded results cannot be removed or reordered")
    for field in ("interpretation", "decision"):
        if old.get(field) and new.get(field) != old[field]:
            raise FrozenRecordError(f"{rid}: recorded {field} cannot be rewritten")


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.catalog_dir = self.root / "catalog" / "capabilities"
        self.registry_dir = self.root / "registry"

    # --- questions, experiments, runs, next-build specifications -------------

    def _path(self, kind: str, rid: str) -> Path:
        if kind not in RECORD_KINDS:
            raise RockAgentError(f"unknown record kind: {kind}")
        if not _RECORD_ID.match(rid) or not rid.startswith(RECORD_KINDS[kind] + "-"):
            raise ValidationError(f"'{rid}' is not a valid {kind} identifier")
        return self.registry_dir / kind / f"{rid}.json"

    def next_id(self, kind: str) -> str:
        prefix = RECORD_KINDS[kind]
        folder = self.registry_dir / kind
        numbers = [
            int(p.stem.split("-")[1])
            for p in folder.glob(f"{prefix}-*.json")
            if _RECORD_ID.match(p.stem)
        ]
        return f"{prefix}-{max(numbers, default=0) + 1:04d}"

    def create(self, kind: str, record: dict) -> dict:
        record = {"id": self.next_id(kind), **{k: v for k, v in record.items() if k != "id"}}
        try:
            _write(self._path(kind, record["id"]), record, exclusive=True)
        except FileExistsError:
            raise FrozenRecordError(f"{record['id']} already exists and will not be overwritten")
        return record

    def exists(self, kind: str, rid: str) -> bool:
        try:
            return self._path(kind, rid).is_file()
        except ValidationError:
            return False

    def load(self, kind: str, rid: str) -> dict:
        path = self._path(kind, rid)
        if not path.is_file():
            raise NotFound(f"{rid} not found")
        return json.loads(path.read_text(encoding="utf-8"))

    def update(self, kind: str, record: dict) -> dict:
        _check_preserved(kind, self.load(kind, record["id"]), record)
        _write(self._path(kind, record["id"]), record, exclusive=False)
        return record

    def list(self, kind: str) -> list:
        folder = self.registry_dir / kind
        return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]

    # --- capability manifests ------------------------------------------------

    def _capability_path(self, capability_id: str) -> Path:
        if not isinstance(capability_id, str) or not _NAME.match(capability_id):
            raise ValidationError(f"'{capability_id}' is not a valid capability identifier")
        return self.catalog_dir / f"{capability_id}.json"

    def capability_exists(self, capability_id) -> bool:
        try:
            return self._capability_path(capability_id).is_file()
        except ValidationError:
            return False

    def load_capability(self, capability_id: str) -> dict:
        path = self._capability_path(capability_id)
        if not path.is_file():
            raise NotFound(f"capability '{capability_id}' is not in the catalog")
        return json.loads(path.read_text(encoding="utf-8"))

    def save_capability(self, manifest: dict) -> dict:
        path = self._capability_path(manifest["id"])
        if path.is_file():
            old = json.loads(path.read_text(encoding="utf-8"))
            if not _is_prefix(old.get("history", []), manifest.get("history")):
                raise FrozenRecordError(f"{manifest['id']}: status history may only be appended to")
        _write(path, manifest, exclusive=False)
        return manifest

    def list_capabilities(self) -> list:
        return [
            json.loads(p.read_text(encoding="utf-8")) for p in sorted(self.catalog_dir.glob("*.json"))
        ]

    # --- knowledge registry --------------------------------------------------

    def _knowledge_path(self, section: str) -> Path:
        if not _NAME.match(section):
            raise ValidationError(f"'{section}' is not a valid knowledge section")
        return self.registry_dir / "knowledge" / f"{section}.json"

    def load_knowledge(self, section: str) -> list:
        path = self._knowledge_path(section)
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else []

    def save_knowledge(self, section: str, entries: list) -> None:
        _write(self._knowledge_path(section), entries, exclusive=False)
