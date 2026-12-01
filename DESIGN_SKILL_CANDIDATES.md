I have attached WORK_COPILOT_PROMPT.md. Use it as strategic context.

I want you to build the initial chassis of a reusable analytical research platform.

This is not merely a single historical-rule-similarity experiment. However, it is also not a request to fully implement every conceivable analytical method.

The intended design is:

1. Build a strong research-guidance and experimental-brainstorming layer now.
2. Catalog the analytical capabilities that the platform may eventually use.
3. Give each capability explicit activation criteria, data requirements, evaluation methods, dependencies, risks, and an implementation path.
4. Leave most execution capabilities dormant until an actual experiment establishes the need for them.
5. Let the research-guidance layer recommend what should be implemented next.
6. Implement new execution capabilities incrementally after I approve the recommendation.
7. Preserve experiment results and lessons so future recommendations improve.

The platform should help me determine:

- what question I am actually trying to answer;
- what business decision the analysis supports;
- what data is available;
- what cannot be tested with the available data;
- which assumptions are being made;
- which analytical methods are appropriate;
- what the simplest credible baseline is;
- how success and failure should be evaluated;
- what experiment should be performed;
- what capability must be built to perform it;
- what I need to understand to defend the result;
- what should be built next after reviewing the evidence.

IMPORTANT DISTINCTION

Build the platform chassis, capability catalog, research instructions, experiment registry, evidence model, and recommendation workflow now.

Do not fully implement every analytical capability now.

A capability may have one of these statuses:

- cataloged: understood conceptually but not implemented;
- planned: selected for an approved experiment;
- implemented_unvalidated: code exists but has not passed real-data evaluation;
- validated_limited: validated for a specific use case and dataset;
- reusable: demonstrated across more than one suitable use case;
- rejected: tested and found unsuitable;
- unavailable: blocked by data, approval, dependency, or environment constraints.

The platform must never equate "code exists" with "method is validated."

PHASE 1: INSPECT BEFORE DESIGNING

Inspect:

- the current repository;
- WORK_COPILOT_PROMPT.md;
- existing RockFlow components that may be reusable;
- available skill repositories and instruction files;
- existing tests and project conventions;
- environment and dependency constraints.

Report:

- what is reusable;
- what should remain separate;
- which skills genuinely improve research guidance;
- which skills depend on unavailable tools or services;
- conflicting instructions;
- security, licensing, and platform concerns;
- assumptions you cannot verify.

Do not modify files until the inspection and proposed file-level plan are complete.

PHASE 2: PLATFORM CHASSIS

Create a lightweight structure containing:

1. Research guide

Persistent instructions for:

- problem framing;
- decision framing;
- hypothesis construction;
- data-readiness assessment;
- method selection;
- baseline selection;
- experiment design;
- evaluation planning;
- critical review;
- failure-case analysis;
- interpretation;
- recommendation of the next capability to build.

The research guide must distinguish:

- observed facts;
- user-provided claims;
- assumptions;
- hypotheses;
- generated proposals;
- executed results;
- interpretations;
- recommendations.

It must not claim scripts were run unless execution evidence exists.

2. Capability catalog

Create capability manifests for a restrained initial set:

- exploratory data analysis;
- information retrieval;
- statistical analysis;
- clustering and classification;
- time-series analysis;
- graph/network analysis;
- optimization;
- simulation;
- visualization and reporting;
- reproducibility and scientific review.

For each capability, record:

- identifier;
- name;
- purpose;
- appropriate use cases;
- inappropriate use cases;
- minimum data requirements;
- optional data;
- baseline method;
- possible advanced methods;
- evaluation metrics;
- common failure modes;
- required dependencies;
- environment assumptions;
- security or approval considerations;
- implementation status;
- validation status;
- implementation sequence;
- related skills;
- evidence required before activation.

Do not create working implementations merely to fill the folders.

3. Experiment model

Create a reusable experiment specification containing:

- business question;
- decision supported;
- available data;
- unavailable data;
- data limitations;
- hypotheses;
- baseline;
- candidate methods;
- evaluation set;
- metrics;
- success thresholds;
- failure thresholds;
- stopping conditions;
- capability requirements;
- execution plan;
- observed results;
- interpretation;
- limitations;
- decision;
- lessons learned;
- recommended next build.

4. Evidence and run model

Every claim about an experiment must be traceable to:

