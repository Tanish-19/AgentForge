# AgentForge final project report

AgentForge packages a restricted AI agent runner, a reproducible evidence pipeline, and a user workflow for inspecting whether recorded experience supports a hint. The final product runs offline with fixed scripted procedures or makes a bounded, explicitly opted-in Groq Free submission. It reports a verified outcome alongside the model, selected policy, recipe provenance, posterior uncertainty and abstention or suppression decisions.

## Implemented engineering

| Capability | Delivered behavior |
| --- | --- |
| Submission and health check | Six typed operations, guarded CodeAgent execution, independently verified typed outcomes, exact supported model aliases and a checkout/dependency doctor |
| Strategy inspection | Reviewed procedural recipes, historical cohort provenance, paired categorical accuracy, posterior utility intervals, decision reasons and known amortized charges |
| Local results dashboard | Actual efficiency and transfer results, paired observations, acquisition and recurring costs, recorded suppression, experimental history and clearly labeled synthetic examples |
| Reproducibility | Pinned upstream checkout, uv lockfile, verified registration hashes, resumable historical experiments, standalone JSON and HTML, and a credential-free offline workflow |

The scoped CLI adds `doctor`, `demo`, `submit`, `inspect`, `costs` and `dashboard`. Historical experiment commands remain available. The product commands do not fit or store new scientific evidence. [CLI guide](DEMONSTRATION_GUIDE.md) · [Dashboard](runs/efficiency-v1-dashboard.html)

## Automated and exploratory evidence

The complete suite passed **148 tests**. The offline demonstration verified the output for all six supported operations in tests. A single optional Groq Free smoke returned **3** in one request with **281 measured tokens** and verified correctly. The provider echoed `qwen/qwen3.8-27b`. The smoke is functional validation outside the registered experiments. [Engineering audit](ENGINEERING_VALIDATION_REPORT.md) · [Smoke receipt](runs/product-live-demo.json)

| Question | Measured result |
| --- | --- |
| Can the historical study support a utility-selected hint? | Both utility policies abstained on all 60 evaluation tasks. |
| Did similarity improve verified accuracy on the efficiency holdback? | Plain and similarity each verified 60/60. Similarity consumed 1,610 more recipient tokens. |
| Did cost-aware reduce measured end-to-end cost? | With registered setup charges it used 2.05× similarity's full tokens per verified task. The primary hypothesis was unsupported. |
| Did the donor hint improve transfer? | Both relevant and plain verified 9/12, with three gains and three losses. Thirty provider rejections left token costs incomplete. |

The registered exploratory studies and the product smoke stayed on Groq Free at $0. At the measured marginal rates, the hypothetical cost-aware break-even is 1,477 attempts against similarity. Against plain, cost-aware had zero recurring savings and no finite break-even. This projection does not supply experimental evidence for future savings. Independent custody and evaluator review of the sealed confirmatory material remain pending. [Cost analysis](AMORTIZED_COST_ANALYSIS.md) · [Research limitations](RESEARCH_LIMITATIONS.md)

## Resume description

Built AgentForge, a Python and SQLite agent evaluation system with guarded smolagents execution, independently verified outputs, paired Bayesian utility, abstention, and token-cost auditing. Ran matched exploratory evaluations and shipped a reproducible offline CLI, optional Groq Free workflow, and static evidence dashboard.

## Interview demonstration

Run the synthetic helpful, costly and sparse scenarios. Submit the JSON count fixture and show the verifier and trace. Use the dashboard to compare conditional reliability with continuous utility on real paired evidence. Close with the measured cost-aware result, why the setup cost mattered, and why incomplete transfer usage blocks an efficiency claim. [Five-minute walkthrough](DEMONSTRATION_GUIDE.md)
