# Groq strategy exposure and ranking readiness

**7 December 2026, Asia/Kolkata.** Free-plan confirmation and model discovery passed. All three candidate qualifications stopped with provider tool-use rejections. No qualifying recipient, live Groq exposure, Bayesian result, cost-aware score or suppression state exists. The historical scripted experiment and local JSON pair retain their original interpretation. [Qualification status](GROQ_QUALIFICATION_REPORT.md) · [Paired method](STRATEGY_EXPOSURE_REPORT.md)

## Architecture and evidence

A completed qualifying receipt can now seed a separate Groq validation demo database. Seeding independently re-scores submissions and records strategy evidence through the existing SQLite store. All 36 qualification fixtures are excluded from candidate exposure targets. The remaining validation tasks use existing eligibility rules and compare plain smolagents, lexical similarity retrieval, and a length-matched strategy from another family under the same model and shared budget. Source and exposure evidence remain separate.

The live collector writes attempts at arm boundaries into SQLite. It checks the full plan and snapshot identity on resume, skips committed arms, and marks an abandoned in-flight arm as an infrastructure failure with unknown token cost. Groq Free pacing and retry accounting apply to the exposure path. Infrastructure and budget pairings remain in the receipts and are flagged separately from comparative gains and losses. Supplied hints are observable at the request boundary. Whether a model actually followed a hint is unobservable with the current harness.

## Reproduction after qualification

```sh
.venv-agentforge/bin/agentforge memory seed-qualified benchmarks/pilot-v1 \
  runs/groq-20b-qualification runs/groq-20b-demo.sqlite

.venv-agentforge/bin/agentforge exposure benchmarks/pilot-v1 \
  runs/groq-20b-qualification runs/groq-20b-demo.sqlite runs/groq-20b-exposure \
  --provider groq --model openai/gpt-oss-20b --model-revision groq-catalog-2026-12-07 \
  --allow-external
```

Run the same exposure invocation with `--resume` after a quota or process interruption. Keep the database snapshot unchanged. A different receipt, model, budget, order, or snapshot requires a new run directory.

## Gate for reliability, uncertainty and cost

Phase 3 remains gated on complete matched live evidence with appropriate variation and sufficient coverage per strategy, task family and model. The [recorded evidence gate](benchmarks/groq-v1/evidence-gate.md) defines the prototype fitting floor and suppression criteria before any Groq exposure. Keep calibrated uncertainty and suppression evidence separate from success of the source episode. The existing SQLite observations carry the necessary join keys, verified outcomes, token usage and latency. No posterior, ranking score or suppression state was written from incomplete or scripted evidence.

The live source seeding command refused the actual Qwen receipt as unqualified and created no memory database. The held-out and confirmatory data were outside development. Independent custody and evaluator review remain pending. The upstream checkout and objective verifier were preserved.
