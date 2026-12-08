"""Supervise the single sequential, validation-only local screen on macOS."""

import argparse
import json
from pathlib import Path
import subprocess
import time

from agentforge.local_guard import breach, resources
from agentforge.tasks import digest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", default="qwen3:1.7b")
    parser.add_argument("--revision", default="8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7")
    parser.add_argument("--cli", default=".venv-agentforge/bin/agentforge")
    args = parser.parse_args()
    root = "http://127.0.0.1:11455"
    initial = resources(root)
    if initial["resident_models"] or breach(initial, initial):
        raise SystemExit("Require an idle Ollama worker and passing memory preflight")
    with args.output.with_suffix(".guard.json").open("x") as die:
        report = {"samples": [initial], "complete": False, "stop": None}
        command = [args.cli, "run", "benchmarks/pilot-v1", str(args.output), "--qualification",
                   "--local-context", "2048", "--profile", "calibrated", "--model", args.model,
                   "--model-revision", args.revision, "--base-url", f"{root}/v1"]
        try:
            with subprocess.Popen(command) as run:
                try:
                    while True:
                        sample = resources(root)
                        report["samples"].append(sample)
                        if breach(initial, sample):
                            report["stop"] = "hardware_guard"
                            break
                        rc = run.poll()
                        if rc is not None:
                            report["complete"] = rc == 0
                            if rc:
                                report["stop"] = "runner_exit"
                            break
                        time.sleep(0.75)
                finally:
                    if run.poll() is None:
                        run.terminate()
        finally:
            for label, filename in (("run", "run.json"), ("trials", "trials.jsonl")):
                path = args.output / filename
                if path.is_file():
                    report[f"{label}_sha256"] = digest(path.read_bytes())
            json.dump(report, die, indent=2)
            die.write("\n")
    if not report["complete"]:
        raise SystemExit("Qualification stopped. Inspect the resource sidecar.")


if __name__ == "__main__":
    main()
