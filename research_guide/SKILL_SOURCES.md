# Skill sources

Skills were inspected on 2026-12-01 in the environment where this chassis was built: the skill
directories under `/mnt/skills/public`, `/mnt/skills/examples` and `~/.claude/skills`, and the
built-in skills listed by Claude Code. None of them is a scientific-analysis skill. There is no
skill for exploratory data analysis, statistics, experimental design or reproducibility among
them, so most of the research guide is written from first principles rather than extracted.

Skills inform the research guide and the capability manifests. No skill is a validated analytical
implementation, and no skill code is executed by this platform.

## Used

### deep-research

- Source: `/mnt/skills/examples/deep-research/` (`SKILL.md`, `references/researcher.md`,
  `references/report-writer.md`), published by Anthropic.
- Type: instruction-only. Its executable dependencies are a subagent tool and web search, neither
  of which this platform uses.
- Licence: no licence file ships in the skill directory, so its terms are unverified. Only ideas
  were taken, restated in this repository's own words. No text was copied. Review the licence
  before reusing any of its wording.

Extracted, and where it went:

| Idea in the skill | Where it appears here |
|---|---|
| Ask follow-up questions only when the answer would change how the work is done | Research guide section 2; `clarifying_questions` in the recommendation workflow |
| Before recording a finding, ask whether it is confirmed fact or speculation, and whether the source is original | Research guide sections 1 and 10; `observed` versus `user_claimed` versus `assumed` provenance |
| When sources conflict, say so; when information is missing or unreliable, say that too | Research guide sections 5 and 10; the `unknown` requirement status and `unavailable_data` |
| Keep cited findings, inferences and gaps in separate sections | The statement kinds in research guide section 1; separate proposal, results and interpretation in the experiment record |
| State what is uncertain or unknown, and consider alternative explanations | Research guide section 12 |
| Come to a conclusion instead of surveying options | Research guide section 12, for recommendations only |

Excluded: the coordinator and subagent workflow, web-search procedure, tool-call budgets, folder
and title conventions, the report template, length rules and citation format. None of these
serves an experiment registry.

Conflict resolved: the skill tells the writer to take positions and reach conclusions about what
is true. The platform forbids any claim beyond recorded evidence. Resolution: take a position in
a recommendation, which is labelled as one and gives its reasoning; never in an executed result
or its interpretation, which may say only what the run supports.

## Considered and deferred

| Skill | Source | Why deferred |
|---|---|---|
| dataviz | Claude Code built-in (no file on disk) | Relevant to the visualization capability, which is dormant. Only its description was read. Extract when that capability is activated. Includes a runnable palette validator, which would need review before use. |
| xlsx | `/mnt/skills/public/xlsx/`, Apache-2.0 | Relevant if source data arrives as spreadsheets. Depends on openpyxl and pandas. Listed as a related skill of exploratory data analysis; nothing extracted. |

## Excluded

| Skill | Source | Why excluded |
|---|---|---|
| skill-creator | `/mnt/skills/examples/skill-creator/`, Apache-2.0 | Its evaluation and benchmarking loop measures prompts and skills, not analytical methods. Ships executable scripts and an eval viewer. |
| doc-coauthoring | `/mnt/skills/examples/doc-coauthoring/`, no licence file | Document-drafting workflow. Its reader-testing step relies on subagents. |
| learn | `/mnt/skills/examples/learn/`, Apache-2.0 | Teaching workflow. Could later help with "what I need to understand to defend the result", but adds nothing to experiment design. |
| code-review, security-review, simplify | Claude Code built-ins | Review of source code, not of analytical reasoning. Useful when an execution module is built; not part of research guidance. |
| All other skills found | `/mnt/skills/examples/*`, `/mnt/skills/public/*` | Unrelated to research (documents, slides, browsing, shopping, scheduling and similar). |

## Not inspected

The brief mentions skill repositories. Only the locations above were reachable. Any skill
repository on another machine or in another GitHub repository, including one that may be listed
in a design-skill candidates file, was not inspected and is not reflected here.
