# NB-0001: next-build specification for EXP-0001

Experiment: Historical compliance-rule similarity (status: draft)
NOT IN EFFECT. The experiment has not been approved. This is a generated proposal; build nothing until it is.

## Information retrieval and text similarity (information_retrieval)

Current status: cataloged (implementation: not_implemented, validation: not_validated)
Why it is needed: Provides the baseline: TF-IDF retrieval, the blind judgment sheet and the scoring of judgments into the two primary metrics.
Instruction: Build nothing yet. This specification takes effect when the experiment is approved.
Step: Baseline retrieval and scoring
A retrieval step that ranks the corpus for each query with TF-IDF and cosine similarity, and a scoring step that turns completed human judgments into the experiment's metrics.
Method: TF-IDF with cosine similarity
Status after build: implemented_unvalidated

### Module
src/rockagent/capabilities/information_retrieval/tfidf_baseline.py, in a new 'capabilities' package. It is the first execution module in the repository.

### Interface
- python -m rockagent.capabilities.information_retrieval.tfidf_baseline retrieve --config CONFIG.json --out OUT_DIR
- python -m rockagent.capabilities.information_retrieval.tfidf_baseline score --config CONFIG.json --results OUT_DIR/results.csv --judgments JUDGMENTS.csv --out OUT_DIR

### Inputs
- Corpus file (CSV or JSON lines), opened read-only. Field names come from the configuration: identifier and text are required; effective date and status are optional.
- Query list: a text file of rule identifiers, one per line, fixed before retrieval.
- For scoring: the completed judgment sheet, with exactly one label per query and result pair.

### Configuration
- corpus_path, query_ids_path, id_field, text_field, and optionally date_field and status_field
- top_k: 5
- Text normalisation: Unicode NFKC, lower-case, tokens of two or more letters or digits
- Stop words: the English list built into scikit-learn, with the library version recorded
- Vectoriser: unigrams, sublinear term frequency, smoothed inverse document frequency, L2 normalisation, fitted on the whole corpus
- Candidate filter: exclude the query itself; exclude rules whose normalised text is identical to the query's; if date_field is set, keep only rules dated before the query
- Random seed, used for shuffling the judgment sheet and for the bootstrap
- Bootstrap resamples: 2000

### Behaviour
- retrieve: for each query, score every eligible rule by cosine similarity and keep the top k. Ties are broken by rule identifier so that the output is deterministic.
- retrieve: a query with fewer than k eligible candidates is reported and left out of the metrics. Results are never padded.
- retrieve: rules excluded as exact duplicates of a query are listed in their own file, because duplicates are a finding in their own right.
- score: refuses to run unless every pair in the results has exactly one valid label.
- score: computes each metric exactly as defined in this proposal, with a 95% bootstrap interval resampled over queries.

### Outputs
- results.csv: query_id, rank, candidate_id, cosine_score
- judgment_sheet.csv: pair_id, query_id, query_text, candidate_id, candidate_text, label (empty). Rows are shuffled; rank and score are left out.
- excluded_duplicates.csv and skipped_queries.csv
- metrics.json: each metric with its value, interval and number of queries
- run_record.json in the format 'rockagent run record' accepts: fingerprints of the corpus, query list, judgment file, log and outputs; the git commit; Python and dependency versions; the exact command
- run.log

### Tests
- All fixtures are small synthetic corpora, stored under tests/fixtures with SYNTHETIC in the file name and in a header line.
- No test reads real rule data.

### Out of scope
- BM25, embeddings, hybrid retrieval, re-ranking and any vector index.
- A user interface for judging: judges fill in the CSV.
- Any service, API or scheduled job.
- Changes to the platform chassis beyond adding this module.

### Open decisions
- Whether scikit-learn may be installed where the rule data is held. If not, the same behaviour is implemented with the standard library and the configuration records that.
- The corpus file format and the real field names, unknown until the extract is inspected.
- Whether rules carry an effective date, which decides whether the date filter is used.

