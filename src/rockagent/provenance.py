"""Statement kinds the research layer must keep apart."""

from __future__ import annotations

STATEMENT_KINDS = (
    "observed_fact",
    "user_claim",
    "assumption",
    "hypothesis",
    "generated_proposal",
    "executed_result",
    "interpretation",
    "recommendation",
)

DATA_PROVENANCE = ("observed", "user_claimed", "assumed")


def validate_statement(statement, store=None) -> list:
    """Return problems with one statement.

    An observed fact must say how it was observed. An executed result must point
    at a recorded run; without one it is a claim, not a result.
    """
    if not isinstance(statement, dict):
        return ["statement must be an object with 'kind' and 'text'"]
    problems = []
    kind = statement.get("kind")
    if kind not in STATEMENT_KINDS:
        problems.append(f"statement kind '{kind}' is not one of {', '.join(STATEMENT_KINDS)}")
    if not isinstance(statement.get("text"), str) or not statement["text"].strip():
        problems.append("statement needs non-empty 'text'")
    if kind == "observed_fact" and not str(statement.get("source", "")).strip():
        problems.append("an observed_fact needs a 'source' saying how it was observed")
    if kind == "executed_result":
        run_id = statement.get("run_id")
        if not run_id:
            problems.append("an executed_result needs the 'run_id' of a recorded run")
        elif store is not None and not store.exists("runs", run_id):
            problems.append(f"executed_result cites {run_id}, which is not a recorded run")
    return problems
