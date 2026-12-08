"""Local benchmark commands."""

from contextlib import nullcontext
from dataclasses import asdict
import importlib.metadata
import json
import platform
import subprocess
from pathlib import Path
from typing import Annotated
from uuid import uuid4, uuid5
import sqlite3

import typer
from rich.console import Console
from rich.progress import Progress
from rich.table import Table

from .budget import Budget
from .checkpoint import open_checkpoint
from .groq_free import PACING_POLICY, RETRY_POLICY, pace
from .dataset import freeze, load, source_digest
from .results import combine_runs, score, summarize
from .memory import SPLIT_BY_SCOPE, StrategyStore, strategy_identity
from .strategies import EXTRACTOR
from .runner import CODE_PROFILES, EXECUTION_PROFILES, execute, require_baseline
from .providers import ModelProfile
from .qualification import CONTEXT_REQUIRED, PILOT_SEAL, PLAN, PROFILES, assess, sample
from .tasks import SPLITS, digest, json_text
from .verifiers import VERIFIER_VERSION
from .reliability import ReliabilityStore
from .selection import SelectionPolicy, select
from .product_cli import app as product_app


app = typer.Typer(no_args_is_help=True)
app.add_typer(product_app)
console = Console()
error_console = Console(stderr=True)
memory_app = typer.Typer(no_args_is_help=True)
app.add_typer(memory_app, name="memory")
reliability_app = typer.Typer(no_args_is_help=True)
app.add_typer(reliability_app, name="reliability")
study_app = typer.Typer(no_args_is_help=True)
app.add_typer(study_app, name="study-v2")
challenge_app = typer.Typer(no_args_is_help=True)
app.add_typer(challenge_app, name="study-v3")
efficiency_app = typer.Typer(no_args_is_help=True)
app.add_typer(efficiency_app, name="efficiency")


@efficiency_app.command("freeze")
def efficiency_freeze(eligibility_run: Path, fit_run: Path) -> None:
    """Create the immutable V2-derived efficiency and transfer registration."""
    from .efficiency_study import REGISTRATION, fit_snapshot, registration

    try:
        frozen = registration(fit_snapshot(eligibility_run, fit_run))
        with REGISTRATION.open("x", encoding="utf-8") as file:
            file.write(json_text(frozen) + "\n")
        typer.echo(str(REGISTRATION))
    except (OSError, ValueError, KeyError, sqlite3.Error, subprocess.SubprocessError) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@efficiency_app.command("fit")
def efficiency_fit(eligibility_run: Path, fit_run: Path) -> None:
    """Display exploratory V2 utility estimates and frozen decisions."""
    from .efficiency_study import fit_snapshot, policy_receipt

    try:
        evidence, recipes, identity, build, fit, cohort, *_ = fit_snapshot(eligibility_run, fit_run)
        receipt = policy_receipt(evidence, recipes, identity, build + fit)
        typer.echo(json_text({"fit_cohort": cohort, "eligible_pairs": len(evidence),
                              "policies": {r.key: receipt[r.id] for r in recipes}}))
    except (OSError, ValueError, KeyError, sqlite3.Error, subprocess.SubprocessError) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@efficiency_app.command("demo")
def efficiency_demo() -> None:
    """Show how concordant synthetic pairs change the utility decision without any inference."""
    from .reliability import PairedEvidence
    from .utility import utility

    result = {}
    for label, tokens in (("equal_accuracy_cheaper", 60), ("equal_accuracy_costlier", 180)):
        rows = [PairedEvidence(f"synthetic-{i}", i % 3, "demo", "json", "synthetic",
                               True, True, True, tokens, 100, 100) for i in range(60)]
        result[label] = asdict(utility(rows, ("demo", "json", "synthetic")))
    typer.echo(json_text({"source": "synthetic", "estimates": result}))


@efficiency_app.command("inspect")
def efficiency_inspect(database: Path, cohort: str, strategy_id: str, family: str, recipient: str,
                       scope: str = "live", overhead_tokens: float = 0.0, pooling: bool = True) -> None:
    """Inspect paired utility from a read-only scoped reliability database."""
    from .reliability import PairedEvidence
    from .utility import utility

    try:
        with ReliabilityStore(database, scope=scope, cohort=cohort, read_only=True) as store:
            found = store.db.execute("SELECT evidence FROM paired_evidence WHERE recipient=? ORDER BY task",
                                     (recipient,))
            observations = [PairedEvidence(**json.loads(encoded)) for (encoded,) in found]
            result = utility(observations, (strategy_id, family, recipient), overhead=overhead_tokens, pooling=pooling)
            decision = "suppress" if result.suppressed else "promote" if result.promotion else "abstain"
            typer.echo(json_text({**asdict(result), "decision": decision, "scope": scope,
                                  "snapshot_sha256": store.fingerprint()}))
    except (OSError, ValueError, sqlite3.Error) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@efficiency_app.command("dashboard")
