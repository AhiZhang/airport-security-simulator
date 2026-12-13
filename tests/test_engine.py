"""Compare observable behavior with independent schedules and trace identities."""

from random import Random

import pytest

from bagsim import POLICIES, ROUND_ROBIN, SHARED, Job, Strategy, Window, plan, simulate
from bagsim.data import course, read_jobs, small
from bagsim.experiments import COURSE_POLICIES, capacity, outages
from bagsim.metrics import measure


def audit(jobs, result):
    assert len(result.records) == len(jobs)
    assert sorted(r.sequence for r in result.records) == list(range(1, len(jobs) + 1))
    end = [0] * result.lanes
    for r in result.records:
        assert jobs[r.sequence - 1] == r.job
        assert 1 <= r.lane <= result.lanes
        assert r.start >= max(end[r.lane - 1], r.job.arrival)
        assert r.wait >= 0
        assert r.finish - r.start == r.job.service
        end[r.lane - 1] = r.finish
        for o in result.outages:
            if o.window.lane == r.lane:
                assert not o.window.start <= r.start < o.window.end
    assert result.finish == max(end)
    assert result.at(result.finish).completed == len(jobs)
    assert result.at(result.finish).area == sum(r.wait for r in result.records)
    # Sweep three independently sorted sets to check every event in O(n log n).
    arrivals = sorted(j.arrival for j in jobs)
    starts = sorted(r.start for r in result.records)
    finishes = sorted(r.finish for r in result.records)
    a = b = c = 0
    last = -1
    for s in result.samples:
        assert s.time > last
        last = s.time
        while a < len(jobs) and arrivals[a] <= s.time:
            a += 1
        while b < len(jobs) and starts[b] <= s.time:
            b += 1
        while c < len(jobs) and finishes[c] <= s.time:
            c += 1
        assert (s.waiting, s.busy, s.completed) == (a - b, b - c, c)
    assert a == b == c == len(jobs)


@pytest.mark.parametrize(
    "strategy,lanes,waits,expected,util",
    [
        (SHARED, [1, 2, 2, 1, 1], [0, 0, 1, 2, 1], (0.8, 2, 7), (1, 5 / 7)),
        (ROUND_ROBIN, [1, 2, 1, 2, 1], [0, 0, 3, 0, 3], (1.2, 3, 9), (1, 1 / 3)),
    ],
)
def test_small(strategy, lanes, waits, expected, util):
    jobs = read_jobs("examples/small.csv")
    assert jobs == small()
    run = simulate(jobs, 2, strategy)
    audit(jobs, run)
    records = sorted(run.records, key=lambda r: r.sequence)
    assert [r.lane for r in records] == lanes
    assert [r.wait for r in records] == waits
    stats = measure(run)
    assert (stats.mean_wait, stats.max_wait, stats.finish) == expected
    assert stats.utilization == util


def test_exact_samples_and_same_clock():
    run = simulate(small(), 2)
    assert [(s.time, s.waiting) for s in run.samples] == [
        (0, 0),
        (1, 1),
        (2, 1),
        (4, 1),
        (5, 0),
        (7, 0),
    ]
    jobs = [Job("late", 3, 1), Job("first", 0, 3), Job("second", 0, 3), Job("other", 3, 1)]
    for strategy in COURSE_POLICIES:
        run = simulate(jobs, 2, strategy)
        assert [(r.sequence, r.lane) for r in run.records] == [(2, 1), (3, 2), (1, 1), (4, 2)]
        assert [s.time for s in run.samples] == [0, 3, 4]
        audit(jobs, run)


def reference(jobs, k, strategy, windows=()):
    """Slow integer-clock oracle, independent of heaps and event batching."""
    free = [0] * k
    expected = []
    pending = []
    t = 0
    by_time = sorted(enumerate(jobs, 1), key=lambda pair: pair[1].arrival)
    rank = 0
    while len(expected) < len(jobs):
        while rank < len(jobs) and by_time[rank][1].arrival == t:
            pending.append((rank % k, *by_time[rank]))
            rank += 1
        for i in range(k):
            if free[i] > t or any(w.lane == i + 1 and w.start <= t < w.end for w in windows):
                continue
            for pos, (lane, seq, job) in enumerate(pending):
                if strategy == SHARED or lane == i:
                    expected.append((seq, i + 1, t, t + job.service))
                    free[i] = t + job.service
                    pending.pop(pos)
                    break
        t += 1
    return expected


