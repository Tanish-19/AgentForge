"""Run the registered calibration screen on the workspace Ollama server."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[2]
STUDY = Path(__file__).resolve().parent
DATASET_SEAL = "79b8382c7446d0788568f6dd619acf1ecbe1389b1119867066c230deba8b3f4d"


def inspect(command):
    return subprocess.run(command, capture_output=True, text=True, check=False).stdout


def read_api(endpoint, path):
    with urlopen(f"{endpoint}/{path}", timeout=2) as response:
        return json.load(response)


def resources(endpoint):
    pressure = inspect(["/usr/bin/memory_pressure", "-Q"])
    percentage = re.search(r"free percentage: (\d+)%", pressure)
    swap = re.search(r"used\s*=\s*([0-9.]+)M", inspect(["/usr/sbin/sysctl", "-n", "vm.swapusage"]))
    stats = inspect(["/usr/bin/vm_stat"])
    swapouts = re.search(r"Swapouts:\s*(\d+)", stats)
    return {"free_percent": int(percentage[1]) if percentage else None,
            "swap_used_mib": float(swap[1]) if swap else None,
            "swapouts_pages": int(swapouts[1]) if swapouts else None,
            "resident_models": read_api(endpoint, "api/ps")["models"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--endpoint", default="http://127.0.0.1:11455")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cli", type=Path, default=ROOT / ".venv-agentforge/bin/agentforge")
    parser.add_argument("--four-b-only", action="store_true", help="Separate 4B feasibility probe")
    args = parser.parse_args()
    inventory = {m["name"]: m["digest"] for m in read_api(args.endpoint, "api/tags")["models"]}
    initial = resources(args.endpoint)
    if initial["free_percent"] is None or initial["free_percent"] < 10:
        raise SystemExit("Memory preflight failed")
    args.output.mkdir(parents=True, exist_ok=False)
    arms = (("qwen3:1.7b", "legacy"), ("qwen3:1.7b", "calibrated"), ("qwen3:4b", "calibrated"))
    for tag, profile in arms[-1:] if args.four_b_only else arms:
        name = f"{tag.replace(':', '-')}-{profile}"
        command = [str(args.cli.resolve()), "run", "benchmarks/pilot-v1", str((args.output / name).resolve()),
                   "--model", tag, "--profile", profile, "--model-revision", inventory[tag],
                   "--base-url", f"{args.endpoint}/v1", "--model-seed", "11", "--limit", "6",
                   "--manifest-sha256", DATASET_SEAL]
        with (args.output / f"{name}-resources.jsonl").open("x") as evidence, subprocess.Popen(command, cwd=ROOT) as run:
            try:
                while True:
                    sample = resources(args.endpoint)
                    evidence.write(json.dumps(sample) + "\n")
                    evidence.flush()
                    swap, start = sample["swap_used_mib"], initial["swap_used_mib"]
                    swapouts, start_pages = sample["swapouts_pages"], initial["swapouts_pages"]
                    paging = (swapouts - start_pages) / 64 if None not in (swapouts, start_pages) else 0
                    growth = swap - start if None not in (swap, start) else paging
                    if (sample["free_percent"] is not None and sample["free_percent"] < 10) or growth > 512:
                        raise RuntimeError(f"Local resource guard reached during {name}")
                    rc = run.poll()
                    if rc is not None:
                        if rc:
                            raise RuntimeError(f"{name} exited with {rc}")
                        break
                    time.sleep(0.75)
            finally:
                if run.poll() is None:
                    run.terminate()


if __name__ == "__main__":
    main()