def efficiency_dashboard(evaluation: Path, transfer: Path, output: Path) -> None:
    """Render a local dashboard from both completed exploratory reports."""
    from .efficiency_dashboard import render

    try:
        render(output, evaluation, transfer)
        typer.echo(str(output))
    except (OSError, ValueError, KeyError) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@efficiency_app.command("run")
def efficiency_run(stage: str, eligibility_run: Path, fit_run: Path, output: Path,
                   resume: bool = False, allow_external: bool = False) -> None:
    """Execute the registered efficiency or transfer pilot and export JSON and HTML."""
    from .efficiency_study import execute_study, fit_snapshot
    from .groq_free import credential

    key = ""
    try:
        if stage not in {"evaluation", "transfer"}:
            raise ValueError("Use evaluation or transfer")
        if allow_external:
            key = credential()
        report = execute_study(stage, output, fit_snapshot(eligibility_run, fit_run),
                               resume=resume, allow_external=allow_external)
        typer.echo(json_text({k: report[k] for k in ("pairs", "physical_arms", "exploratory_signal")}))
    except (OSError, ValueError, KeyError, sqlite3.Error, subprocess.SubprocessError) as error:
        message = str(error)
        error_console.print(message.replace(key, "[REDACTED]") if key else message, markup=False)
        raise typer.Exit(2) from None


@challenge_app.command("verify-registration")
def verify_challenge_registration() -> None:
    """Verify V3 panel and implementation hashes without loading prior datasets."""
    from .challenge_study import registered

    try:
        manifest, _ = registered()
        typer.echo(json_text(manifest["panels"]))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@challenge_app.command("run")
def challenge_run(stage: str, root: Path, resume: bool = False, allow_external: bool = False) -> None:
    """Run an eligible stage or inspect the sealed fit evidence with fit-results."""
    from .challenge_study import MODEL, PROFILE, REVISION, difficulty, execute_phase, phase_inputs
    from .study_v2_evaluation import EVAL_ARMS, evaluation_report

    key = ""
    try:
        if stage not in {"development", "learning", "fit", "evaluation", "fit-results"}:
            raise ValueError("Unknown challenge stage")
        root.mkdir(parents=True, exist_ok=True)
        phase = "evaluation" if stage == "fit-results" else stage
        state, tasks, schedule, prior, info = phase_inputs(phase, root, database=root / "reliability.sqlite")
        if info is not None:
            (root / "fit-results.json").write_text(json_text(info) + "\n", encoding="utf-8")
        if stage == "fit-results":
            typer.echo(json_text({k: info[k] for k in ("eligible_pairs", "weighted_activation", "snapshot")}))
            return
        if phase == "evaluation" and not info["weighted_activation"]:
            raise ValueError("No weighted strategy activates under the frozen challenge evidence")
        config = ModelProfile.resolve("groq", MODEL, None, REVISION)
        model, key = config.client(11, allow_external=allow_external, profile=PROFILE)
        try:
            rows = execute_phase(root / phase, state, tasks, schedule, model, key=key, resume=resume, prior=prior)
        finally:
            model.client.close()
        result = difficulty(rows) if phase == "development" else {
            "completed_arms": len(rows), "verified_arms": sum(r["success"] for r in rows)}
        if phase == "evaluation":
            build = {arm: (0 if arm == "plain" else state["learning_tokens"] if arm in
                           {"similarity", "shuffled_irrelevant"} else state["build_tokens"]) for arm in EVAL_ARMS}
            result = {**evaluation_report(rows, build), "design": state["design"]}
        (root / phase / "analysis.json").write_text(json_text(result) + "\n", encoding="utf-8")
        typer.echo(json_text(result))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
        message = str(error)
        error_console.print(message.replace(key, "[REDACTED]") if key else message, markup=False)
        raise typer.Exit(2) from None


@study_app.command("eligibility")
def study_eligibility(output: Path, resume: bool = False, allow_external: bool = False) -> None:
    """Run the registered Qwen V2 capability panel on Groq Free."""
    from .study_v2 import MODEL, PROFILE, REVISION, eligibility, panels, registration, run_phase

    key = ""
    try:
        pilot = Path("benchmarks/pilot-v1")
        manifest = registration(Path("EXPERIMENTAL_PROTOCOL_V2.md"), pilot)
        if manifest != json.loads(Path("benchmarks/development-v2/registration.json").read_text()):
            raise ValueError("V2 registration or pinned inputs differ")
        require_baseline(Path("smolagents"))
        tasks = panels(pilot)["eligibility"]
        config = ModelProfile.resolve("groq", MODEL, None, REVISION)
        model, key = config.client(11, allow_external=allow_external, profile=PROFILE)
        plan = [{"task_id": task.id, "arm": "plain", "hint": ""} for task in tasks]
        try:
            rows = run_phase(output, {**manifest, "phase": "eligibility"}, tasks, plan, model, key=key, resume=resume)
        finally:
            model.client.close()
        typer.echo(json_text(eligibility(rows, tasks)))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
        message = str(error)
        error_console.print(message.replace(key, "[REDACTED]") if key else message, markup=False)
        raise typer.Exit(2) from None


