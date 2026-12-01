# rockAgent

The chassis of a reusable analytical research platform. It takes an analytical question,
works out what evidence and which capability are needed, produces an experiment proposal, and
gives a precise specification for what to build next.

It deliberately contains no analytical methods. Ten capabilities are cataloged and all are
dormant. One gets built only after an experiment that needs it has been approved, and a built
capability is not a validated one.

## Layout

| Path | Contents |
|---|---|
| `research_guide/RESEARCH_GUIDE.md` | Standing instructions for framing, design, review and interpretation |
| `research_guide/SKILL_SOURCES.md` | Which skills informed the guide, what was taken, what was excluded |
| `catalog/capabilities/` | One manifest per capability |
| `registry/` | Questions, experiments, runs, next-build specifications, knowledge |
| `src/rockagent/` | The platform code (standard library only) |
| `examples/historical_rule_similarity/` | The first worked example |
| `tests/` | Structural tests on synthetic fixtures |

## How the parts fit

- **Capability status** (`capability.py`). One lifecycle: `cataloged`, `planned`,
  `implemented_unvalidated`, `validated_limited`, `reusable`, `rejected`, `unavailable`.
  Implementation status and validation status are derived from it. Each forward step needs
  evidence: an approved experiment to be planned, a code reference to be implemented, a concluded
  real-data success to be validated, two use cases to be reusable.
- **Experiment** (`experiment.py`). A proposal (question, hypotheses, baseline, metrics,
  thresholds, stopping conditions, plan) kept apart from what happened later (runs,
  interpretation, decision). Approval by a named person freezes the proposal by hash.
- **Evidence** (`evidence.py`). A run record ties results to configuration, input fingerprints,
  code version, environment, command, logs, artifacts, evaluation records and human judgments.
  Missing items are listed; a run on synthetic data or with gaps supports nothing stronger than
  "inconclusive".
- **Recommendation** (`recommend.py`). Matches a question to the catalog, checks data readiness,
  asks only the questions needed to proceed, names the one capability needed now, and explains
  why the rest are deferred.
- **Knowledge** (`knowledge.py`). Data sources, terminology, tested methods, failed approaches,
  unresolved questions, and lessons that stay `proposed` until a named person reviews them.
- **Store** (`store.py`). JSON files. No delete, no identifier reuse, no rewriting of history,
  approved proposals, recorded results or decisions.

## Install and run

```bash
pip install -e .
```

```bash
rockagent capability list
```

Without installing, from the repository root:

```bash
PYTHONPATH=src python -m rockagent capability list
```

Commands find the platform root from the current directory. Use `--root PATH` or set
`ROCKAGENT_ROOT` to run from elsewhere. Add `--json` before the command for machine-readable
output.

## Workflow

| To | Run |
|---|---|
| Start a research question | `rockagent question start --title T --question Q --decision D --task-type TYPE` |
| Inspect or update it | `rockagent question show Q-0001`, `rockagent question update Q-0001 --from fields.json` |
| See capability recommendations | `rockagent recommend Q-0001` |
| Create an experiment proposal | `rockagent experiment propose Q-0001`, then `rockagent experiment update EXP-0001 --from proposal.json` |
| Check it | `rockagent experiment validate EXP-0001` |
| Generate a next-build specification | `rockagent next-build EXP-0001` |
| Register an approved experiment | `rockagent experiment approve EXP-0001 --by "Your Name"` |
| Record supplied execution results | `rockagent run record EXP-0001 --from results.json --by "Your Name"` |
| Record interpretation and decision | `rockagent experiment conclude EXP-0001 --from conclusion.json --by "Your Name"` |
| Stop an experiment | `rockagent experiment stop EXP-0001 --reason R --by "Your Name"` |
| Change a capability's status | `rockagent capability transition ID STATUS --by "Your Name" --reason R` |
| Propose and review lessons | `rockagent lesson propose --text T --experiment EXP-0001`, `rockagent lesson accept L-0001 --by "Your Name"` |
| Review prior experiments and lessons | `rockagent review` |

`results.json` for `run record` holds: `config`, `input_data` (each with `name`, `sha256` or
`path`, and `synthetic` stated explicitly), `code_version` (`commit`, `dirty`), `environment`,
`command`, `logs`, `artifacts`, `evaluation_records` (`metric`, `value`) and, where the
experiment requires them, `human_judgments`. Files found beside `results.json` are hashed by the
platform; other fingerprints are recorded as reported.

`conclusion.json` for `experiment conclude` holds `run_id`, `interpretation`, `limitations` and
`decision` (`outcome`: success, failure or inconclusive; `action`).

## Tests

```bash
python -m pytest
```

All fixtures are synthetic and say so. The tests check the structure of the platform; they say
nothing about whether any analytical method works.

## Known limits of version 1

- Status is tracked per capability, not per method. A validation record names the method it
  covers, but adding a second method to an already-validated capability has no modelled path yet.
- Results are supplied by whoever ran the work. The platform checks fingerprints of files it can
  see and records the rest as reported.
- Names given with `--by` are recorded, not authenticated.
- The recommendation matches task types to the catalog mechanically. Judgment about framing and
  design comes from the research guide and the person using it.
