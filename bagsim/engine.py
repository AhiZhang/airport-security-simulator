"""Finite, non-preemptive discrete-event engine. No GUI or wall clock dependency."""

from collections import deque
from collections.abc import Iterable
from heapq import heappop, heappush
from operator import attrgetter

from .model import (
    ElasticPool,
    Job,
    Outage,
    Result,
    Sample,
    Service,
    Time,
    Window,
    parse_time,
    positive,
)
from .policies import SHARED, Load, Strategy


def ordered(jobs: Iterable[Job]) -> list[tuple[int, Job]]:
    arrivals = list(enumerate(jobs, 1))
    seen = set()
    for seq, job in arrivals:
        if not isinstance(job, Job):
            raise ValueError(f"第 {seq} 项需要 Job")
        if job.id in seen:
            raise ValueError(f"重复编号 {job.id}（第 {seq} 项）")
        seen.add(job.id)
    # Stable sort preserves the source order within each arrival batch.
    arrivals.sort(key=lambda pair: pair[1].arrival)
    return arrivals


def plan(lanes: int, start: Time, duration: Time, gap: Time = 0) -> tuple[Window, ...]:
    """One equal-length outage per server. A zero gap means simultaneous."""
    positive(lanes, "通道数")
    if lanes < 2:
        raise ValueError("停用对比至少需要两条通道")
    start, duration, gap = map(parse_time, (start, duration, gap))
    return tuple(Window(i + 1, start + i * gap, start + i * gap + duration) for i in range(lanes))


def simulate(
    jobs: Iterable[Job],
    lanes: int,
    policy: Strategy = SHARED,
    windows: Iterable[Window] = (),
    *,
    elastic: ElasticPool | None = None,
) -> Result:
    """Run to the last completion, retaining one state per distinct event time."""
    positive(lanes, "通道数")
    arrivals = ordered(jobs)
    windows = sorted(windows, key=attrgetter("start", "lane"))
    shared = policy.route is None
    if windows and not shared:
        raise ValueError("计划停用仅适用于共享队列")
    if elastic and (not shared or windows or elastic.minimum > lanes):
        raise ValueError("弹性资源池要求无停用的共享队列，最小资源数不得超过通道数")
    boundaries: list[tuple[Time, bool, int]] = []
    previous: dict[int, Time] = {}
    for win in windows:
        if win.lane > lanes or previous.get(win.lane, 0) > win.start:
            raise ValueError("停用通道越界或同一通道窗口重叠")
        previous[win.lane] = win.end
        # At adjacent boundaries, end the previous outage before opening the next.
        boundaries.extend(((win.start, True, win.lane - 1), (win.end, False, win.lane - 1)))
    boundaries.sort()
    continuing: dict[tuple[Time, int], Service] = {}

    queues: list[deque[tuple[int, Job]]] = [deque() for _ in range(1 if shared else lanes)]
    loads = [Load() for _ in range(lanes)]
    active: list[Service | None] = [None] * lanes
    offline = [False] * lanes
    completions: list[tuple[Time, int]] = []
    ready = list(range(lanes)) if shared else []
    in_heap = [shared] * lanes

    def offer(i: int) -> None:
        if not in_heap[i] and not offline[i] and active[i] is None and (shared or queues[i]):
            heappush(ready, i)
            in_heap[i] = True

    records: list[Service] = []
    samples: list[Sample] = []
    cursor = boundary = waiting = completed = 0
    now: Time = 0
    area: Time = 0
    size = len(arrivals)
    while completed < size:
        future = []
        if cursor < size:
            future.append(arrivals[cursor][1].arrival)
        if completions:
            future.append(completions[0][0])
        if boundary < len(boundaries):
            future.append(boundaries[boundary][0])
        if not future:
            raise RuntimeError("存在未完成任务且无可推进事件")
        previous_time, now = now, min(future)
        area += waiting * (now - previous_time)

        while completions and completions[0][0] == now:
            _, i = heappop(completions)
            active[i] = None
            if not shared:
                loads[i].count -= 1
            completed += 1
            offer(i)

        while boundary < len(boundaries) and boundaries[boundary][0] == now:
            _, blocked, i = boundaries[boundary]
            offline[i] = blocked
            if blocked:
                current = active[i]
                if current is not None:
                    continuing[now, i + 1] = current
            else:
                offer(i)
            boundary += 1

        while cursor < size and arrivals[cursor][1].arrival == now:
            item = arrivals[cursor]
            if policy.route is None:
                queues[0].append(item)
            else:
                i = policy.route(cursor, now, loads)
                if type(i) is not int or not 0 <= i < lanes:
                    raise ValueError(f"{policy.name} 返回了非法通道索引 {i}")
                queues[i].append(item)
                loads[i].count += 1
                if policy.knows_duration:
                    # No downtime or preemption on private queues. Work drains at unit rate.
                    loads[i].committed_until = max(now, loads[i].committed_until) + item[1].service
                offer(i)
            waiting += 1
            cursor += 1

        allocated = elastic.target(len(completions), waiting, lanes) if elastic else lanes
        while waiting and ready and len(completions) < allocated:
            i = heappop(ready)
            in_heap[i] = False
            # An idle resource can go offline while its heap entry still exists.
            if offline[i]:
                continue
            seq, job = queues[0 if shared else i].popleft()
            record = Service(job, seq, i + 1, now, now + job.service)
            records.append(record)
            active[i] = record
            heappush(completions, (record.finish, i))
            waiting -= 1

        if waiting < 0 or cursor != waiting + len(completions) + completed:
            raise RuntimeError("事件处理后任务数量不守恒")
        samples.append(Sample(now, waiting, len(completions), completed, area, allocated))

    outages = tuple(Outage(w, continuing.get((w.start, w.lane))) for w in windows)
    return Result(
        policy.name, lanes, tuple(records), tuple(samples), outages, policy.knows_duration, elastic
    )