@study_app.command("fit")
def study_fit(eligibility_run: Path, output: Path, resume: bool = False, allow_external: bool = False) -> None:
    """Collect the registered three-arm fit panel after the capability gate."""
    from .study_v2 import MODEL, PROFILE, REVISION, run_phase
    from .study_v2_evaluation import fit_inputs, inputs, saved_timing

    key = ""
    try:
        manifest, samples = inputs()
        identity = strategy_identity("groq", MODEL, REVISION, PROFILE)
        state, _, plan, _ = fit_inputs(manifest, samples, eligibility_run, identity=identity)
        plan = saved_timing(output, plan, resume)
        config = ModelProfile.resolve("groq", MODEL, None, REVISION)
        model, key = config.client(11, allow_external=allow_external, profile=PROFILE)
        try:
            rows = run_phase(output, state, samples["fit"], plan, model, key=key, resume=resume)
        finally:
            model.client.close()
        typer.echo(json_text({"completed_arms": len(rows)}))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
        message = str(error)
        error_console.print(message.replace(key, "[REDACTED]") if key else message, markup=False)
        raise typer.Exit(2) from None


@study_app.command("fit-results")
def study_fit_results(eligibility_run: Path, fit_run: Path, database: Path) -> None:
    """Reconcile live receipts, persist eligible pairs and show activation status."""
    from .study_v2 import MODEL, PROFILE, REVISION
    from .study_v2_evaluation import inputs, process_fit

    try:
        manifest, samples = inputs()
        identity = strategy_identity("groq", MODEL, REVISION, PROFILE)
        result = process_fit(manifest, samples, eligibility_run, fit_run, database, identity=identity)
        result.pop("schedule")
        typer.echo(json_text(result))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@study_app.command("evaluate")
def study_evaluate(eligibility_run: Path, fit_run: Path, database: Path, output: Path,
                   resume: bool = False, allow_external: bool = False) -> None:
    """Run the frozen five-arm panel when the preregistered activation rule passes."""
    from .study_v2 import MODEL, PROFILE, REVISION, run_phase
    from .study_v2_evaluation import EVAL_ARMS, evaluation_report, inputs, process_fit, saved_timing

    key = ""
    try:
        manifest, samples = inputs()
        identity = strategy_identity("groq", MODEL, REVISION, PROFILE)
        result = process_fit(manifest, samples, eligibility_run, fit_run, database, identity=identity)
        if not result["weighted_activation"]:
            raise ValueError("The frozen fit evidence activates neither weighted policy on the registered tasks")
        state = {**manifest, "phase": "evaluation", **{field: result[field] for field in
                 ("fit_sha256", "snapshot_sha256", "capability_tokens", "build_tokens")}}
        schedule = saved_timing(output, result["schedule"], resume)
        config = ModelProfile.resolve("groq", MODEL, None, REVISION)
        model, key = config.client(11, allow_external=allow_external, profile=PROFILE)
        try:
            rows = run_phase(output, state, samples["evaluation"], schedule, model, key=key, resume=resume)
        finally:
            model.client.close()
        build = {arm: (0 if arm == "plain" else result["capability_tokens"] if arm in
                      {"similarity", "shuffled_irrelevant"} else result["build_tokens"]) for arm in EVAL_ARMS}
        report = evaluation_report(rows, build)
        (output / "analysis.json").write_text(json_text(report) + "\n", encoding="utf-8")
        typer.echo(json_text(report))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
        message = str(error)
        error_console.print(message.replace(key, "[REDACTED]") if key else message, markup=False)
        raise typer.Exit(2) from None


@efficiency_app.command("results")
@challenge_app.command("results")
@study_app.command("results")
def study_results(run: Path) -> None:
    """Inspect the published results or current durable arm counts without inference."""
    from collections import Counter

    try:
        manifest = json.loads((run / "run.json").read_text())
        checkpoint = run / "trials.jsonl"
        rows = [json.loads(line) for line in checkpoint.read_text().splitlines()] if checkpoint.exists() else []
        counts = Counter(row["arm"] for row in rows)
        successes = Counter(row["arm"] for row in rows if row["success"])
        analyses = {p.stem: json.loads(p.read_text()) for p in
                    (run / "eligibility.json", run / "summary.json", run / "analysis.json") if p.exists()}
        typer.echo(json_text({"phase": manifest["phase"], "planned": len(manifest["plan"]),
                              "completed": len(rows), "arm_counts": dict(counts),
                              "verified": dict(successes), **analyses}))
    except (OSError, ValueError, KeyError, TypeError) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@app.command("generate")
def generate_dataset(path: Path, seed: Annotated[list[int], typer.Option()],
                     per_template: Annotated[int, typer.Option(min=1)] = 4) -> None:
    """Create a new frozen suite in an unused directory."""
    try:
        seal = freeze(path, tuple(seed), per_template)
    except (OSError, ValueError) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None
    console.print(f"Frozen manifest {seal}")


