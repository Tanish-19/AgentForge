# Python-snippet failure analysis

All six Python-snippet trials in the v1 text-code-v3 qualification submitted an incorrect integer without dispatching `read_fixture`. The task prompt contained the generic instruction to determine the integer printed by the snippet. The Python source lived in the scoped fixture reader and the model's first request did not contain it. The system prompt told the model to read once, but the final-answer tool accepted any submitted value independently of fixture access. The model was therefore able to finalize before it had received the information needed to answer.

## Six historical receipts

Every trial used the `python_stride` validation template. The source assigns a list and prints the sum of a slice with step two. Source values and oracle outputs are omitted here. Each row below completed with one measured model response and dispatched the Python interpreter and the final-answer tool. The unchanged oracle rejected all six native integers. No attempt was classified as formatting-only, and there were no transport or truncation events on these rows.

| Task ID | Seed | Measured input / output | Fixture reads | Final calls | Verdict |
| --- | ---: | ---: | ---: | ---: | --- |
| `bd6bc5d9de4f5f747eb03b2a` | 101 | 222 / 15 | 0 | 1 | `incorrect_answer` |
| `e073b079680bbd9c70c6f55b` | 101 | 222 / 15 | 0 | 1 | `incorrect_answer` |
| `50a07a3a164328a1a866265d` | 203 | 222 / 15 | 0 | 1 | `incorrect_answer` |
| `82d391d058bcdc19bff0e681` | 203 | 222 / 15 | 0 | 1 | `incorrect_answer` |
| `6fc3b712a18bb97628f0d833` | 307 | 222 / 15 | 0 | 1 | `incorrect_answer` |
| `78c3f72e3a4ac9c3518399b2` | 307 | 222 / 15 | 0 | 1 | `incorrect_answer` |

The fixture tool returns the current snippet as an in-memory string and takes no path. The executor permits slices and basic arithmetic in generated solutions, and disallows imports, arbitrary function calls and dynamic evaluation. The final tool forwards the integer through the existing typed verifier. The historical trace captures these operational facts but lacks raw action source or internal deliberation. The reason the model ignored the explicit read instruction is unknown. [Historical V3 qualification](runs/groq-qwen-text-code-v3-qualification/)

## Shared correction and offline reproduction

The new `text-code-v4` profile includes the public Python source in the user prompt as a quoted data string. It explains that the model can write an equivalent restricted expression and submit its value. The text contains source literals and syntax. The expected result is still computed only by the independent verifier. The Python snippet is never automatically executed by the runner. All v2 arms see the same source and CSV/JSON presentation, tools and budget. Existing profiles retain their previous prompt behavior.

A scripted regression visits all six old Python validation fixtures. It first reproduces the early incorrect submission through the old profile. It then retrieves the source from the new prompt, emits equivalent restricted Python based on the source and passes the unchanged verifier on all six. This isolates fixture visibility and the working submission path from any live model behavior. [Reproduction test](tests/test_text_code_agent.py)

```sh
.venv-agentforge/bin/python -m pytest -q tests/test_text_code_agent.py
```

The new study uses freshly generated development instances and a separate registration. Qwen verified all six fresh Python tasks in one request each and used 2,142 measured tokens for the family. Each executed and submitted locally with the source already in context. The full capability campaign verified 36 tasks and used 12,954 measured tokens across 42 requests with zero truncations. The fresh result establishes that this execution path works with Qwen. A causal estimate on identical live cases would require a separate comparison. The original qualification failure stays in its original checkpoint. [V2 capability receipt](runs/qwen-development-v2-eligibility/) · [V2 protocol](EXPERIMENTAL_PROTOCOL_V2.md) · [Panel registration](benchmarks/development-v2/registration.json)
