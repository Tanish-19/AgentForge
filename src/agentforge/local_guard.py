"""Read-only macOS resource sampling and local qualification evidence."""

import json
from pathlib import Path
import re
import subprocess
from urllib.request import urlopen

from .tasks import digest


def resources(endpoint: str) -> dict:
    def read(command):
        return subprocess.run(command, capture_output=True, text=True, timeout=3, check=False).stdout

    pressure = re.search(r"free percentage: (\d+)%", read(["/usr/bin/memory_pressure", "-Q"]))
    swap = re.search(r"used\s*=\s*([0-9.]+)M", read(["/usr/sbin/sysctl", "-n", "vm.swapusage"]))
    stats = read(["/usr/bin/vm_stat"])
    pages = re.search(r"Swapouts:\s*(\d+)", stats)
    size = re.search(r"page size of (\d+) bytes", stats)
    with urlopen(f"{endpoint}/api/ps", timeout=3) as response:
        models = json.load(response)["models"]
    if pressure is None or (swap is None and (pages is None or size is None)):
        raise ValueError("Required memory or swap telemetry is unavailable")
    return {"free_percent": int(pressure[1]), "swap_used_mib": float(swap[1]) if swap else None,
            "swapout_mib": int(pages[1]) * int(size[1]) / 1048576 if pages and size else None,
            "resident_models": [{key: model.get(key) for key in
                                ("name", "digest", "size", "size_vram", "context_length")} for model in models]}


def breach(initial: dict, sample: dict) -> bool:
    if initial["swap_used_mib"] is not None and sample["swap_used_mib"] is not None:
        growth = sample["swap_used_mib"] - initial["swap_used_mib"]
    elif initial["swapout_mib"] is not None and sample["swapout_mib"] is not None:
        growth = sample["swapout_mib"] - initial["swapout_mib"]
    else:
        return True
    return sample["free_percent"] < 10 or growth > 512 or len(sample["resident_models"]) > 1


def verify_guard(run: Path, context: int | None) -> None:
    guard = json.loads(run.with_suffix(".guard.json").read_text())
    samples = guard["samples"]
    manifest = json.loads((run / "run.json").read_text())
    residency = [model for sample in samples for model in sample["resident_models"]]
    if (not guard["complete"] or guard.get("stop") is not None or len(samples) < 2 or not residency or
            any(breach(samples[0], sample) for sample in samples) or
            any(model["context_length"] != context or model["digest"] != manifest["model_metadata"]["digest"]
                for model in residency) or
            guard["run_sha256"] != digest((run / "run.json").read_bytes()) or
            guard["trials_sha256"] != digest((run / "trials.jsonl").read_bytes())):
        raise ValueError("The local run did not pass the registered resource guard")