@app.command("verify-dataset")
def verify_dataset(path: Path, manifest_sha256: str | None = None) -> None:
    """Verify the dataset seal, file hashes and split assignments."""
    try:
        seal, shards = load(path, manifest_sha256)
    except (OSError, ValueError, KeyError, TypeError) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None
    console.print(json_text({"manifest_sha256": seal, "counts": {split: len(rows) for split, rows in shards.items()}}),
                  markup=False)


@app.command()
def run(
    dataset: Path,
    output: Path,
    model: Annotated[str, typer.Option(envvar="AGENTFORGE_MODEL")],
    split: str = "validation",
    provider: Annotated[str, typer.Option(envvar="AGENTFORGE_PROVIDER")] = "ollama",
    base_url: Annotated[str | None, typer.Option(envvar="AGENTFORGE_BASE_URL")] = None,
    model_revision: Annotated[str | None, typer.Option(envvar="AGENTFORGE_MODEL_REVISION")] = None,
    allow_external: bool = False,
    output_parameter: str | None = None,
    omit_seed: bool = False,
    qualification: bool = False,
    resume: bool = False,
    local_context: Annotated[int | None, typer.Option(min=1)] = None,
    model_seed: int = 11,
    profile: str = "legacy",
    task_id: str | None = None,
    memory_db: Path | None = None,
    memory_mode: str | None = None,
    selection_mode: str | None = None,
    reliability_db: Path | None = None,
    reliability_cohort: str | None = None,
    extraction_tokens: Annotated[int | None, typer.Option(min=0)] = None,
    extraction_horizon: Annotated[int, typer.Option(min=1)] = 1,
    retrieval_tokens: Annotated[int, typer.Option(min=0)] = 0,
    token_penalty: Annotated[float, typer.Option(min=0)] = 0.001,
    strategy_context_limit: Annotated[int, typer.Option(min=1)] = 256,
    demo_memory: bool = False,
    limit: Annotated[int | None, typer.Option(min=1)] = None,
    manifest_sha256: str | None = None,
    checkout: Path = Path("smolagents"),
    max_actions: Annotated[int, typer.Option(min=1)] = 4,
    max_model_calls: Annotated[int, typer.Option(min=1)] = 5,
    max_tool_calls: Annotated[int, typer.Option(min=1)] = 5,
    max_total_tokens: Annotated[int, typer.Option(min=1)] = 8192,
    max_output_per_call: Annotated[int, typer.Option(min=1)] = 256,
    deadline_seconds: Annotated[float, typer.Option(min=0.001)] = 35.0,
) -> None:
    """Run stock smolagents and score each trial outside the model loop."""
    scope = "demo" if demo_memory else "research"
    if ((memory_db is None) != (memory_mode is None) or
            (memory_mode is not None and (memory_mode not in {"learn", "retrieve"} or split != SPLIT_BY_SCOPE[scope]))
            or (demo_memory and memory_db is None)):
        error_console.print("Use both memory options on learning tasks, or use --demo-memory on validation.")
        raise typer.Exit(2)
    if split not in SPLITS or (split == "heldout" and (not manifest_sha256 or limit is not None or task_id is not None)):
        error_console.print("Use a known split. Heldout runs require the published manifest hash and the entire split.")
        raise typer.Exit(2)
    if profile not in EXECUTION_PROFILES:
        error_console.print(f"Use one of {', '.join(EXECUTION_PROFILES)}.")
        raise typer.Exit(2)
    api_key = ""
    budget = Budget(max_actions, max_model_calls, max_tool_calls, max_total_tokens, max_output_per_call, deadline_seconds)
    try:
        weighted = selection_mode in {"reliability", "cost-aware"}
        if ((selection_mode not in {None, "plain"} and memory_mode != "retrieve")
                or (weighted and (reliability_db is None or not reliability_cohort))
                or (not weighted and (reliability_db is not None or reliability_cohort))
                or (qualification and selection_mode is not None)
                or (selection_mode == "cost-aware" and extraction_tokens is None)):
            raise ValueError("Weighted selection needs retrieval memory and a live reliability snapshot; cost-aware needs extraction usage")
        policy = SelectionPolicy(selection_mode or ("similarity" if memory_mode == "retrieve" else "plain"),
                                 strategy_context_limit, token_penalty, retrieval_tokens,
                                 extraction_tokens, extraction_horizon)
        resumable = qualification and provider == "groq"
        if resume and not resumable:
            raise ValueError("--resume is available for Groq qualification checkpoints")
        if provider == "groq" and split != "validation":
            raise ValueError("Groq development runs must use validation")
        if qualification and (split != "validation" or profile not in PROFILES or budget != Budget() or
                memory_db or limit or task_id or model_seed != 11 or
                manifest_sha256 not in (None, PILOT_SEAL) or
                (provider == "ollama" and local_context != CONTEXT_REQUIRED) or
                (provider != "ollama" and not model_revision)):
            raise ValueError("Qualification requires the registered validation sample, calibrated profile, standard budget and a pinned external revision or registered local context")
        provider_config = ModelProfile.resolve(provider, model, base_url, model_revision, output_parameter, not omit_seed)
        underlying, api_key = provider_config.client(model_seed, allow_external=allow_external, profile=profile)
        commit = require_baseline(checkout)
        seal, shards = load(dataset, PILOT_SEAL if qualification else manifest_sha256, validation_only=qualification or provider == "groq")
        metadata = provider_config.metadata(profile=profile)
        tasks = (sample(shards[split]) if qualification else
                 [task for task in shards[split] if task_id is None or task.id == task_id][:limit])
        if not tasks:
            raise ValueError("No tasks match the selection")
        if resume:
            if not (output / "checkpoint.sqlite").is_file():
                raise ValueError("No existing checkpoint at the output path")
        else:
            output.mkdir(parents=True, exist_ok=False)
    except (OSError, KeyError, TypeError, ValueError, subprocess.CalledProcessError) as error:
        message = str(error)
        if api_key:
            message = message.replace(api_key, "[REDACTED]")
        error_console.print(message, markup=False)
        raise typer.Exit(2) from None

    run_id = uuid4()
    identity = strategy_identity(provider, model, metadata.get("digest") or metadata.get("revision"), profile)
    lockfile = Path("uv.lock")
    manifest = {
        "arm": "similarity_memory" if memory_mode == "retrieve" else "stock_smolagents",
        "execution_profile": profile, "run_id": run_id.hex, "memory_mode": memory_mode,
        "memory_scope": scope if memory_db is not None else None,
        "extractor": EXTRACTOR if memory_db is not None else None, "upstream_commit": commit, "dataset_manifest_sha256": seal,
        "split": split, "task_ids": [task.id for task in tasks], "provider": provider, "model": model,
        "model_metadata": metadata, "model_seed": model_seed, "temperature": 0,
        "reasoning_effort": provider_config.reasoning_effort(profile),
        "budget": asdict(budget), "verifier": VERIFIER_VERSION, "verifier_sha256": source_digest("verifiers.py"),
        "runner_sha256": source_digest("runner.py"), "budget_sha256": source_digest("budget.py"),
        "lockfile_sha256": digest(lockfile.read_bytes()) if lockfile.is_file() else None,
        "versions": {name: importlib.metadata.version(name) for name in ("agentforge-bench", "smolagents", "openai")},
        "python": platform.python_version(), "system": platform.platform(),
        "run_kind": "live", "learning_phase": "capture" if memory_mode == "learn" else "none", "sdk_retries_enabled": False,
        "output_limit_parameter": provider_config.output_parameter, "send_seed": provider_config.send_seed,
        "qualification_plan": PLAN if qualification else None, "local_context": local_context,
    }
    if profile in CODE_PROFILES:
        manifest["code_execution_sha256"] = source_digest("guarded_python.py")
    if resumable:
        manifest["groq_runner_policy"] = {"pacing": PACING_POLICY, "retry": RETRY_POLICY,
                                          "sha256": source_digest("groq_free.py")}
        try:
            with open_checkpoint(output) as checkpoint:
                manifest = checkpoint.open_run(manifest, resume=resume)
                run_groq_checkpoint(checkpoint, manifest, tasks, underlying, budget, api_key)
        except (OSError, ValueError, sqlite3.Error) as error:
            message = str(error)
            error_console.print(message.replace(api_key, "[REDACTED]") if api_key else message, markup=False)
            raise typer.Exit(2) from None
        return
    rows = []
    try:
        memory = StrategyStore(memory_db, scope=scope) if memory_db else nullcontext()
        reliability = (ReliabilityStore(reliability_db, scope="live", cohort=reliability_cohort, read_only=True)
                       if weighted else nullcontext())
        with memory as store, reliability as evidence, (output / "trials.jsonl").open("x", encoding="utf-8") as log, Progress(console=console) as progress:
            if evidence and any(evidence.contains_recipient_task(identity, task.id) for task in tasks):
                raise ValueError("Weighted evaluation fixtures must be disjoint from the recipient's evidence")
            if selection_mode is not None:
                manifest.update(arm=selection_mode, selection_policy=asdict(policy), reliability_cohort=reliability_cohort,
                                reliability_snapshot_sha256=evidence.fingerprint() if evidence else None)
            (output / "run.json").write_text(json_text(manifest) + "\n", encoding="utf-8")
            bar = progress.add_task("Running smolagents", total=len(tasks))
            for task in tasks:
                # Retrieval uses public instructions only. Apply at most one compatible candidate.
                matches = store.search(task.instruction, family=task.family, model=identity,
                                       excluded_task=task.id, template=task.template) if memory_mode == "retrieve" and policy.mode != "plain" else []
                decision = select(task.instruction, matches, family=task.family, recipient=identity,
                                  policy=policy, store=evidence) if selection_mode is not None else None
                recipe = (decision.recipe if decision else None) if selection_mode is not None else next(iter(matches), None)
                attempt = execute(task, underlying, budget, output_parameter=manifest["output_limit_parameter"],
                                  secret=api_key, profile=profile,
                                  strategy_hint=recipe.description if recipe else "")
                row = score(task, attempt)
                row["execution_id"] = uuid5(run_id, task.id).hex
                row["applied_strategy_id"] = recipe.id if recipe else None
                if selection_mode is not None:
                    row["selection"] = asdict(decision) if decision else None
                if store:
                    row["recorded_strategy_id"] = store.record(
                        task, row, model=identity, applied=recipe, learn=memory_mode == "learn")
                log.write(json_text(row) + "\n")
                log.flush()
                rows.append(row)
                progress.advance(bar)
    except (OSError, ValueError, sqlite3.Error) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None
    summary = summarize(rows)
    (output / "summary.json").write_text(json_text(summary) + "\n", encoding="utf-8")
    if qualification:
        result = assess(rows, manifest["task_ids"], local_context=local_context)
        if provider == "ollama":
            result["local_guard_validation_pending"] = True
        (output / "qualification.json").write_text(json_text(result) + "\n", encoding="utf-8")
    table = Table("Measure", "Result")
    table.add_row("Verified successes", f"{summary['successes']}/{summary['trials']}")
    efficiency = summary["combined_tokens_per_success"]
    table.add_row("Combined tokens per success", "unavailable" if efficiency is None else f"{efficiency:,.1f}")
    table.add_row("Run artifacts", str(output))
    console.print(table)


