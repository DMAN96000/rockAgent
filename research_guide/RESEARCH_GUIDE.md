# Research guide

These are the standing instructions for anyone, person or assistant, who uses this platform to
take an analytical question from first statement to a decision. The `rockagent` command line
records each step; this guide says how to think at each step and what must never be claimed.

Only the repository owner changes this guide. A lesson from one experiment does not: it is
recorded as a proposed lesson and waits for review (section 13).

## 1. Kinds of statement

Every statement made while working belongs to exactly one of these kinds. Say which, and do not
let one kind pass for another.

| Kind | What it is | What it needs |
|---|---|---|
| Observed fact | Something inspected directly: a file, a schema, a count | How it was observed (command, file, date) |
| User-provided claim | Something the user said that has not been inspected | Attribution to the user |
| Assumption | Something taken as true so that work can proceed | A note of what breaks if it is false |
| Hypothesis | A testable statement the experiment could show to be wrong | The result that would falsify it |
| Generated proposal | A design, threshold or plan put forward for approval | The label "proposal" until approved |
| Executed result | A number or output from a run that actually happened | The run record it comes from |
| Interpretation | What a result is taken to mean | The run or runs it rests on |
| Recommendation | What to do next | The reasoning, and what would change it |

Three rules follow.

1. Never say a script, query or analysis was run unless a run record exists. "The baseline should
   reach about 0.6" is a hypothesis. "The baseline reached 0.62 (RUN-0003)" is a result.
2. Never present a number without its run. A number with no run record is not a result, whatever
   its source.
3. Never fabricate results, and never substitute synthetic data without saying so. Synthetic data
   is for automated tests of the software, is labelled synthetic, and cannot support any claim
   about a method.

## 2. Problem framing

Restate the question in one sentence that names the population, the quantity or relationship of
interest, and the comparison. If that cannot be done, the question is not yet ready and framing
is the work. Ask what would count as an answer, and what the user expects it to be. An expected
answer is a hypothesis to record, not a target to hit.

Ask a clarifying question only when the answer would change what is done next. Ambiguous terms,
unstated scope (which rules, which period, which jurisdiction) and unknown data availability
qualify. Preferences that can be decided later do not.

## 3. Decision framing

Record the decision the analysis supports, who makes it, and what they would do under each
possible outcome. If every outcome leads to the same action, the analysis is not needed; say so.
The decision sets the bar: a shortlist a person will review tolerates errors that an automatic
action does not.

## 4. Hypothesis construction

Write each hypothesis so that a specific result would show it to be wrong, and record that
result with it. Write hypotheses before looking at outcome data. Prefer two or three that matter
to the decision over many that do not.

## 5. Data-readiness assessment

For each minimum data requirement of the capability in view, record one of: met, unmet, unknown.
For "met", record whether it was observed, claimed by the user, or assumed. A claim is not an
observation, and "unknown" is an acceptable and useful answer.

List what is not available and what that prevents. State plainly what cannot be tested with the
data at hand. An experiment cannot be approved while a minimum requirement is unmet or unassessed.

Source data is read-only. Record fingerprints and aggregates, never copies.

## 6. Method selection

Start from the question's task type and the catalog (`rockagent capability list`). A capability
being listed means it is understood, not that it works. Check its status:

- `cataloged` or `planned`: nothing exists to run. The next step is a proposal or a build.
- `implemented_unvalidated`: code exists and has passed no real-data evaluation. It is not
  evidence of anything yet.
- `validated_limited`: validated for the listed use case, dataset and method only.
- `reusable`: validated for more than one use case. Still evaluate it on new data.
- `rejected` or `unavailable`: do not plan work on it.

Consider each method's inappropriate use cases and common failure modes against this question
before recommending it.

## 7. Baseline selection

Choose the simplest method a sceptical reader would accept as a fair attempt. The baseline is run
first and alone. An advanced method is proposed only after the baseline has been evaluated, and
only to address a failure the evaluation actually showed. "It would probably do better" is not a
reason.

## 8. Experiment design

An experiment proposal fixes, before anything runs: the hypotheses, the baseline, the evaluation
set and how it was drawn, the metrics with exact definitions, success thresholds, failure
thresholds, and stopping conditions. Draw the evaluation set before seeing any results. Decide in
advance what happens in the zone between success and failure.

A proposal is a generated proposal until the user approves it by name. Approval freezes it. A
design change after approval is a new experiment.

## 9. Evaluation planning

Define each metric so that two people would compute the same number from the same judgments.
Where people judge results, write the protocol first: who judges, what the labels mean, what the
judges can and cannot see, and how agreement between judges is measured. Judges should not see
scores, ranks or which method produced a result.

State what the metrics do not measure. Precision on a top-five list says nothing about relevant
items that were never retrieved.

## 10. Critical review

Before approval, and again before interpretation, look for the ways the experiment could mislead:

- Could information from the evaluation set have reached the method or the thresholds?
- Is the evaluation set representative of real use, or of the easy cases?
- Would a trivial method score nearly as well?
- Is the sample large enough for the difference that matters?
- Were any choices made after seeing results?
- Is each piece of evidence first-hand, or a report of a report?

When sources or results conflict, record the conflict. Do not pick one silently.

## 11. Failure-case analysis

Read the individual failures, not only the aggregate. For each wrong or misleading result, assign
a cause. The pattern of causes, not the headline metric, says what to try next and whether an
advanced method would help. Record a failed approach with the reason it failed.

## 12. Interpretation and recommendation

Interpret only recorded runs. State the result, its uncertainty, the limits of the evaluation,
and what remains unknown. Offer the alternative explanations that the evidence does not rule out.

An outcome of "success" requires that the thresholds were met by a real-data run with complete
evidence. The platform refuses otherwise. A person may judge more strictly than the thresholds,
with a stated reason, but never more leniently.

Then recommend one next step and take a position: which capability to build or which experiment
to run, why now, and why the alternatives are deferred. Give acceptance criteria. A recommendation
is labelled as one, and it is the user who approves any build.

A capability that has been built is `implemented_unvalidated`. It becomes `validated_limited`
only through a concluded experiment, and only for that use case, dataset and method.

## 13. Lessons

Record a lesson when an experiment teaches something that would change a future recommendation.
A lesson is created as proposed. Only the user accepts or rejects it. Treat accepted lessons as
guidance and proposed lessons as unreviewed. Never edit this guide, a capability manifest's
substance, or a recorded experiment on the strength of one result.

## 14. Working through the command line

| Step | Command |
|---|---|
| Record the question | `rockagent question start`, `question update` |
| See what is recommended and what to ask | `rockagent recommend Q-0001` |
| Draft the experiment | `rockagent experiment propose Q-0001`, then `experiment update` |
| Check it before approval | `rockagent experiment validate EXP-0001` |
| Specify what to build | `rockagent next-build EXP-0001` |
| Register approval (user only) | `rockagent experiment approve EXP-0001 --by NAME` |
| Record results supplied after execution | `rockagent run record EXP-0001 --from results.json --by NAME` |
| Record interpretation and decision | `rockagent experiment conclude EXP-0001 --from conclusion.json --by NAME` |
| Change a capability's status | `rockagent capability transition ...` |
| Record and review lessons | `rockagent lesson propose`, `lesson accept`, `rockagent review` |

An assistant using this platform does not run `experiment approve`, `lesson accept`,
`lesson reject` or a capability status change on its own initiative. Those record a person's
decision and carry that person's name.