### Dependencies
- scikit-learn (TfidfVectorizer, cosine similarity), or a standard-library implementation if scikit-learn is not permitted.

### Security and approval
- Source data is read-only and stays where it is; only fingerprints and aggregate results enter the registry.
- Any new third-party dependency needs your approval and a licence check before installation.
- Document text may be confidential: it must not be sent to any external service.
- Pretrained models and any hosted embedding API need explicit approval and a licence review before use.

### Acceptance criteria
- For every query, returns exactly k ranked results with scores, never including the query itself.
- Produces a judgment sheet that hides scores and ranks from judges.
- Computes each metric exactly as defined in the experiment proposal.
- On a synthetic fixture, a query never appears in its own results, and a rule with identical text is listed as an excluded duplicate.
- On a synthetic fixture built with known near-copies, each near-copy is ranked first for its source rule.
- Running retrieve twice with the same configuration and data produces byte-identical results.csv.
- The judgment sheet has no rank or score column, and its row order does not follow rank.
- score reproduces hand-computed Precision@5 and misleading-match rate on a synthetic judgment file.
- score refuses a judgment file with a missing or unrecognised label.
- The corpus file's fingerprint and modification time are unchanged after both commands.
- Source data is opened read-only and is never modified, moved or copied into the repository.
- Given the same configuration and the same input data, the output is identical.
- Each execution emits a run-record JSON that 'rockagent run record' accepts with evidence_status 'complete': configuration, input fingerprints, code commit, dependency versions, command, logs, artifacts and evaluation records.
- Automated tests use synthetic fixtures only, each labelled synthetic, and assert that a run on them is recorded with data_kind 'synthetic'.
- Only the baseline method is implemented. No interface, option or dependency is added for a deferred method.
- After the build the capability is 'implemented_unvalidated'. Nothing in code, documentation or output may describe it as validated.

## Metrics the build must compute
- precision_at_5: For each query, the number of its top five results labelled relevant, divided by 5. The metric is the mean over all evaluated queries. partially_relevant counts as not relevant. Reported with a 95% bootstrap interval resampled over queries.
- misleading_match_rate: The number of top-five results labelled misleading, over all evaluated queries, divided by 5 times the number of evaluated queries. Reported with a 95% bootstrap interval resampled over queries.
- lenient_precision_at_5: As Precision@5, but counting both relevant and partially_relevant. Secondary: shows how much of the shortfall is near misses.
- queries_with_misleading_match: The share of evaluated queries with at least one top-five result labelled misleading. Secondary: how often an analyst would meet a misleading result.
- judge_agreement_kappa: Cohen's kappa between the two judges on the double-judged pairs, with labels collapsed to relevant versus not relevant.

## Thresholds the evaluation will be judged against
- success: precision_at_5 >= 0.6
- success: misleading_match_rate <= 0.1
- failure: precision_at_5 < 0.4
- failure: misleading_match_rate > 0.2

## Deferred methods (do not build)
- BM25 ranking: Would address length bias. Deferred until error analysis shows length bias is a real cause of failure.
- Dense sentence embeddings: Would address vocabulary mismatch. Deferred until error analysis shows relevant rules are missed because of wording, and until a model is approved for use on rule text.
- Hybrid retrieval and cross-encoder re-ranking: Only meaningful once a dense method has been evaluated. Deferred.
- Metadata-filtered retrieval: Would remove superseded or out-of-scope rules. Deferred until the metadata is known to exist and misleading matches are shown to come from it.
- Similarity judged by a hosted language model: Sends rule text to an external service and cannot be reproduced exactly. Excluded for this experiment.

## Deferred capabilities (do not build)
- clustering_classification [cataloged]
- exploratory_data_analysis [cataloged]
- graph_network_analysis [cataloged]
- optimization [cataloged]
- reproducibility_review [cataloged]
- simulation [cataloged]
- statistical_analysis [cataloged]
- time_series_analysis [cataloged]
- visualization_reporting [cataloged]
