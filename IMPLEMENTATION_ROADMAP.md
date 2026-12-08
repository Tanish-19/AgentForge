# AgentForge implementation roadmap

The benchmark comes first. Later experiments test whether reliability and cost improve strategy selection, and whether a stronger donor can help a fixed smaller recipient.

| Priority | Phase | Complexity and planning estimate | Exit criteria |
| --- | --- | --- | --- |
| P0 | Benchmark foundation | Medium, 4–6 engineering days | Pinned stock baseline, independently verified procedural tasks, immutable split manifests, shared execution budget, reproducible CLI and both scripted and live evidence. Test fallback, missing usage and verifier isolation. |
| P0 | Validate measurement and register final experiment | Medium, 3–5 days | Compare supported local model profiles on validation, verify model digest and context, benchmark resource needs, validate provider usage/limits, size the paired experiment, seal an expanded holdout under independent control and register the immutable configs. |
| P1 | Verified experience extraction and strategy storage | Medium, 5–8 days | Reopening SQLite reproduces approved strategies and provenance, duplicate exposure writes are idempotent and seeded poisoning tests reject answer-bearing or out-of-scope recipes. Persist learning costs by model. |
| P1 | Similarity, random and frozen controls | Medium, 4–6 days | Same candidate pool, validated context length matching and shuffling, stable retrieval under a pinned seed, and read-only snapshots during evaluation. |
| P1 | Bayesian reliability and cost-aware selection | High, 7–11 days | Known posterior fixtures pass, interval and cold-start behavior are tested, model/family strata remain separate, cost predictions are validated on learning or validation only, and weighted/cost ablations use the same ledger. |
| P2 | Transfer, retirement and recovery | High, 6–10 days | Donor and same-model strategies are compared with fixed recipient weights and charged learning costs. Negative transfer detection and retirement thresholds pass controlled tests. Any corrective execution is bounded and can be disabled for isolation of retrieval effects. |
| P2 | Confirmatory experiment and reports | High, 5–9 days plus compute | Run the preregistered paired experiments, reconcile trial counts and usage, publish confidence intervals and errors, and apply the claim gates in the protocol. |

The benchmark, scoped execution, strategy capture, paired runner, reliability store and inspectable selection modes are implemented. The primary work now is evidence collection, effect estimation and eventual independent evaluation. The CLI is the current interface.

## Risks and controls

| Risk | Check or mitigation |
| --- | --- |
| Local storage and memory | Keep one model loaded and tasks sequential. Measure free space, model cache, actual context, memory pressure and latency before upgrading. Keep an external profile optional. |
| Training contamination or benchmark adaptation | Freeze split manifests, review near duplicates and parameter ranges, and use independent holdout stewardship and frozen memory in evaluation. |
| Biased reliability from selective exposure | Log candidate sets and selected strategy, task family, model, estimated costs and outcome. Use randomized controls, avoid pseudo-replication and show uncertainty on small samples. |
| Token and budget drift | Log every action/fallback request, disable opaque retries, reconcile provider usage and document unavailable measurements. Charge all learning and in-run model work. |
| Misleading transfer | Establish same-model frozen controls, qualify results by recipient revision and data exposure, and report harms, gains and donor costs. |
| Dependency drift | Keep the baseline SHA and immutable benchmark manifests, use a lockfile, verify editable import and rerun integration contracts before updating the upstream pin. |

## Calibration and prototype status

The local calibration and persistent strategy prototype are complete. The original Groq v1 decision remains a failure. Its latest profile verified 30/36 and missed both the accuracy ceiling and Python family gate. The V2 study is prospectively registered with separate capability, fit and evaluation fixtures and new endpoints for effectiveness and efficiency. [Calibration report](BASELINE_CALIBRATION_REPORT.md) · [Strategy prototype](STRATEGY_LEARNING_REPORT.md) · [V1 findings](CSV_JSON_FAILURE_ANALYSIS.md) · [V2 protocol](EXPERIMENTAL_PROTOCOL_V2.md)

| Stage | Status | Remaining gate |
| --- | --- | --- |
| Python fixture visibility | V4 supplies the source to every arm as quoted public data. Scripted regression replays the six historical failure shapes. | Keep source handling and scorer fixed in all V2 stages. |
| V2 capability | Qwen verified all 36 fresh fixtures with complete usage and zero truncations. | Applies only to the registered V2 study. |
| Scoped reliability and cost ranking | SQLite provenance, paired posteriors, uncertainty, reversible suppression and inspection commands pass deterministic tests. | Live weighted activation depends on sufficient discordant fit evidence. |
| V2 fit and comparative evaluation | All 36 complete fit triplets were imported. The two weighted modes abstained on every evaluation fixture, so the registered gate blocked the live five-arm comparison. | Review a separately registered efficiency design capable of handling high concordance, or collect eligible directional evidence before another weighted comparison. |
| Transfer | Exploratory stage requires a separately registered donor and recipient design. | Sufficient eligible live evidence and primary evaluation completion. |
| Confirmatory evaluation | Dataset commitment exists and custody remains pending. | Independent custody, evaluator review, policy and model lock, and preregistered confirmatory execution. |