def run_groq_checkpoint(checkpoint, manifest, tasks, model, budget, key):
    from uuid import UUID

    def publish():
        checkpoint.publish("trials.jsonl", "".join(json_text(row) + "\n" for row in rows))
        checkpoint.publish("summary.json", json_text(summarize(rows)) + "\n")
        checkpoint.publish("qualification.json", json_text(assess(rows, manifest["task_ids"])) + "\n")

    checkpoint.publish("run.json", json_text(manifest) + "\n")
    saved = checkpoint.rows()
    rows = []
    with Progress(console=console) as progress:
        bar = progress.add_task("Running Groq qualification", total=len(tasks))
        for task in tasks:
            if task.id in saved:
                row = saved[task.id]
                if row is None:
                    # A killed process may have made requests. Preserve unknown usage and
                    # a failed trial instead of rerunning and selecting only the later result.
                    row = score(task, {
                        "task_id": task.id, "family": task.family, "template": task.template,
                        "split": task.split, "dataset_seed": task.seed, "candidate": None,
                        "engine_state": "interrupted", "failure_category": "execution_error",
                        "elapsed_seconds": 0, "model_calls": 0, "tool_calls": 0,
                        "provider_retries": 0, "corrective_retries": 0, "error_followup_steps": 0,
                        "trace": {"requests": [{"token_source": "unavailable", "input_tokens": None,
                                               "output_tokens": None, "interruption_receipt": True}],
                                  "actions": [], "dispatched_tools": []},
                    })
                    row["execution_id"] = uuid5(UUID(hex=manifest["run_id"]), task.id).hex
                    checkpoint.commit(task.id, row)
            else:
                pace(rows)
                checkpoint.begin(task.id)
                attempt = execute(task, model, budget, profile=manifest.get("execution_profile", "calibrated"), secret=key,
                                  output_parameter=manifest["output_limit_parameter"])
                row = score(task, attempt)
                row["execution_id"] = uuid5(UUID(hex=manifest["run_id"]), task.id).hex
                checkpoint.commit(task.id, row)
            rows.append(row)
            publish()
            progress.advance(bar)
            if task.id not in saved:
                statuses = {request.get("http_status") for request in row["trace"]["requests"]
                            if not request.get("model_output_rejected")}
                if statuses & {400, 401, 402, 403, 404}:
                    raise ValueError("Groq rejected the request. The result is checkpointed. Review account or model access before resuming.")
    console.print(f"Verified successes {sum(row['success'] for row in rows)}/{len(rows)}")



