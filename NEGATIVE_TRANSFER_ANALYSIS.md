# Negative transfer and abstention audit

## Observed V2 fit outcomes

Plain and similarity agreed on all 36 verified outcomes. Similarity used 13,920 measured tokens against plain's 12,954, an additional 966 tokens, or 26.83 per task. Irrelevant hints led to three comparator-only losses. All three were transformation tasks in which the supplied irrelevant recipe described tracing a Python stride. The other three transformation tasks, with a cleaning recipe as their irrelevant control, verified.

| Failed fixture | Irrelevant recipe | Irrelevant fixture reads | Irrelevant requests / tokens | Tokens with plain / similarity |
| --- | --- | ---: | ---: | ---: |
| `7b1e457766181e3e95f1e085` | `python_stride` | 0 | 1 / 289 | 684 / 710 |
| `1424762d1897192b1d0eb7be` | `python_stride` | 0 | 1 / 289 | 684 / 710 |
| `4e25d151aaf42676fcfa1521` | `python_stride` | 0 | 1 / 289 | 684 / 710 |

The three irrelevant arms submitted the same six-element list on distinct inputs. In each matched block, plain and similarity dispatched the fixture reader and returned the correct five-element list. The irrelevant arms each had an ordinary stop and executed a final submission without a read. This establishes a repeated fixture-grounding failure after the irrelevant hint was supplied. The lower token count came with an invalid answer and a skipped read. The provider receipts contain no internal reasoning trace or action source, and the experiment cannot identify whether distraction, an incorrect assumption or shortcut generation caused that behavior. The small control assignment also cannot establish that Python recipes are generally harmful. [V2 per-arm receipts](runs/qwen-development-v2-fit/trials.jsonl)

The paired success difference of irrelevant versus similarity was −8.33 percentage points, with a descriptive 95% family-stratified bootstrap interval of [−13.89, −2.78]. Plain tied similarity on success. The exact one-sided 97.5% upper bound for plain’s paired loss probability was 9.74% over 36 blocks, so the data alone did not establish a five-point noninferiority result. [V2 matched analysis](LIVE_STRATEGY_EVALUATION_REPORT.md)

## Reliability and cost behavior

Concordant success and failure count toward sample coverage and measured costs. Neither updates the gain/loss shape parameters. Every V2 stratum had zero discordances versus plain, leaving the directional posterior Beta(1,1). The transformation stratum had three favorable disagreements versus irrelevant and zero losses. The existing policy requires at least four discordances against each comparator, six fixtures and three seeds. No stratum can activate through the irrelevant comparison alone. There were zero suppression events.

The weighted modes abstain when a comparison is unsupported. With support, reliability weighting requires positive conservative lift and cost-aware additionally deducts the estimated incremental token bill. That bill uses observed paired task tokens, a hint-context floor, retrieval usage and amortized build/extraction cost. Nonpositive utility returns plain execution. Tests verify concordance, plausible opposing effects, high cost, unavailable usage and cold-start abstention. V3 exposes its verified catalog keys through the same ranking CLI. [Reliability engine](src/agentforge/reliability.py) · [Selection engine](src/agentforge/selection.py)

```sh
.venv-agentforge/bin/python -m pytest -q tests/test_reliability_selection.py tests/test_challenge_v3.py
.venv-agentforge/bin/agentforge reliability rank --help
```
