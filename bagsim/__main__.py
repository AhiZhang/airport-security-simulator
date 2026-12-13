"""Command-line interface without a GUI dependency."""

import argparse
from pathlib import Path

from .data import export, read_jobs
from .engine import plan, simulate
from .model import ElasticPool, parse_time
from .policies import POLICIES


def main() -> None:
    parser = argparse.ArgumentParser(prog="bagsim")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="运行 CSV 并导出追溯记录")
    run.add_argument("input", type=Path)
    run.add_argument("--lanes", type=int, default=2)
    run.add_argument("--policy", choices=POLICIES, default="shared")
    run.add_argument("--outage", nargs=3, metavar=("START", "DURATION", "GAP"), type=parse_time)
    run.add_argument("--elastic", nargs=2, metavar=("MIN", "JOBS_PER_LANE"), type=int)
    run.add_argument("--out", type=Path, default=Path("output"))
    report = commands.add_parser("course", help="课程样例、配置选择及停用对照")
    report.add_argument("--out", type=Path, default=Path("results/course"))
    commands.add_parser("gui", help="桌面演示")
    args = parser.parse_args()
    try:
        if args.command == "course":
            from .report import course_report

            course_report(args.out)
        elif args.command == "gui":
            from .gui import main as gui

            gui()
        else:
            windows = plan(args.lanes, *args.outage) if args.outage else ()
            pool = ElasticPool(*args.elastic) if args.elastic else None
            result = simulate(
                read_jobs(args.input), args.lanes, POLICIES[args.policy], windows, elastic=pool
            )
            for name, value in export(args.out, result).items():
                print(name, value)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