@app.command("summarize-runs")
def summarize_runs(paths: list[Path]) -> None:
    """Rebuild a combined summary from compatible completed run directories."""
    try:
        runs = [
            (json.loads((path / "run.json").read_text()),
             [json.loads(line) for line in (path / "trials.jsonl").read_text().splitlines()])
            for path in paths
        ]
        result = combine_runs(runs)
    except (OSError, ValueError, KeyError, TypeError) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None
    typer.echo(json_text(result))


@reliability_app.command("import-live")
def import_live_evidence(dataset: Path, qualification_run: Path, exposure_run: Path,
                         database: Path, cohort: str) -> None:
    """Import eligible complete matched blocks from a qualified live exposure."""
    try:
        _, shards = load(dataset, PILOT_SEAL, validation_only=True)
        with ReliabilityStore(database, scope="live", cohort=cohort) as store:
            count = store.import_live(exposure_run, qualification_run, shards["validation"])
            typer.echo(json_text({"eligible_blocks": count, "snapshot_sha256": store.fingerprint()}))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@reliability_app.command("inspect")
def inspect_reliability(database: Path, cohort: str, strategy_id: str, family: str, recipient: str,
                        scope: str = "live") -> None:
    """Display paired posterior estimates and the reversible suppression history."""
    from .reliability import COMPARATORS, estimate

    try:
        with ReliabilityStore(database, scope=scope, cohort=cohort, read_only=True) as store:
            events = store.suppression_history(strategy_id, family, recipient)
            rows = store.rows(strategy_id, family, recipient)
            estimates = {arm: estimate(rows, arm) for arm in COMPARATORS}
            typer.echo(json_text({"snapshot_sha256": store.fingerprint(), "scope": scope,
                                  "comparisons": {arm: {**asdict(item), "supported": item.supported,
                                                        "harmful": item.harmful} for arm, item in estimates.items()},
                                  "suppressed": events[-1]["suppressed"] if events else False,
                                  "suppression_history": events}))
    except (OSError, ValueError, sqlite3.Error) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@reliability_app.command("rank")
