"""Course workloads and self-contained UTF-8 CSV files."""

import csv
from collections.abc import Iterable, Sequence
from dataclasses import asdict
from fractions import Fraction
from pathlib import Path

from .metrics import measure
from .model import Job, Result, clock, parse_time

HEADER = ("id", "arrival", "service")


def small() -> list[Job]:
    pairs = [(0, 4), (0, 2), (1, 3), (2, 1), (4, 2)]
    return [Job(f"B{i}", a, s) for i, (a, s) in enumerate(pairs, 1)]


def course() -> list[Job]:
    return [Job(f"B{i:03}", 14 * (i // 12) + (i % 12) // 3, 1 + (7 * i) % 5) for i in range(72)]


def read_jobs(path: str | Path) -> list[Job]:
    jobs = []
    seen = set()
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        try:
            if tuple(v.strip() for v in next(reader, ())) != HEADER:
                raise ValueError("表头应为 id,arrival,service")
            for row in reader:
                if not row:
                    continue
                if len(row) != 3:
                    raise ValueError("每行需要三列")
                name, arrival, service = (s.strip() for s in row)
                if not service.isdecimal():
                    raise ValueError("服务时长必须是正整数")
                job = Job(name, parse_time(arrival), int(service))
                if job.id in seen:
                    raise ValueError(f"重复编号 {job.id}")
                seen.add(job.id)
                jobs.append(job)
        except (csv.Error, ValueError) as exc:
            raise ValueError(f"CSV 第 {reader.line_num} 行错误，{exc}") from exc
    return jobs


def write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        for row in rows:
            writer.writerow(clock(v) if isinstance(v, Fraction) else v for v in row)


def save_jobs(path: Path, jobs: Iterable[Job]) -> None:
    write_csv(path, HEADER, ((j.id, j.arrival, j.service) for j in jobs))


def summary(result: Result) -> dict[str, object]:
    fields = asdict(measure(result))
    if result.elastic:
        fields.update(asdict(result.elastic))
        resource_time = result.resource_time
        fields["resource_time"] = resource_time
        fields["pool_utilization"] = (
            float(sum(r.job.service for r in result.records) / resource_time)
            if resource_time
            else 0.0
        )
    fields.update({f"util_{i}": u for i, u in enumerate(fields.pop("utilization"), 1)})
    return {
        "policy": result.policy,
        "lanes": result.lanes,
        "knows_duration": result.knows_duration,
        **fields,
    }


def write_table(path: Path, rows: list[dict[str, object]]) -> None:
    keys = list(dict.fromkeys(key for row in rows for key in row))
    write_csv(path, keys, ([row.get(k) for k in keys] for row in rows))


def export(path: Path, result: Result) -> dict[str, object]:
    """Write an auditable run, including queue states and outage accounting."""
    write_csv(
        path / "services.csv",
        ("sequence", *HEADER, "lane", "start", "finish", "wait"),
        (
            (r.sequence, r.job.id, r.job.arrival, r.job.service, r.lane, r.start, r.finish, r.wait)
            for r in sorted(result.records, key=lambda r: r.sequence)
        ),
    )
    write_csv(
        path / "queue.csv",
        ("time", "waiting", "busy", "completed", "cumulative_wait", "allocated"),
        ((s.time, s.waiting, s.busy, s.completed, s.area, s.allocated) for s in result.samples),
    )
    metrics = summary(result)
    write_table(path / "summary.csv", [metrics])
    rows = []
    for outage in result.outages:
        win = outage.window
        a, b = result.at(win.start).area, result.at(win.end).area
        rows.append(
            (
                win.lane,
                win.start,
                win.end,
                outage.continuing.job.id if outage.continuing else None,
                outage.idle_start,
                win.end if outage.idle_start is not None else None,
                a,
                b,
                b - a,
                result.at(result.finish).area,
            )
        )
    write_csv(
        path / "outages.csv",
        (
            "lane",
            "start",
            "end",
            "continuing",
            "idle_start",
            "idle_end",
            "wait_at_start",
            "wait_at_end",
            "increase",
            "wait_final",
        ),
        rows,
    )
    return metrics
