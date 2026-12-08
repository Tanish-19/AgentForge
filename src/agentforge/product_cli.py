"""Short commands for submissions and demonstrations."""

from importlib.metadata import version
from pathlib import Path
import sqlite3
import subprocess
import sys

import typer

from .efficiency_dashboard import render
from .groq_free import CANDIDATES, credential
from .product import DEMO, OFFLINE, POLICIES, PROGRAMS, SCENARIOS, inspect, read_submission, submit
from .project_reporting import cost_analysis, evidence_sections
from .runner import require_baseline
from .tasks import json_text

app = typer.Typer()
ERRORS = (OSError, ValueError, KeyError, TypeError, RecursionError, sqlite3.Error, subprocess.SubprocessError)


def fail(error):
    typer.echo(str(error), err=True)
    raise typer.Exit(2) from None


def emit(report, output):
    text = json_text(report)
    if output is not None:
        with output.open("x", encoding="utf-8") as handle:
            handle.write(text + "\n")
    typer.echo(text)


@app.command()
def doctor(groq: bool = False):
    """Check the local checkout, installed packages and optional Groq configuration."""
    try:
        upstream = require_baseline(Path("smolagents"))
        if groq:
            credential()
        emit({"python": sys.version.split()[0], "upstream_commit": upstream,
              "packages": {name: version(name) for name in ("agentforge-bench", "smolagents", "openai", "typer", "rich")},
              "groq_config": "Free-plan attestation present" if groq else "unchecked",
              "models": [OFFLINE, *CANDIDATES], "operations": sorted(PROGRAMS),
              "policies": list(POLICIES), "demo_scenarios": list(SCENARIOS)}, None)
    except ERRORS as error:
        fail(error)


@app.command()
def demo(policy: str = "cost-aware", scenario: str = "helpful", output: Path | None = None):
    """Run the deterministic JSON-count demonstration with synthetic evidence."""
    try:
        if output is not None and output.exists():
            raise ValueError("Choose an unused output path")
        emit(submit(DEMO, policy=policy, scenario=scenario), output)
    except ERRORS as error:
        fail(error)


@app.command("submit")
def submit_task(task: Path, model: str = OFFLINE, policy: str = "utility", scenario: str = "helpful",
                history: Path = Path("runs"), horizon: int = 60, allow_external: bool = False,
                output: Path | None = None):
    """Verify one JSON submission using the scripted model or opted-in Groq Free."""
    try:
        if output is not None and output.exists():
            raise ValueError("Choose an unused output path")
        emit(submit(read_submission(task), model=model, policy=policy, scenario=scenario,
                    history=history, horizon=horizon, allow_external=allow_external), output)
    except ERRORS as error:
        fail(error)


@app.command("inspect")
def inspect_strategy(operation: str, model: str = OFFLINE, policy: str = "utility", scenario: str = "helpful",
                     history: Path = Path("runs"), horizon: int = 60):
    """Show the candidate recipe, provenance, accuracy, utility and routing decision."""
    try:
        emit(inspect(operation, policy, model, scenario, history, horizon), None)
    except ERRORS as error:
        fail(error)


@app.command()
def costs(history: Path = Path("runs")):
    """Reproduce the break-even projections from the recorded efficiency report."""
    try:
        emit(cost_analysis(history), None)
    except ERRORS as error:
        fail(error)


@app.command()
def dashboard(output: Path, history: Path = Path("runs")):
    """Generate a static dashboard with archived evidence and synthetic examples."""
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        render(output, history / "efficiency-v1-evaluation", history / "efficiency-v1-transfer",
               supplement=evidence_sections(history), require_completed=False)
        typer.echo(str(output))
    except ERRORS as error:
        fail(error)
