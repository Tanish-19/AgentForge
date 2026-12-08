# Strategy exposure report

**7 December 2026, Asia/Kolkata.** The controlled collector was exercised with scripted tool-calling models. Qwen3 1.7B did not pass live qualification, and external inference was not attempted. The earlier single live JSON example remains a functional demonstration. [Qualification and blocker](MODEL_QUALIFICATION_REPORT.md) · [Earlier demonstration](STRATEGY_LEARNING_REPORT.md)

## Experimental unit and evidence

Each block runs the **same validation task, recipient model and model seed** in three fresh agents with the same calibrated prompt template, tools, objective verifier, and request/token/time budgets.

| Arm | Selection and delivery |
| --- | --- |
| Plain | No strategy hint |
| Similarity | Highest Jaccard word-overlap candidate compatible with the operation and family, previously verified on a different source task under the matched model |
| Shuffled irrelevant control | Seeded choice among verified-source recipes from a different family, within 24 UTF-8 bytes of the treatment hint |

The plan is computed from a read-only memory snapshot. It records snapshot digest, verified source references, target selection or exclusion, recipe and arm order. Source fixtures cannot also serve as targets. If either strategy is unavailable the whole block is excluded and the reason is recorded before inference. Six arm permutations are used in a seeded rotation with shuffled task ordering. Length matching is approximate in bytes; tokenizer-level matching and measured context costs need review for confirmatory use.

The append-only run SQLite schema has an experiment manifest and observations keyed by experiment, task and arm. Evidence records model identity, model and dataset seeds, family, strategy ID, applicability, task/arm position, verified outcome, failure category, latency, calls and token provenance. JSONL mirrors the structured evidence. Receipt links allow later joins to source and recipient qualification. The input strategy database remains unchanged and the trial evidence excludes task answers and personal material.

The collector distinguishes absent hints, prepared hints with no dispatched call, dispatched hints, and hint-bearing runs where an accounted response was observed. The agent’s internal application of the hint is **unobservable** with the current tools. Outcome concordance alone does not establish that it followed the recipe. The live entry point requires a complete matching qualification receipt. Local live exposure adds resource checks around each arm. [Collector implementation](src/agentforge/exposure.py)

## Measured scripted validation

The scripted integration generated six verified source receipts, then ran twelve blocks across the six families. The fake model checks that the correct kind of prompt is supplied and emits preselected correct or incorrect outputs to exercise the actual smolagents loop and verifier. Its 72 calls provided scripted usage metadata. Those values are not live token measurements.

| Arm | Verified outputs / scripted trials |
| --- | ---: |
| Plain | 6 / 12 |
| Similarity | 8 / 12 |
| Shuffled irrelevant | 4 / 12 |

The paired evidence distinguishes four similarity-only successes against plain, two plain-only successes, and six concordant cases. Against the irrelevant control, six were similarity-only successes, two were control-only successes, and four were concordant. The maximum observed treatment/control hint-size gap was 22 bytes. These outcome patterns were constructed for coverage and have no effect estimate. [Scripted plan, SQLite and observations](benchmarks/exposure-v1/scripted-replay/collection/) · [Scripted summary](benchmarks/exposure-v1/scripted-replay/collection/summary.json)

Examples of the collected evidence include two scripted JSON gain pairs for strategy `d4b8f8e5ae4f160c623c423a`, two scripted numeric loss pairs for `9742c6c1f4890fb3ae675da8`, and concordant outcomes for cleaning, transformation and Python. Each strategy is tagged as insufficient for an effect claim. The future reliability estimator can use matched exposure outcomes grouped by strategy, family and model, and separate source success from subsequent exposures. The stored token and elapsed-time fields can support cost and uncertainty analysis when paired data are available. Bayesian and cost-aware selection were not implemented.

## Reproduction and tests

From the project root, use a new output directory. The first command runs offline.

```sh
.venv-agentforge/bin/python benchmarks/exposure-v1/run_scripted.py runs/exposure-reproduction
uv run --locked --extra test pytest -q
```

For a completed, approved external qualification receipt and a validation-only demo memory populated by the same pinned model, the live command is:

```sh
agentforge exposure benchmarks/pilot-v1 QUALIFICATION_DIR DEMO_DB OUTPUT \
  --provider openai --model MODEL --model-revision REVISION --allow-external
```

For a compatible endpoint, match the provider, URL, output parameter and seed policy used for qualification. The script exits before exposure if the model or budget differs from the receipt or the memory lacks any eligible block.

**57 tests passed** in the locked environment. Added coverage includes external approval and credential isolation, endpoint validation, resource thresholds, validation sample and qualification gates, deterministic arm assignment, matched controls, evidence persistence, and task budgets shared across all arms. [JUnit evidence](benchmarks/exposure-v1/final-pytest.xml)

The next evidence gate is live validation with a qualified recipient and enough independently sourced recipes to form matched blocks. Keep the confirmatory release under separate evaluator control, secure independent custody and review the evaluator before final enrollment. Outcome effects, posterior uncertainty and cost effectiveness require a live controlled study.
