"""Draw the figures used in the lab report from the exported CSV files."""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

SHARED, FIXED = "共享队列", "固定分流"
BAR = {"facecolors": "#bcd5eb", "edgecolors": "#3f6f9c", "linewidth": 0.6}


def rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def queue(ax, run: Path, stop: float, **style) -> None:
    data = rows(run / "queue.csv")
    times = [0.0, *(float(r["time"]) for r in data), stop]
    waiting = [0, *(int(r["waiting"]) for r in data)]
    ax.step(times, [*waiting, waiting[-1]], where="post", linewidth=1.1, **style)
    ax.set_ylim(bottom=0)
    ax.yaxis.get_major_locator().set_params(integer=True, nbins=4)


def gantt(ax, run: Path, *, names: bool = False) -> None:
    data = rows(run / "services.csv")
    for r in data:
        lane, start, length = int(r["lane"]), float(r["start"]), float(r["service"])
        ax.broken_barh([(start, length)], (lane - 0.3, 0.6), **BAR)
        if names:
            ax.text(start + length / 2, lane, r["id"], ha="center", va="center")
    for r in rows(run / "outages.csv"):
        lane, start, end = int(r["lane"]), float(r["start"]), float(r["end"])
        ax.broken_barh(
            [(start, end - start)],
            (lane - 0.42, 0.84),
            facecolors="none",
            edgecolors="black",
            linestyle="--",
            linewidth=0.8,
        )
        if r["idle_start"]:
            idle = float(r["idle_start"])
            ax.broken_barh(
                [(idle, end - idle)],
                (lane - 0.3, 0.6),
                facecolors="none",
                edgecolors="gray",
                hatch="////",
                linewidth=0,
            )
    lanes = max(int(r["lane"]) for r in data)
    ax.set_yticks(range(1, lanes + 1), [f"通道{i}" for i in range(1, lanes + 1)])
    ax.set_ylim(lanes + 0.6, 0.4)


def finish(fig, path: Path, stop: float, step: int) -> None:
    for ax in fig.axes:
        ax.set_xlim(0, stop)
        ax.set_xticks(range(0, int(stop) + 1, step))
    fig.axes[-1].set_xlabel("时刻（时间单位）")
    fig.savefig(path, dpi=220)
    plt.close(fig)


def draw(source: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    installed = set(font_manager.get_font_names())
    fonts = [f for f in ("SimSun", "Songti SC", "Noto Serif CJK SC") if f in installed]
    fonts.append("DejaVu Sans")
    plt.rcParams.update({"font.family": fonts, "font.size": 9, "hatch.linewidth": 0.5})

    fig, axes = plt.subplots(3, figsize=(6, 3.9), sharex=True, layout="constrained")
    queue(axes[0], source / "small/shared", 9, color="black", label=SHARED)
    queue(axes[0], source / "small/round_robin", 9, color="red", linestyle="--", label=FIXED)
    axes[0].set_ylabel("等待件数")
    axes[0].set_ylim(0, 1.6)
    axes[0].legend(loc="upper right", ncols=2, frameon=False)
    for ax, name, title in zip(axes[1:], ("shared", "round_robin"), (SHARED, FIXED), strict=True):
        gantt(ax, source / "small" / name, names=True)
        ax.set_title(title, fontsize=9)
    finish(fig, out / "small.png", 9, 1)

    fig, axes = plt.subplots(4, figsize=(6, 5.2), layout="constrained")
    for lanes, ax in enumerate(axes, 1):
        stop = max(float(rows(source / f"{p}_{lanes}/queue.csv")[-1]["time"]) for p in POLICIES)
        queue(ax, source / f"shared_{lanes}", stop, color="black", label=SHARED)
        queue(ax, source / f"round_robin_{lanes}", stop, color="red", linestyle="--", label=FIXED)
        ax.set_xlim(0, stop)
        ax.set_title(f"{lanes} 条通道", fontsize=9)
        ax.set_ylabel("等待件数")
    axes[0].legend(loc="upper right", frameon=False)
    axes[-1].set_xlabel("时刻（时间单位）")
    fig.savefig(out / "capacity.png", dpi=220)
    plt.close(fig)

    fig, axes = plt.subplots(2, figsize=(6, 3.3), sharex=True, layout="constrained")
    for ax, name, title in zip(axes, POLICIES, (SHARED, FIXED), strict=True):
        gantt(ax, source / f"{name}_4")
        ax.set_title(title, fontsize=9)
    finish(fig, out / "gantt.png", 84, 7)

    fig, axes = plt.subplots(
        5, figsize=(6, 6), sharex=True, layout="constrained", height_ratios=[1, 1, 1, 1.25, 1.25]
    )
    cases = [("baseline", "不停用"), ("simultaneous", "同时停用"), ("staggered", "错峰停用")]
    for ax, (name, title) in zip(axes, cases, strict=False):
        queue(ax, source / "outages" / name, 83, color="black")
        ax.set_ylim(0, 11)
        ax.set_ylabel("等待件数")
        ax.set_title(f"{title}：队列长度", fontsize=9)
    for ax, (name, title) in zip(axes[3:], cases[1:], strict=True):
        gantt(ax, source / "outages" / name)
        ax.set_title(f"{title}：通道工作时间", fontsize=9)
    finish(fig, out / "outages.png", 83, 10)


POLICIES = ("shared", "round_robin")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("results/course"))
    parser.add_argument("--out", type=Path, default=Path("results/figures"))
    args = parser.parse_args()
    draw(args.source, args.out)
    print("图已保存到", args.out)


if __name__ == "__main__":
    main()
