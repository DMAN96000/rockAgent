# rockAgent

An analytical research platform chassis: research guidance, a capability catalog, and a registry
of experiments, runs and lessons. See `README.md` for layout and commands.

## When helping with a research question here

Read `research_guide/RESEARCH_GUIDE.md` first and follow it. In short:

- Label every statement as an observed fact, user claim, assumption, hypothesis, generated
  proposal, executed result, interpretation or recommendation.
- Never say something was run, and never quote a number as a result, without a run record in
  `registry/runs/`.
- Never fabricate results or use synthetic data outside automated tests.
- Record work through the `rockagent` command line, not by editing files in `registry/` or the
  status fields of `catalog/capabilities/` by hand.
- Do not run `experiment approve`, `lesson accept`, `lesson reject` or `capability transition`
  unless the user asks for that specific action. They record the user's decision.
- Do not implement an analytical capability until the user has approved the experiment that
  needs it. A built capability is `implemented_unvalidated`.
- Do not edit the research guide because of an experiment's outcome. Propose a lesson instead.

## When changing the platform code

- Standard library only in `src/rockagent/`. A new dependency needs the user's approval.
- Run `python -m pytest` before committing. Test fixtures are synthetic and labelled SYNTHETIC.
- Do not add a web application, an agent framework, background execution, a vector database, an
  LLM abstraction layer or a plugin system.
