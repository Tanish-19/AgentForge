# Bayesian reliability and reversible suppression

AgentForge now estimates a strategy effect separately for each strategy ID, task family and pinned recipient identity. The evidence unit is a distinct validation fixture with the original plain, similarity and length-matched irrelevant arms. Both strategy arms must have an observed response. Incomplete blocks, unavailable usage and registered infrastructure or budget failures stay in exposure receipts and are excluded from fitting. No live model has cleared qualification. The reported results below are deterministic synthetic examples.

```mermaid
flowchart LR
    S[Scripted paired fixtures] --> T[(Synthetic SQLite)]
    Q[Qualified recipient receipts] --> E[Complete eligible live triplets]
    E --> L[(Live SQLite)]
    T --> B[Paired counts and Beta posteriors]
    L --> B
    B --> H[Reversible suppression history]
    B --> P[Rank or abstain]
```

## Estimand and uncertainty

For one comparator, let (G) denote treatment-only verified successes and (L) comparator-only verified successes. The posterior is `Beta(1 + G, 1 + L)`, starting from the preregistered uniform `Beta(1,1)` prior. The Bernoulli event is a treatment gain **conditional on the pair being discordant**. Both-success and both-fail counts are retained and contribute no Beta update. AgentForge reports the posterior mean `(1 + G)/(2 + G + L)`, equal-tailed 95% credible interval, and posterior harm probability `P(theta < 0.5)`. Integer-shape Beta CDF evaluation uses the equivalent binomial tail and its quantiles use bisection. The separate posteriors for plain and irrelevant controls share the treatment outcome and are interpreted as correlated comparisons.

There is an evidence floor of six unique eligible fixtures spanning at least three dataset seeds. Directional decisions additionally require at least four discordant fixtures per comparator. Strategies qualify for suppression when the posterior harm probability is at least 0.95 against **both** controls. Requiring both in the prototype is a conservative policy choice beyond the minimum rule for one directional comparison. A later eligible block can clear suppression when the current combined rule ceases to hold. Weighted serving can still abstain after release while the estimated benefit remains uncertain. The trial data and prior suppression events stay available. [Registered evidence gate](benchmarks/groq-v1/evidence-gate.md)

| Synthetic pair history against one comparator | Mean conditional gain | Equal-tailed 95% interval | Harm probability |
| --- | ---: | --- | ---: |
| Six gains, two both-success pairs | 0.8750 | [0.5904, 0.9964] | 0.007813 |
| Six losses | 0.1250 | [0.0036, 0.4096] | 0.992188 |
| Those six losses plus thirty later gains | 0.8158 | [0.6799, 0.9204] | 0.000021 |

The suppression test uses the same outcomes against both controls, persists the transition into suppression, reopens SQLite, appends later gains and verifies a transition back out. Other tests establish refusal to rank a strategy that wins against plain but ties the irrelevant control, a balanced gain/loss case, a cold-start recipient and separated family/recipient strata.

## Persistence and import

The reliability database is separate from existing strategy and live exposure databases. `reliability_metadata` binds a source scope, cohort and schema version. `paired_evidence` records one immutable projection per recipient and fixture, with an index for strategy/family/recipient lookups. Identical re-imports are idempotent and conflicting rows roll back the import. `suppression_event` records append-only state transitions with the comparator estimates that led to each decision.

The live import command requires matching qualification receipt hashes, confirmed recipient identity, the collector and cohort, and a qualification that rechecks against the existing gate and objective scorer. It requires matching fixture and study metadata and reconciles measured usage with the recorded requests. Synthetic writes use the separate synthetic scope. The selector uses a read-only transaction and records the digest of the evidence snapshot it read.

## Reproduction and limitations

```sh
.venv-agentforge/bin/python -m pytest -q tests/test_reliability_selection.py
.venv-agentforge/bin/agentforge reliability import-live --help
```

The full suite passed 96 tests with zero failures and skips. The fixture examples test estimation, input eligibility, provenance rejection, idempotent writes and transactional persistence. Live fitting still requires a qualified exposure. The implementation uses independent strata and the prototype prior. Independent evaluator review, confirmatory custody, calibration, and uncertainty analysis for the final comparative endpoints remain pending. [Implementation](src/agentforge/reliability.py) · [Test receipt](benchmarks/groq-csv-json-v2/pytest.xml)
