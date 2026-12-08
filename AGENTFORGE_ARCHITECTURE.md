# AgentForge architecture

**Reliability-Weighted and Cost-Aware Experience Learning for Autonomous AI Agents**

AgentForge tests whether reusable experience improves a fixed model’s execution on unseen tasks. The primary contribution is strategy selection using relevance, Bayesian reliability and cost. The secondary experiment tests whether strategies extracted from a stronger model transfer to a smaller recipient without fine-tuning.

## Benchmark foundation

```mermaid
flowchart LR
    G["Procedural templates and seeds"] --> D["Frozen split manifests and fixture hashes"]
    D --> R["AgentForge benchmark runner"]
    R --> A["Pinned stock smolagents ToolCallingAgent"]
    A --> T["Fixture reader and final answer tools"]
    A --> M["Metered model adapter"]
    M --> O["Local Ollama or HTTPS API"]
    A --> C["Candidate and trace"]
    C --> V["Independent programmatic scorer"]
    D --> V
    V --> J["Per-trial JSONL and run summary"]
```

- Keep AgentForge in `src/agentforge` and load smolagents from its untouched nested checkout at `d70f95ee6f03f670b05db903504b5d4c31d388c2`. Check the editable import, commit and clean Git status before running. Preserve the upstream Apache-2.0 license and notices. Lock the benchmark dependencies separately.
- Give the model a task instruction and a read-only tool scoped to one public fixture. Use small CSV, cleaning, numeric, transformation, JSON and Python-output tasks. Python snippets are fixed material for reasoning. The runner exposes no host Python or filesystem execution tool. The programmatic scorer runs outside the model loop, uses strict typed JSON equality, and never executes a candidate.
- Use one fresh agent per trial, with the instrumented smolagents model interface and stock agent loop. Budget actions, model requests, dispatched tools, completion tokens and a cooperative deadline. Account for fallback. Record measured usage, unavailable usage and input admission estimates independently. The total-token check reconciles provider measurements after each call and flags an overrun. The estimator cannot guarantee a hard provider token cap. Record SDK and controller retries separately from error-followup action steps.
- Use Typer, Rich, Python standard library utilities and the upstream OpenAI extra. Save versioned identities, budget and runtime settings in JSON, structured JSONL trial traces and rebuildable summaries. Run sequentially on arm64 and treat a small Ollama model as an integration smoke. API credentials come from an environment variable and stay outside manifests. The benchmark uses no database or web service.
- Integrity checks cover all fixture shards, manifest hashes and the verifier source. The runner supplies only the selected task to the agent. Use a separately controlled final holdout. The local published pilot allows reproduction by design.

## Next-phase strategy learning

```mermaid
flowchart LR
    E["Learning runs and verifier results"] --> X["Structured strategy extraction"]
    X --> Q["Validation and provenance checks"]
    Q --> S[("SQLite strategy, exposure and cost records")]
    S --> R["Scoped semantic retrieval"]
    R --> B["Bayesian reliability and cost ranking"]
    B --> A["Recipient execution under the shared budget"]
    A --> V["Independent scorer"]
    V --> P["Paired outcomes and transfer analysis"]
    V -->|Learning phase only| E
```

| Component | Proposed design |
| --- | --- |
| Experience extraction | Produce a typed strategy recipe with applicability predicates, required tool versions, evidence episode IDs and counterexamples. Remove instance-specific answers, hidden fixtures and sensitive fields. Version the extraction prompt and model revision, and charge all model work to learning. |
| Persistent memory | SQLite WAL with writer transactions and unique evidence IDs. Separate strategy identity, exposure records, posterior inputs, estimates and immutable snapshot manifests. Track origin/donor, recipient/model revision, task family, capability, timestamps and evaluator version. Add FTS5 as a retrieval baseline and bounded semantic embeddings only where validation justifies them. |
| Reliability | Use a documented Beta prior, initially `Beta(1,1)`, and `Beta(1+s,1+f)` as the initial Bernoulli model for verified strategy exposures in the same family/recipient stratum. Report posterior mean and credible interval, with abstention for thin support. Count unique eligible task exposures, preserve trial provenance, and avoid treating correlated retries as independent successes. Validate calibration and leakage on the validation split. Establish pooled or discounted priors before testing cross-model transfer. Donor reliability cannot stand in for recipient evidence. |
| Cost-aware selection | Filter for applicability and then rank by a validation-frozen utility combining relevance, a conservative reliability estimate, and predicted incremental tokens or time. Use separate cost estimates for retrieval, recipe prompt expansion and execution. Cap context size, choose a baseline profile when uncertainty or expected cost is excessive, and log feature values and policy version. Start with fixed weights and a simple calibration baseline. |
| Negative transfer and retirement | Track paired gains and losses against matched controls. Quarantine a strategy only under predeclared support and evidence thresholds, with reviewable reason, scope and rollback. Retire using learning or validation evidence. Keep held-out snapshots read-only and withhold outcomes from retrieval. |
| Correction | Classify failure stage and recorded symptoms. Permit bounded typed corrections under the same ledger in a later experiment. Count reflection and retries, and avoid effectful tools until a retry contract is tested. |

The [experimental protocol](BENCHMARK_PROTOCOL.md) defines comparison arms, controls, estimands and evidence gates. The [implementation roadmap](IMPLEMENTATION_ROADMAP.md) orders the feature work behind the benchmark gate.

## Operational memory prototype

The [strategy learning report](STRATEGY_LEARNING_REPORT.md) documents the implemented SQLite schema, bounded outcome projection and lexical retrieval. The current extractor selects reviewed catalog procedures and records whether a verified source supports each candidate. Validation demonstrations use a separate database, and research memory writes use learning tasks. Bayesian scoring, cost-aware selection and transfer remain the next-phase design above.

## Paired utility and correctness protection

The efficiency study adds a continuous paired utility estimator beside the existing directional accuracy posterior. It reads the frozen recipient-specific evidence and charges measured model use plus declared acquisition overhead. The policy can choose an answer-free hint or abstain. Accuracy loss is bounded separately and can veto a favorable cost signal. Evidence and suppression remain auditable by recipient, strategy and task family. A read-only frozen policy is evaluated on previously unused V2 fixtures, while a separate recipient cohort receives donor recipes without donor posteriors. The runner exports physical and logical execution accounting, JSON and static HTML. [Utility design](BAYESIAN_UTILITY_DESIGN.md) · [Registered efficiency and transfer protocol](EFFICIENCY_EVALUATION_PROTOCOL.md)
