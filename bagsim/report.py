"""Headless course figures. Import Matplotlib only for the reporting command."""

from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from .data import course, export, small, summary, write_table
from .engine import simulate
from .experiments import COURSE_POLICIES, capacity, outages
from .metrics import measure
from .model import Result, clock

COLORS = ("#087e83", "#e67838", "#515dc2", "#2477aa")


def plot(runs: dict[str, Result], path: Path, title: str) -> None:
    """Use a common observation interval for the queue, integral and lane timelines."""
    fig = Figure(figsize=(11, 4.8 + 1.5 * len(runs)), layout="constrained")
    queue, area, *axes = fig.subplots(2 + len(runs), sharex=True)
    fig.suptitle(title, fontsize=15, fontweight="bold", color="#163653")
    stop = max(
        [
            1,
            *(r.finish for r in runs.values()),
            *(o.window.end for r in runs.values() for o in r.outages),
        ]
    )
    for i, ((name, result), gantt) in enumerate(zip(runs.items(), axes, strict=True)):
        color = COLORS[i % len(COLORS)]
        points = [result.at(0), *result.samples, result.at(stop)]
        times = [float(p.time) for p in points]
        queue.step(times, [p.waiting for p in points], where="post", label=name, color=color)
        area.plot(times, [float(p.area) for p in points], color=color)
        for r in result.records:
            gantt.broken_barh(
                [(float(r.start), r.job.service)],
                (r.lane - 0.33, 0.66),
                facecolors=color,
                edgecolors="white",
                linewidth=0.55,
            )
            if len(result.records) <= 12:
                gantt.text(
                    float(r.start) + r.job.service / 2,
                    r.lane,
                    r.job.id,
                    ha="center",
                    va="center",
                    fontsize=9,
                    color="white",
                )
        labels = []
        for o in result.outages:
            w = o.window
            gantt.broken_barh(
                [(float(w.start), float(w.end - w.start))],
                (w.lane - 0.39, 0.78),
                facecolors="none",
                edgecolors="#b63845",
                linewidth=1.4,
            )
            if o.idle_start is not None:
                gantt.broken_barh(
                    [(float(o.idle_start), float(w.end - o.idle_start))],
                    (w.lane - 0.33, 0.66),
                    facecolors="#fdded7",
                    hatch="//",
                    edgecolors="#bd5148",
                )
            carry = o.continuing.job.id if o.continuing else "-"
            idle = f"[{clock(o.idle_start)},{clock(w.end)})" if o.idle_start is not None else "-"
            labels.append(
                f"L{w.lane} idle {idle}, active {carry}, W {result.at(w.start).area}"
                f" -> {result.at(w.end).area}"
            )
        gantt.set_title("   |   ".join(labels), loc="left", fontsize=8)
        gantt.set_ylabel(name.replace("_", " ") + "\nlane")
        gantt.set_yticks(range(1, result.lanes + 1))
        gantt.set_ylim(result.lanes + 0.55, 0.45)
    queue.set_ylabel("Waiting jobs")
    queue.yaxis.set_major_locator(MaxNLocator(integer=True))
    queue.legend(loc="upper right", ncols=len(runs), fontsize=8)
    area.set_ylabel("Cumulative wait W")
    for ax in fig.axes:
        ax.grid(axis="x", color="#dde6ef")
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.set_axisbelow(True)
        ax.set_xlim(0, float(stop))
    axes[-1].set_xlabel("Simulated time")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=135)


def course_report(path: Path) -> None:
    reference = {p.name: simulate(small(), 2, p) for p in COURSE_POLICIES}
    for name, run in reference.items():
        print("small", name, measure(run))
        export(path / "small" / name, run)
    plot(reference, path / "small.png", "Five bags  /  Two lanes")
    rows = []
    choices = []
    jobs = course()
    for policy in COURSE_POLICIES:
        runs, best = capacity(jobs, policy)
        choice = best if best is not None else "1–4 条均未达标"
        print(policy.name, "平均等待 ≤ 2 的最少通道", choice)
        choices.append({"policy": policy.name, "target": 2, "min_lanes": choice})
        for result in runs:
            rows.append(summary(result))
            export(path / f"{policy.name}_{result.lanes}", result)
        plot(
            {f"{r.lanes} lanes": r for r in runs},
            path / f"{policy.name}.png",
            f"72 bags  /  {policy.name.replace('_', ' ').title()}",
        )
    write_table(path / "capacity.csv", rows)
    write_table(path / "choices.csv", choices)
    comparison = outages(jobs, 3, 16, 6, 6)
    for name, run in comparison.items():
        export(path / "outages" / name, run)
    write_table(
        path / "outages.csv", [{"scenario": k, **summary(r)} for k, r in comparison.items()]
    )
    plot(
        comparison, path / "outages.png", "Shared FIFO  /  Planned outage in red, idle time hatched"
    )
