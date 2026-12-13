"""Run from the repository root with python -m scripts.generate."""

import argparse
from pathlib import Path

from bagsim.data import course, save_jobs, small
from bagsim.workloads import PROFILES, generate


def main() -> None:
    parser = argparse.ArgumentParser(description="生成课程样例或指定负载")
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rate", type=float, default=1.6)
    parser.add_argument("--out", type=Path, default=Path("output/jobs.csv"))
    args = parser.parse_args()
    if args.profile:
        try:
            save_jobs(args.out, generate(args.profile, args.count, args.seed, args.rate))
        except ValueError as exc:
            parser.error(str(exc))
        return
    save_jobs(Path("examples/small.csv"), small())
    save_jobs(Path("examples/bags.csv"), course())


if __name__ == "__main__":
    main()