@pytest.mark.parametrize("strategy", COURSE_POLICIES)
def test_scale_and_config(strategy):
    jobs = read_jobs("examples/bags.csv")
    assert len(jobs) == 72
    assert jobs == [
        Job(f"B{i:03d}", 14 * (i // 12) + (i % 12) // 3, 1 + (7 * i) % 5) for i in range(72)
    ]
    runs, best = capacity(jobs, strategy)
    assert best == 4
    for i, run in enumerate(runs, 1):
        audit(jobs, run)
        assert [(r.sequence, r.lane, r.start, r.finish) for r in run.records] == reference(
            jobs, i, strategy
        )
        assert (measure(run).mean_wait <= 2) == (i == best)
    assert capacity([Job(str(i), 0, 100) for i in range(10)], strategy)[1] is None
    assert capacity([Job("x", 0, 4), Job("y", 0, 1)], strategy)[1] == 1


@pytest.mark.parametrize("strategy", POLICIES.values())
def test_empty_single_and_all_at_once(strategy):
    empty = simulate([], 4, strategy)
    assert not empty.samples and not empty.records
    assert measure(empty).mean_wait == empty.finish == 0
    assert measure(empty).utilization == (0, 0, 0, 0)
    one = simulate([Job("only", 5, 3)], 3, strategy)
    assert measure(one).utilization == (3 / 8, 0, 0)
    assert all(s.waiting == 0 for s in one.samples)
    jobs = [Job(str(i), 0, 4) for i in range(100)]
    result = simulate(jobs, 3, strategy)
    assert [(r.sequence, r.lane, r.start) for r in result.records] == [
        (i + 1, i % 3 + 1, 4 * (i // 3)) for i in range(100)
    ]
    audit(jobs, result)


@pytest.mark.parametrize("strategy", POLICIES.values())
def test_large_gap_and_duration(strategy):
    huge = 10**18
    jobs = [Job("a", huge, huge), Job("b", huge + 1, 1)]
    result = simulate(jobs, 1, strategy)
    assert (len(result.samples), result.finish, result.records[-1].wait) == (
        4,
        2 * huge + 1,
        huge - 1,
    )
    audit(jobs, result)


def test_windows_and_wait_integral():
    result = simulate(small(), 2, windows=plan(2, 2, 3))
    first, second = result.outages
    assert first.continuing.job.id == "B1"
    assert first.idle_start == 4
    assert second.continuing is None  # B2 completes at the left boundary
    assert second.idle_start == 2
    assert result.at(2).area == 1
    assert result.at(3).area == 3
    assert result.at(5).area == 8
    assert result.records[2].start == 5
    audit(small(), result)


def test_service_spans_whole_window_and_adjacent_closures():
    jobs = [Job("long", 0, 10), Job("other", 2, 2), Job("last", 2, 1)]
    windows = [Window(1, 1, 4), Window(2, 0, 4), Window(2, 4, 7)]
    result = simulate(jobs, 2, windows=windows)
    assert result.outages[1].idle_start is None
    assert result.outages[1].continuing.job.id == "long"
    assert [r.start for r in result.records] == [0, 7, 9]
    audit(jobs, result)


def test_outage_comparison():
    runs = outages(course(), 3, 16, 6, 6)
    for name, run in runs.items():
        windows = [o.window for o in run.outages]
        assert len(windows) == (0 if name == "baseline" else 3)
        assert all(w.end - w.start == 6 for w in windows)
        assert [(r.sequence, r.lane, r.start, r.finish) for r in run.records] == reference(
            course(), 3, SHARED, windows
        )
        audit(course(), run)
    assert len({o.window.start for o in runs["staggered"].outages}) == 3
    assert len({o.window.start for o in runs["simultaneous"].outages}) == 1


@pytest.mark.parametrize("strategy", POLICIES.values())
def test_seeded_random_trace(strategy):
    rng = Random(42)
    for n in range(1, 45):
        jobs = [Job(str(i), rng.randrange(10), rng.randint(1, 7)) for i in range(n)]
        k = rng.randint(2, 6)
        windows = (
            plan(k, rng.randrange(6), rng.randint(1, 7), rng.randrange(5))
            if strategy == SHARED
            else ()
        )
        result = simulate(jobs, k, strategy, windows)
        assert result == simulate(jobs, k, strategy, windows)
        audit(jobs, result)
        if strategy in COURSE_POLICIES:
            assert [(r.sequence, r.lane, r.start, r.finish) for r in result.records] == reference(
                jobs, k, strategy, windows
            )


@pytest.mark.parametrize("n", [0, -1, True, 1.5, "2"])
def test_bad_lanes(n):
    with pytest.raises(ValueError):
        simulate([], n)


def test_bad_config():
    with pytest.raises(ValueError):
        simulate([Job("a", 0, 1)] * 2, 2)
    with pytest.raises(ValueError):
        simulate(small(), 2, Strategy("bad", lambda *_: -1))
    with pytest.raises(ValueError):
        simulate(small(), 2, ROUND_ROBIN, plan(2, 0, 1))
    with pytest.raises(ValueError):
        plan(1, 0, 1)
    with pytest.raises(ValueError):
        plan(2, 0, 0)
    with pytest.raises(ValueError):
        simulate(small(), 2, windows=[Window(3, 1, 2)])
    with pytest.raises(ValueError):
        simulate(small(), 2, windows=[Window(1, 0, 2), Window(1, 1, 3)])
    with pytest.raises(ValueError):
        outages(small(), 2, 1, 2, 0)


def test_100k():
    jobs = [Job(str(i), i // 5, i % 5 + 1) for i in range(100_000)]
    result = simulate(jobs, 8)
    audit(jobs, result)
    assert len(result.samples) <= len(jobs) * 2
