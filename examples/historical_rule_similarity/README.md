# Worked example: historical compliance-rule similarity

This is the first question taken through the platform. It was produced with the command line
only, to show that the workflow yields a rigorous proposal and a precise next-build
specification. Nothing was executed and no data was inspected: every figure in it is a
proposed threshold, not a result.

| File | What it is |
|---|---|
| `question_details.json` | Statements, data description and constraints added to the question |
| `proposal.json` | The full experiment proposal, as written |
| `EXPERIMENT_PROPOSAL.md` | `rockagent experiment show EXP-0001` |
| `APPROVAL_CHECK.md` | `rockagent experiment validate EXP-0001` |
| `NEXT_BUILD_SPEC.md` | `rockagent next-build NB-0001` |

The three Markdown files are snapshots. The records of truth are `registry/questions/Q-0001.json`,
`registry/experiments/EXP-0001.json` and `registry/next_builds/NB-0001.json`.

## How it was produced

```bash
rockagent question start --title "Historical compliance-rule similarity" --question "..." --decision "..." --task-type similarity_retrieval
rockagent question update Q-0001 --from examples/historical_rule_similarity/question_details.json
rockagent recommend Q-0001
rockagent experiment propose Q-0001
rockagent experiment update EXP-0001 --from examples/historical_rule_similarity/proposal.json
rockagent experiment validate EXP-0001
rockagent next-build EXP-0001
```

## What it needs from you before it can be approved

The proposal is complete, but the platform will not let it be approved yet: the three minimum
data requirements have not been assessed. Record what you know, for example:

```json
{
  "requirement_status": {
    "information_retrieval.document_corpus": {"status": "met", "provenance": "user_claimed", "note": "about 4,000 rules in the policy database"},
    "information_retrieval.query_set": {"status": "met", "provenance": "user_claimed"},
    "information_retrieval.relevance_judgments": {"status": "unmet", "note": "no reviewer time before March"}
  }
}
```

```bash
rockagent question update Q-0001 --from my_answers.json --by "Your Name"
rockagent experiment validate EXP-0001
rockagent experiment approve EXP-0001 --by "Your Name"
```

The counts and dates in that JSON are placeholders showing the format, not facts.
