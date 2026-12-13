"""Measure simulate() alone in fresh subprocesses, including full trace construction."""

import argparse
import gc
import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

from bagsim import POLICIES, simulate
from bagsim.data import write_table
from bagsim.workloads import PROFILES, generate


def peak_mib() -> float:
    """Lifetime peak resident set of the current process, including interpreter and input."""
    if sys.platform == "win32":
        import psutil

        return psutil.Process().memory_info().peak_wset / 2**20
    import resource

    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return value / (2**20 if sys.platform == "darwin" else 1024)


def cpu_name() -> str:
    if sys.platform == "win32":
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
        ) as key:
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
    if sys.platform == "linux" and Path("/proc/cpuinfo").exists():
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[-1].strip()
    return platform.processor() or platform.machine()


def trial(count: int, policy: str, profile: str, lanes: int, seed: int, rate: float) -> dict:
    jobs = generate(profile, count, seed, rate)
    input_peak = peak_mib()
    gc.collect()
    start = perf_counter()
    result = simulate(jobs, lanes, POLICIES[policy])
    elapsed = perf_counter() - start
    peak = peak_mib()
    if len(result.records) != count or result.samples[-1].completed != count:
        raise RuntimeError("任务数不匹配")
    return {
        "seconds": elapsed,
        "engine_jobs_per_second": count / elapsed,
        "input_phase_peak_mib": input_peak,
        "process_peak_mib": peak,
        "sample_count": len(result.samples),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[100000, 300000])
    parser.add_argument("--policies", choices=POLICIES, nargs="+", default=list(POLICIES))
    parser.add_argument("--lanes", type=int, default=8)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rate", type=float, default=1.6)
    parser.add_argument("--profile", choices=PROFILES, default="mixed")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--out", type=Path, default=Path("results/benchmark.csv"))
    args = parser.parse_args()
    if min(*args.sizes, args.repeats, args.lanes) <= 0:
        parser.error("sizes, repeats and lanes must be positive")
    environment = {
        "python": platform.python_version(),
        "implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu": cpu_name(),
        "logical_cpus": os.cpu_count(),
    }
    rows = []
    for count in args.sizes:
        for policy in args.policies:
            config = dict(
                count=count,
                policy=policy,
                profile=args.profile,
                lanes=args.lanes,
                seed=args.seed,
                rate=args.rate,
            )
            samples = []
            for i in range(args.repeats):
                cmd = [sys.executable, "-m", "scripts.benchmark", "--worker", json.dumps(config)]
                output = subprocess.check_output(cmd, text=True)
                data = json.loads(output)
                rows.append({**config, "trial": i + 1, **data, **environment})
                samples.append(data["seconds"])
                write_table(args.out, rows)
            print(count, policy, f"median {median(samples):.4f} s", flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        print(json.dumps(trial(**json.loads(sys.argv[2]))))
    else:
        main()
