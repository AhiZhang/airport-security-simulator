"""Experiments on the business system, independent of host timing."""

import argparse
from pathlib import Path

from bagsim import POLICIES, simulate
from bagsim.data import summary, write_table
from bagsim.workloads import PROFILES, generate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--lanes", type=int, default=8)
    parser.add_argument("--rate", type=float, default=1.6)
    parser.add_argument("--seeds", nargs="+", type=int, default=[42, 43, 44])
    parser.add_argument("--out", type=Path, default=Path("results/strategies.csv"))
    args = parser.parse_args()
    rows = []
    for profile in PROFILES:
        for seed in args.seeds:
            jobs = generate(profile, args.count, seed, args.rate)
            for policy in POLICIES.values():
                run = simulate(jobs, args.lanes, policy)
                rows.append({"profile": profile, "seed": seed, "rate": args.rate, **summary(run)})
    write_table(args.out, rows)
    print(f"{len(rows)} experiments -> {args.out}")


if __name__ == "__main__":
    main()