- its experiment configuration;
- input-data fingerprint;
- code version;
- dependency environment;
- execution command;
- logs;
- produced artifacts;
- evaluation records;
- human judgments where applicable.

Source data must be treated as read-only.

Never fabricate results or silently substitute synthetic data. Synthetic fixtures may be used for automated tests only and must be clearly labeled.

5. Recommendation workflow

Implement a structured workflow that can:

- accept a research question;
- ask only necessary clarifying questions;
- assess data readiness;
- identify candidate methods;
- select the simplest credible baseline;
- identify the required capability;
- check its implementation and validation status;
- produce an experiment proposal;
- recommend the exact next capability to implement;
- provide acceptance criteria for that implementation.

The recommendation must explain why the capability is needed now and why other capabilities are deferred.

6. Knowledge and learning registry

Provide structured storage for:

- known data sources;
- domain terminology;
- tested methods;
- failed approaches;
- reusable lessons;
- unresolved questions;
- capability-validation history.

Do not make the system autonomously rewrite its governing instructions based on one result. New lessons must be recorded as proposed lessons until reviewed or explicitly accepted.

PHASE 3: MINIMAL WORKING INTERFACE

Provide a simple command-line or conversational entry point.

The Version 1 interaction should support:

- start a research question;
- inspect or update the question;
- create an experiment proposal;
- inspect capability recommendations;
- register an approved experiment;
- record manually supplied execution results;
- generate a next-build specification;
- review prior experiments and lessons.

Do not build a web dashboard unless one already exists and can be adapted with minimal work.

PHASE 4: SKILL INTEGRATION

Inspect available skills and select only skills that materially support:

- research planning;
- exploratory data analysis;
- scientific critical thinking;
- experimental design;
- evaluation;
- reproducibility;
- visualization;
- clear analytical explanation.

Do not concatenate entire skill files.

For each selected skill:

- identify the exact source;
- distinguish instruction-only guidance from executable dependencies;
- extract only applicable instructions;
- resolve conflicting guidance explicitly;
- document what was excluded;
- identify licensing and security-review requirements.

Skills should inform capability manifests and research behavior. They must not be treated as validated analytical implementations.

PHASE 5: INITIAL USE CASE

Use historical compliance-rule similarity as the first worked example unless repository or data inspection establishes that it is infeasible.

For this phase:

- construct the complete experiment proposal;
- identify the required data fields;
- define a TF-IDF and cosine-similarity baseline;
- define human relevance judgments;
- define Precision@5 and misleading-match rate;
- define success, failure, and stopping conditions;
- generate the exact specification for the execution module that would need to be built next.

Do not implement the complete similarity engine unless it is necessary to prove the platform workflow or I explicitly approve its implementation.

The purpose of the initial use case is to prove that the platform can guide a real experiment and produce a precise next-build recommendation.

ARCHITECTURAL BOUNDARIES

Do not build:

- a large web application;
- a generalized multi-agent framework;
- autonomous background execution;
- automatic execution of downloaded third-party code;
- a vector database without demonstrated need;
- an LLM abstraction layer without demonstrated need;
- a plugin system designed around hypothetical integrations;
- production deployment;
- uncontrolled self-modification;
- automatic acceptance of generated lessons;
- complex workflow orchestration duplicated from RockFlow.

You may create clear extension points, manifests, schemas, protocols, and interfaces where they serve the current guidance workflow. Do not create speculative implementation layers behind those interfaces.

TESTING

Add tests for:

- capability-status transitions;
- experiment-schema validation;
- separation of proposals from executed results;
- prevention of false validation claims;
- run and evidence registration;
- reproducible configuration serialization;
- next-build recommendation output;
- handling unavailable data;
- handling an unimplemented capability;
- preserving prior experiment records.

Use synthetic data only for structural tests and label it accordingly.

DELIVERY

At completion provide:

1. Architecture summary.
2. Files created and modified.
3. Exact usage commands.
4. Test commands and results.
5. Capability catalog summary.
6. Skills used and excluded.
7. Initial historical-similarity experiment proposal.
8. Exact next-build specification.
9. Confirmed facts versus unresolved assumptions.
10. Deliberately deferred capabilities.
11. Risks and failure modes.
12. A recommendation for the first capability I should approve for implementation.

The most important outcome is not the number of files or methods cataloged.

The platform succeeds if it can take a real analytical question, determine what evidence and capability are required, produce a rigorous experiment proposal, and give me a precise, restrained specification for what should be built next.