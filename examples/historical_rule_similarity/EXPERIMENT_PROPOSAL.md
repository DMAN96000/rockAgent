# EXP-0001: Historical compliance-rule similarity

Status: DRAFT PROPOSAL. Generated, not approved. Nothing has been executed.

## Proposal

Business question: Given a compliance rule, can a TF-IDF text-similarity ranking put genuinely related historical rules in its top five results often enough, and misleading ones rarely enough, to be useful to an analyst as a starting shortlist?
Decision supported: Whether to offer analysts a text-similarity shortlist of historical rules, built on the TF-IDF baseline, or to stop and redesign before investing further. Inferred from the brief; to be confirmed by the owner.

### Available data
- historical_compliance_rules [assumed]: The body of current and historical compliance rules to search. Not inspected: its location, format, size and field names are unknown. Fields: rule_id (required): stable unique identifier, rule_text (required): full text of the rule, effective_date (wanted): to restrict results to rules earlier than the query, status (wanted): active, superseded or retired, category or topic (wanted): to stratify the evaluation sample, superseded_by or amends (optional): known links between rules, source or jurisdiction (optional).

### Unavailable data
- Existing relevance labels: No labelled pairs of similar rules are known to exist. Relevance has to be judged by people for this experiment, and recall cannot be measured.
- Records of which historical rules analysts actually consulted: There is no behavioural evidence of usefulness, so the evaluation rests on expert judgment alone.

### Data limitations
- The rule data has not been inspected. Every field listed is an assumption until the extract is profiled.
- Recall is not measured. The experiment can show whether the top five results are good; it cannot show that relevant rules are not being missed.
- Judgments come from a small number of experts and reflect their view of relevance.
- A result on this corpus says nothing about other document types.

### Assumptions
- The task is retrieval of similar historical rules for reuse of earlier analysis, not de-duplication or change tracking.
- Rule text is machine-readable, mostly in one language, with one record and one stable identifier per rule.
- Experts can judge about 200 query and result pairs, with a second expert judging one pair in five.
- A person reviews every shortlist; no action is taken automatically on a match.
- If rules carry an effective date, 'historical' means dated before the query rule.

### Hypotheses
- H1: TF-IDF cosine similarity over rule text returns mostly relevant historical rules: mean Precision@5 is at least 0.60. Falsified if: Mean Precision@5 is below 0.40.
- H2: Lexical similarity rarely returns a rule that looks like precedent but would mislead: the misleading-match rate is at most 0.10. Falsified if: The misleading-match rate is above 0.20.

### Baseline
TF-IDF with cosine similarity (information_retrieval): Each rule becomes a TF-IDF weighted vector of its unigrams (lower-cased, English stop words removed, sublinear term frequency, smoothed inverse document frequency, L2-normalised), fitted on the whole corpus. For each query rule every other eligible rule is scored by cosine similarity and the five highest are returned. There is no trivial method below this that a sceptical reader would accept as a fair attempt at text similarity.

### Candidate methods
- [baseline] TF-IDF with cosine similarity (information_retrieval): Simplest credible method, deterministic, explainable term by term, no model download and no data leaving the environment.
- [deferred] BM25 ranking (information_retrieval): Would address length bias. Deferred until error analysis shows length bias is a real cause of failure.
- [deferred] Dense sentence embeddings (information_retrieval): Would address vocabulary mismatch. Deferred until error analysis shows relevant rules are missed because of wording, and until a model is approved for use on rule text.
- [deferred] Hybrid retrieval and cross-encoder re-ranking (information_retrieval): Only meaningful once a dense method has been evaluated. Deferred.
- [deferred] Metadata-filtered retrieval (information_retrieval): Would remove superseded or out-of-scope rules. Deferred until the metadata is known to exist and misleading matches are shown to come from it.
- [excluded] Similarity judged by a hosted language model (information_retrieval): Sends rule text to an external service and cannot be reproduced exactly. Excluded for this experiment.