def rank_strategies(database: Path, cohort: str, query: str, family: str, recipient: str,
                    strategy_key: Annotated[list[str], typer.Option()],
                    mode: str = "reliability", scope: str = "live",
                    extraction_tokens: int | None = None, extraction_horizon: int = 1,
                    retrieval_tokens: int = 0, token_penalty: float = 0.001, context_limit: int = 256) -> None:
    """Show ranked scores for an explicit reviewed candidate set and frozen evidence."""
    from .challenge_cases import RECIPES as CHALLENGE_RECIPES
    from .strategies import RECIPES

    try:
        catalog = {**RECIPES, **{recipe.key: recipe for recipe in CHALLENGE_RECIPES.values()}}
        if any(key not in catalog for key in strategy_key):
            raise ValueError("Every candidate key must belong to the reviewed catalog")
        policy = SelectionPolicy(mode, context_limit, token_penalty, retrieval_tokens, extraction_tokens, extraction_horizon)
        with ReliabilityStore(database, scope=scope, cohort=cohort, read_only=True) as store:
            decisions = [select(query, [catalog[key]], family=family, recipient=recipient, policy=policy, store=store)
                         for key in sorted(set(strategy_key))]
            ranked = sorted((choice for choice in decisions if choice), key=lambda c: (-c.utility, c.recipe.id))
            typer.echo(json_text({"scope": scope, "policy": asdict(policy), "snapshot_sha256": store.fingerprint(),
                                  "rankings": [asdict(choice) for choice in ranked],
                                  "abstained": len(decisions) - len(ranked)}))
    except (OSError, ValueError, sqlite3.Error) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@memory_app.command()
def inspect(database: Path) -> None:
    """Show strategies and linked execution evidence as JSON."""
    export(database)


@memory_app.command()
def export(database: Path, output: Path | None = None) -> None:
    """Export reviewed strategies and safe evidence to JSON."""
    try:
        with StrategyStore(database) as store:
            payload = json_text(store.export())
        if output is None:
            typer.echo(payload)
        else:
            with output.open("x", encoding="utf-8") as handle:
                handle.write(payload + "\n")
    except (OSError, ValueError, sqlite3.Error) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@memory_app.command()
def search(database: Path, query: str, family: str | None = None) -> None:
    """Search verified-source candidates using lexical similarity."""
    try:
        with StrategyStore(database) as store:
            typer.echo(json_text([{"id": recipe.id, **asdict(recipe)} for recipe in store.search(query, family=family)]))
    except (OSError, ValueError, sqlite3.Error) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@app.command("groq-models")
def groq_models(allow_external: bool = False) -> None:
    """List reviewed model IDs visible to the confirmed Free-plan Groq key."""
    from .groq_free import CANDIDATES

    try:
        config = ModelProfile.resolve("groq", CANDIDATES[0], None, None)
        client, _ = config.client(11, allow_external=allow_external)
        result = client.client.models.list(timeout=15)
        visible = {entry.id for entry in result.data}
        typer.echo(json_text({"reviewed_candidates": [model for model in CANDIDATES if model in visible]}))
    except ValueError as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None
    except Exception:
        error_console.print("Groq model discovery failed. Check key and project permissions.")
        raise typer.Exit(2) from None


