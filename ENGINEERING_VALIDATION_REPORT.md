# AgentForge engineering validation

Validated on macOS arm64 with Python 3.13.5. The complete offline locked pytest run passed **148 tests**. The uv lock resolved 44 packages, the installed check found 42 compatible packages, and the locked sync dry run proposed no changes to the active environment. Installed application dependencies included smolagents 1.27.0.dev0, OpenAI SDK 3.65.0, Typer 0.29.3 and Rich 15.0.0. The validation used an isolated temporary uv cache to accommodate workspace filesystem permissions. [JUnit receipt](runs/final-validation/pytest.xml)

| Audit area | Verified engineering behavior |
| --- | --- |
| Correctness | Restricted CodeAgent handled all six typed operations in tests. Independent scorers reproduced the recorded success flags for 240 efficiency and 48 transfer physical interventions. Submission tests reject shape errors, unsupported programs, booleans in integer input lists and oversized fixtures. |
| Credential protection | The key was present only through the configured credential path. The workspace `.env` was owner-only and ignored by Git. Scanned product reports, demo receipts and dashboard contained no configured key. The Groq submission is opt-in and rejects the configured secret if it appears in a submitted fixture. |
| Executor isolation | The product uses the existing AST allowlist, bounded data, and fixture-read and final-answer capabilities. Tests exercise disallowed imports and host operations. The verifier does not run candidate code. The interpreter executes in process. |
| Reproducibility | The upstream working tree was clean at `d70f95ee6f03f670b05db903504b5d4c31d388c2`. V1 validation, V2/V3 and efficiency registrations reconciled. The new submodule mapping points to Hugging Face's repository. The lock and package compatibility checks passed. |
| Database integrity | Seven relevant SQLite stores returned `ok` for integrity and no foreign-key errors. The archived V2 fit was opened read-only and yielded 36 eligible paired observations. Evidence identifiers and schedules remain available for tracing. |
| Leakage and scope | The V2 fit, 60-task efficiency holdback and 12-task transfer slice were disjoint. User submissions use a separate identifier namespace. Offline examples never write fitting evidence. The existing held-out and sealed confirmatory inputs were outside this validation. |
| Usage and identity | Efficiency and transfer model IDs matched sanitized wire receipts. Full measured efficiency usage and the incomplete transfer ledger reconciled to archived reports. Scripted usage and recorded recipient usage have separate provenance. |
| User experience | Root commands cover setup diagnostics, deterministic demonstration, submission, inspection and dashboard generation. Dashboard links resolve to local artifacts, and the page identifies evidence scopes and limitations. Submission receipts reject overwriting existing output files. |

The one-task optional smoke used the confirmed Groq Free account at $0. It returned and verified **3**, with **241 input and 40 output tokens**, one request and the model echo `qwen/qwen3.8-27b`. The cost-aware policy suppressed the recipe using the read-only V2 fit. No experimental observations were created. [Smoke receipt](runs/product-live-demo.json)

## Reproduction

```sh
uv lock --check --offline
uv sync --locked --extra test --offline --dry-run
uv run --locked --offline pytest -q
uv run --locked agentforge doctor
uv run --locked agentforge dashboard runs/project-dashboard.html
```

## Follow-up boundaries

- An in-process AST policy limits capability but provides no separate OS isolation boundary. Multi-user deployment needs its own process isolation and access design. Groq receives task fixture text when the user opts in.
- Compatibility and test checks used the current locked environment. They do not substitute for a fresh-install platform matrix, security advisory scan, or independent penetration test. The provider's Free classification is user-attested and exact wire identifiers still describe provider-managed aliases.
- The historical runs directory is excluded from Git. Static report links require the local archive, while fresh checkouts can run the synthetic workflow. The upstream Apache-2.0 attribution and license remain in the pinned submodule. The AgentForge root does not declare a separate project-wide license.
- Independent custody and evaluator review remain pending. [Research limitations](RESEARCH_LIMITATIONS.md)
