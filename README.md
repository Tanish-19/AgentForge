# AgentForge

Reliability-Weighted and Cost-Aware Experience Learning for Autonomous AI Agents.

The benchmark foundation uses a pinned, unmodified smolagents agent, procedural task fixtures, independent programmatic scoring and per-request cost accounting. See the [foundation report](BENCHMARK_FOUNDATION_REPORT.md) for measured results, the [protocol](BENCHMARK_PROTOCOL.md) for the registered comparison design and the [architecture](AGENTFORGE_ARCHITECTURE.md) for the planned strategy layer.

## Setup

Run from the project root with the smolagents clone present at commit `d70f95ee6f03f670b05db903504b5d4c31d388c2`. AgentForge checks the commit, clean status and editable source path before executing. The tested setup used arm64 Python 3.13.5.

```sh
git -C smolagents rev-parse HEAD
uv sync --locked --extra test
uv run --locked pytest -q
```

smolagents is distributed under [Apache-2.0](smolagents/LICENSE). Its checkout contains the original copyright and attribution. The Qwen model weights and Ollama runtime have their own distribution terms.

## Frozen pilot

```sh
uv run --locked agentforge verify-dataset benchmarks/pilot-v1 \
  --manifest-sha256 79b8382c7446d0788568f6dd619acf1ecbe1389b1119867066c230deba8b3f4d

uv run --locked agentforge generate benchmarks/reproduction-v1 \
  --seed 101 --seed 203 --seed 307 --per-template 4
```

The generated manifest must have the same digest. Generation requires a new directory. A held-out run requires the published manifest digest and the whole split. The local pilot is reproducible from published sources. Use a withheld release for final hypotheses.

## Live baseline

Start Ollama with one worker and a 4,096-token context. Pull `qwen3:0.6b` or `qwen3:1.7b` into the server's configured model store. The verified smoke used a workspace Ollama server on port 11455. With the audit binary and cached weights present, start it from the project root.

```sh
OLLAMA_HOST=127.0.0.1:11455 OLLAMA_MODELS="$PWD/.audit-baseline/ollama/models" \
  OLLAMA_CONTEXT_LENGTH=4096 OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 \
  OLLAMA_NO_CLOUD=1 .audit-baseline/ollama/ollama serve
```

Run from another shell. Results go into new directories.

```sh
for seed in 11 23; do
  uv run --locked agentforge run benchmarks/pilot-v1 "runs/qwen06-$seed" \
    --model qwen3:0.6b --base-url http://127.0.0.1:11455/v1 \
    --model-seed "$seed" --split validation --limit 6 \
    --model-revision 7df6b6e09427a769808717c0a93cadc4ae99ed4eb8bf5ca557c90846becea435 \
    --manifest-sha256 79b8382c7446d0788568f6dd619acf1ecbe1389b1119867066c230deba8b3f4d
done

uv run --locked agentforge summarize-runs runs/qwen06-11 runs/qwen06-23
```

For the 1.7B capability probe, select `qwen3:1.7b`, model seed `11`, a new output directory and digest `8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7`. For an installed Ollama server on port 11434, omit `--base-url`. For a compatible external endpoint, set `AGENTFORGE_API_KEY` in the environment and supply `--provider openai --base-url https://…/v1 --model MODEL --allow-external` after explicit approval. The external profile assumes tool calling and OpenAI-style completion usage. Scripted tests cover its shared SDK adapter. Live external API validation remains pending.

The CLI writes `run.json`, `trials.jsonl` and `summary.json`. A completed run can include failed tasks. Exit codes indicate CLI or setup failures independently of task correctness.

## Baseline calibration and persistent strategies

Use `agentforge run --profile calibrated` to select the shared sequential tool and bare JSON prompt. With `--memory-db PATH --memory-mode learn`, a learning-split run records safe execution evidence and can propose a catalog recipe. Use `--memory-mode retrieve` with the same database to rank applicable candidates, supply one hint and record the exposure. Exploratory validation demonstrations use separate databases with `--demo-memory`. Use `agentforge memory inspect`, `search` and `export` to review evidence.

See [Baseline calibration](BASELINE_CALIBRATION_REPORT.md) for the model screen, hardware limits and confirmatory registration. See [Strategy learning](STRATEGY_LEARNING_REPORT.md) for the evidence schema and reproduction of the live demonstration.


## Qualification and matched exposure

The [model qualification report](MODEL_QUALIFICATION_REPORT.md) contains the registered 36-task screen, local resource measurements, and external provider setup. The [strategy exposure report](STRATEGY_EXPOSURE_REPORT.md) describes the paired collector and offline scripted evidence. Use the guarded local harness for qualification. Live exposure requires a matching qualifying run and a same-model demo strategy snapshot.

## Groq Free

Enter `GROQ_API_KEY` in the gitignored, owner-only workspace `.env` and set `GROQ_FREE_TIER_CONFIRMED=1` after confirming the key belongs to a Groq **Free** organization. Use the named `groq` provider and `--allow-external`. See the [Groq qualification report](GROQ_QUALIFICATION_REPORT.md) for candidate selection and checkpoint/resume commands and the [Groq strategy readiness report](GROQ_STRATEGY_READINESS_REPORT.md) for the gated live comparison.