### Evaluation set
40 query rules, each with its top five retrieved historical rules: 200 query and result pairs judged by subject-matter experts.
Size: 40. Construction: Drawn at random with a recorded seed, stratified by rule category and period if those fields exist, from rules that have at least five eligible candidates. The list of query identifiers is saved and fingerprinted before any retrieval is run, and is not changed afterwards. If per-query Precision@5 has a standard deviation near 0.3, which is an assumption, 40 queries give a 95% interval on the mean of about plus or minus 0.09, narrow enough to separate the success threshold from the failure threshold.
Human judgments required: True. Each pair gets exactly one label. relevant: the historical rule addresses the same obligation or subject as the query, and an analyst would use it as precedent. partially_relevant: related topic, but not the same obligation. not_relevant: unrelated. misleading: looks like precedent on the surface, but treating it as precedent would lead to a wrong conclusion, for example an opposite requirement, a different scope or entity type, or a superseded rule whose requirement has materially changed. Judges see the two rule texts only. Rank, similarity score and method are hidden, and pairs are presented in shuffled order. One expert judges all 200 pairs; a second expert independently judges a random 40 of them. Agreement is reported as Cohen's kappa on relevant versus not relevant. The first judge's labels are used for the metrics. The written label definitions are agreed with the judges before judging starts.

### Metrics
- precision_at_5 (higher_is_better): For each query, the number of its top five results labelled relevant, divided by 5. The metric is the mean over all evaluated queries. partially_relevant counts as not relevant. Reported with a 95% bootstrap interval resampled over queries.
- misleading_match_rate (lower_is_better): The number of top-five results labelled misleading, over all evaluated queries, divided by 5 times the number of evaluated queries. Reported with a 95% bootstrap interval resampled over queries.
- lenient_precision_at_5 (higher_is_better): As Precision@5, but counting both relevant and partially_relevant. Secondary: shows how much of the shortfall is near misses.
- queries_with_misleading_match (lower_is_better): The share of evaluated queries with at least one top-five result labelled misleading. Secondary: how often an analyst would meet a misleading result.
- judge_agreement_kappa (higher_is_better): Cohen's kappa between the two judges on the double-judged pairs, with labels collapsed to relevant versus not relevant.

### Success thresholds (all must hold)
- precision_at_5 >= 0.6
- misleading_match_rate <= 0.1

### Failure thresholds (any one triggers failure)
- precision_at_5 < 0.4
- misleading_match_rate > 0.2

### Stopping conditions
- Before building: stop if rule text is not available in machine-readable form with a stable identifier, or if no expert is available to judge.
- Before retrieval: stop if fewer than 40 rules have five eligible candidates. A smaller run may proceed only as a pilot, and a pilot cannot validate the capability.
- During judging: if Cohen's kappa on the double-judged pairs is below 0.40, pause, revise the label definitions with the judges once, and re-judge. If it is still below 0.40, stop: relevance is not yet defined well enough to measure.
- After scoring, failure: stop work on TF-IDF. Record it as a failed approach, categorise every non-relevant and misleading result by cause, and propose a different method only if those causes point to one.
- After scoring, success: stop. Do not build an advanced method. The next step is a decision on use, and a recall check if completeness matters.
- After scoring, in between: the result is inconclusive. Do the same error analysis, then decide whether a larger evaluation set or a specific change is justified. Do not move the thresholds.

### Capability requirements
- information_retrieval: Provides the baseline: TF-IDF retrieval, the blind judgment sheet and the scoring of judgments into the two primary metrics.

### Execution plan
1. Inspect the rule extract by hand and record, as observed facts, which fields exist, how many rules there are and how many have text. Update the question's data-readiness entries. No analysis capability is built for this step.
2. The owner confirms the decision, the label definitions and the thresholds, then approves the experiment.
3. Build the TF-IDF baseline module to the next-build specification. It is then implemented_unvalidated.
4. Draw the 40 query rules with a recorded seed, save the list and fingerprint it.
5. Run retrieve to produce the results and the blind judgment sheet.
6. Experts label all 200 pairs; a second expert labels 40 of them.
7. Run score to produce the metrics and the run record.
8. Record the run with 'rockagent run record'.
9. Read every non-relevant and misleading result and assign a cause to each.
10. The owner records the interpretation and decision with 'rockagent experiment conclude', and reviews any proposed lessons.

## Observed results
None recorded. Any figure quoted for this experiment is not a result.

## Interpretation
None recorded.

## Limitations
- (none)

## Decision
None recorded.

## Lessons learned
- (none)

Recommended next build: NB-0001