@memory_app.command("seed-qualified")
def seed_qualified(dataset: Path, qualification_run: Path, database: Path) -> None:
    """Build an isolated validation snapshot from independently rescored Groq qualification receipts."""
    from .qualification import verify_run

    try:
        _, shards = load(dataset, PILOT_SEAL, validation_only=True)
        manifest = json.loads((qualification_run / "run.json").read_text())
        if manifest["provider"] != "groq" or database.exists():
            raise ValueError("Supply a Groq qualification and a new demo database path")
        recipient = {key: manifest[key] for key in
                     ("provider", "model", "model_metadata", "send_seed", "output_limit_parameter",
                      "execution_profile")}
        verify_run(qualification_run, shards["validation"], recipient=recipient, model_seed=11, budget=Budget())
        targets = {task.id: task for task in shards["validation"]}
        rows = [json.loads(line) for line in (qualification_run / "trials.jsonl").read_text().splitlines()]
        verified = [(targets[row["task_id"]], score(targets[row["task_id"]], row)) for row in rows]
        if any(row["success"] != original["success"] for (_, row), original in zip(verified, rows)):
            raise ValueError("Qualification verdicts differ from independent rescoring")
        identity = strategy_identity("groq", manifest["model"], manifest["model_metadata"]["revision"],
                                     manifest["execution_profile"])
        with StrategyStore(database, scope="demo") as store:
            for task, row in verified:
                store.record(task, row, model=identity)
        typer.echo(json_text({"scored_source_trials": len(verified), "database": str(database)}))
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
        error_console.print(str(error), markup=False)
        raise typer.Exit(2) from None


@app.command("exposure")
def exposure(
    dataset: Path,
    qualification_run: Path,
    memory_db: Path,
    output: Path,
    model: Annotated[str, typer.Option(envvar="AGENTFORGE_MODEL")],
    provider: Annotated[str, typer.Option(envvar="AGENTFORGE_PROVIDER")] = "ollama",
    base_url: Annotated[str | None, typer.Option(envvar="AGENTFORGE_BASE_URL")] = None,
    model_revision: Annotated[str | None, typer.Option(envvar="AGENTFORGE_MODEL_REVISION")] = None,
    allow_external: bool = False,
    output_parameter: str | None = None,
    omit_seed: bool = False,
    order_seed: int = 90210,
    profile: str = "calibrated",
    resume: bool = False,
    checkout: Path = Path("smolagents"),
) -> None:
    """Collect matched plain, similarity and irrelevant-control validation exposures."""
    from .exposure import collect, plan_exposures
    from .local_guard import breach, resources
    from .qualification import verify_run

    key = ""
    try:
        config = ModelProfile.resolve(provider, model, base_url, model_revision, output_parameter, not omit_seed)
        underlying, key = config.client(11, allow_external=allow_external, profile=profile)
        commit = require_baseline(checkout)
        seal, shards = load(dataset, PILOT_SEAL, validation_only=True)
        metadata = config.metadata(profile=profile)
        budget = Budget()
        recipient = {"provider": provider, "model": model, "model_metadata": metadata,
                     "send_seed": config.send_seed, "output_limit_parameter": config.output_parameter,
                     "execution_profile": profile}
        verify_run(qualification_run, shards["validation"], recipient=recipient, model_seed=11, budget=budget)
        identity = strategy_identity(provider, model, metadata.get("digest") or metadata.get("revision"), profile)
        with StrategyStore(memory_db) as store:
            snapshot = store.export()
        targets = shards["validation"]
        if provider == "groq":
            scheduled = {task.id for task in sample(targets)}
            targets = [task for task in targets if task.id not in scheduled]
        plan = plan_exposures(targets, snapshot, identity, order_seed=order_seed)
        if not plan["blocks"]:
            raise ValueError("No validation tasks have both an applicable strategy and a matched irrelevant control")

        checkpoint = None
        if provider == "ollama":
            origin = config.endpoint.removesuffix("/v1")
            initial = resources(origin)

            def checkpoint():
                current = resources(origin)
                if breach(initial, current) or any(
                        row["context_length"] != CONTEXT_REQUIRED or row["digest"] != metadata["digest"]
                        for row in current["resident_models"]):
                    raise ValueError("Local exposure resource or model identity guard reached")

        manifest = {**recipient, "upstream_commit": commit, "dataset_manifest_sha256": seal,
                    "verifier_sha256": source_digest("verifiers.py"),
                    "runner_sha256": source_digest("runner.py"),
                    "qualification_receipt_sha256": digest((qualification_run / "run.json").read_bytes()),
                    "qualification_trials_sha256": digest((qualification_run / "trials.jsonl").read_bytes())}
        if provider == "ollama":
            manifest["qualification_guard_sha256"] = digest(qualification_run.with_suffix(".guard.json").read_bytes())
        summary = collect(output, plan, shards["validation"], lambda _task, _arm: underlying, budget,
                          model=manifest, model_seed=11, run_kind="live",
                          secret=key, output_parameter=config.output_parameter, checkpoint=checkpoint, resume=resume,
                          profile=profile)
        typer.echo(json_text(summary))
    except (OSError, KeyError, TypeError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        message = str(error)
        error_console.print(message.replace(key, "[REDACTED]") if key else message, markup=False)
        raise typer.Exit(2) from None
