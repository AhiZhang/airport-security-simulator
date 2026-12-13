"""Controlled experiments always reuse the same input jobs."""

from collections.abc import Iterator, Sequence

from .data import summary
from .engine import plan, simulate
from .model import Job, Result, Time
from .policies import POLICIES, ROUND_ROBIN, SHARED, Strategy

COURSE_POLICIES = (SHARED, ROUND_ROBIN)


def _capacity_trials(
    jobs: Sequence[Job], policy: Strategy, target: Time = 2
) -> Iterator[tuple[Result, bool]]:
    for n in range(1, 5):
        result = simulate(jobs, n, policy)
        # Compare sums to avoid rounding a borderline mean down to the threshold.
        yield result, result.at(result.finish).area <= len(jobs) * target


def capacity(
    jobs: Sequence[Job], policy: Strategy, target: Time = 2
) -> tuple[list[Result], int | None]:
    trials = list(_capacity_trials(jobs, policy, target))
    best = next((r.lanes for r, ok in trials if ok), None)
    return [r for r, _ in trials], best


def _outage_trials(
    jobs: Sequence[Job], lanes: int, start: Time, duration: Time, gap: Time
) -> Iterator[tuple[str, Result]]:
    if gap <= 0:
        raise ValueError("错峰间隔必须大于 0")
    together = plan(lanes, start, duration)
    staggered = plan(lanes, start, duration, gap)
    yield "baseline", simulate(jobs, lanes)
    yield "simultaneous", simulate(jobs, lanes, windows=together)
    yield "staggered", simulate(jobs, lanes, windows=staggered)


def outages(
    jobs: Sequence[Job], lanes: int, start: Time, duration: Time, gap: Time
) -> dict[str, Result]:
    return dict(_outage_trials(jobs, lanes, start, duration, gap))


def comparison_rows(
    kind: str, jobs: Sequence[Job], lanes: int, parameters: tuple[Time, ...] = ()
) -> list[dict[str, object]]:
    """Build only summary rows, releasing large traces between runs."""
    if kind == "policy":
        return [summary(simulate(jobs, lanes, p)) for p in POLICIES.values()]
    rows = []
    if kind == "capacity":
        for policy in COURSE_POLICIES:
            group = []
            best = None
            for result, ok in _capacity_trials(jobs, policy):
                if best is None and ok:
                    best = result.lanes
                group.append(summary(result))
            rows.extend({"recommend": best or "均未达标", **row} for row in group)
    elif kind == "outage":
        start, duration, gap = parameters
        for name, result in _outage_trials(jobs, lanes, start, duration, gap):
            rows.append(
                {
                    "scenario": name,
                    "total_wait": result.at(result.finish).area,
                    **summary(result),
                    "outage_start": start if result.outages else "",
                    "duration": duration if result.outages else "",
                    "gap": gap if name == "staggered" else 0,
                }
            )
    else:
        raise ValueError("未知对照实验")
    return rows
