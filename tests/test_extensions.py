from random import Random

import pytest

from bagsim import (
    LEAST_WORKLOAD,
    ROUND_ROBIN,
    SHORTEST_QUEUE,
    ElasticPool,
    Job,
    Strategy,
    plan,
    simulate,
)
from bagsim.data import small, summary
from bagsim.metrics import measure
from bagsim.workloads import PROFILES, generate


@pytest.mark.parametrize("profile", PROFILES)
def test_workloads(profile):
    jobs = generate(profile, 1000, 42)
    assert jobs == generate(profile, 1000, 42)
    assert jobs != generate(profile, 1000, 43)
    assert jobs == generate(profile, 1001, 42)[:1000]
    assert len({j.id for j in jobs}) == len(jobs) == 1000
    assert jobs == sorted(jobs, key=lambda j: j.arrival)
    if profile == "mixed":
        assert {j.arrival for j in jobs} == {j.arrival for j in generate("poisson", 1000, 42)}
        assert any(j.service >= 12 for j in jobs)
        assert any(j.service <= 3 for j in jobs)
    elif profile == "burst":
        assert len({j.arrival for j in jobs}) <= 125
    assert generate(profile, 0, 42) == []


@pytest.mark.parametrize(
    "args",
    [
        ("poisson", -1, 1),
        ("burst", 1, True),
        ("poisson", 1, 1, 0),
        ("mixed", 1, 1, float("nan")),
        ("unknown", 1, 42),
    ],
)
def test_invalid_generation(args):
    with pytest.raises(ValueError):
        generate(*args)


def test_routing_information_and_ties():
    jobs = [Job("slow", 0, 9), Job("fast", 0, 3), Job("third", 1, 1), Job("fourth", 1, 2)]
    shortest = simulate(jobs, 2, SHORTEST_QUEUE)
    least = simulate(jobs, 2, LEAST_WORKLOAD)
    assert [s.lane for s in sorted(shortest.records, key=lambda s: s.sequence)] == [1, 2, 1, 2]
    assert [s.lane for s in least.records] == [1, 2, 2, 2]
    assert summary(least)["knows_duration"] is True
    assert summary(shortest)["knows_duration"] is False
    jobs = [Job("a", 0, 4), Job("b", 0, 1), Job("c", 6, 3)]
    assert simulate(jobs, 2, LEAST_WORKLOAD).records[-1].lane == 1


def test_work_conserving_oracle_matches_shared_fifo():
    # Under identical deterministic servers, binding the next job to the earliest
    # free lane must reproduce the pooled queue, including ties and idle gaps.
    rng = Random(123)
    for lanes in (1, 2, 3, 7, 30):
        jobs = [Job(str(i), rng.randrange(150), rng.randint(1, 15)) for i in range(500)]
        shared = simulate(jobs, lanes)
        oracle = simulate(jobs, lanes, LEAST_WORKLOAD)
        assert shared.records == oracle.records
        assert shared.samples == oracle.samples


def test_custom_policy():
    policy = Strategy("last_lane", lambda rank, now, loads: len(loads) - 1)
    result = simulate(small(), 4, policy)
    assert all(r.lane == 4 for r in result.records)
    assert result.finish == simulate(small(), 1).finish


def test_exact_percentiles_and_business_units():
    jobs = [Job(str(i), 0, 1) for i in range(100)]
    stats = measure(simulate(jobs, 1))
    assert (stats.wait_p50, stats.wait_p95, stats.wait_p99) == (49, 94, 98)
    assert (stats.latency_p50, stats.latency_p95, stats.latency_p99) == (50, 95, 99)
    assert stats.throughput == 1
    stats = measure(simulate([Job("a", 3, 2)], 2))
    assert stats.throughput == 0.2
    assert stats.utilization == (0.4, 0)
    empty = measure(simulate([], 2))
    assert empty.throughput == empty.latency_p99 == empty.wait_p50 == 0


def test_elastic_pool_accounting_and_nonpreemption():
    jobs = [Job(str(i), 2, service) for i, service in enumerate([10, 1, 1, 1, 1, 1])]
    result = simulate(jobs, 4, elastic=ElasticPool(1, 2))
    # at t=2 start three jobs, then two unfinished pairs require two slots;
    # the long job cannot be preempted during either scale-in.
    assert [(s.time, s.allocated, s.busy) for s in result.samples] == [
        (2, 3, 3),
        (3, 2, 2),
        (4, 2, 2),
        (5, 1, 1),
        (12, 1, 1),
        (13, 1, 0),
    ]
    assert result.records[0].finish == 12
    assert result.at(1).allocated == 1
    assert result.at(3).allocated == 2
    assert result.resource_time == 2 + 3 + 2 * 2 + 8
    assert summary(result)["pool_utilization"] == 15 / 17
    assert result.at(13).area == sum(r.wait for r in result.records)


def test_elastic_limits():
    jobs = generate("burst", 1000, 17)
    run = simulate(jobs, 8, elastic=ElasticPool(2, 3))
    assert len(run.records) == len(jobs)
    assert all(s.busy <= s.allocated <= 8 and s.allocated >= 2 for s in run.samples)
    assert run.resource_time >= sum(j.service for j in jobs)
    assert simulate(jobs, 8, elastic=ElasticPool(1, 1)).records == simulate(jobs, 8).records
    for args in [(0, 1), (1, 0), (True, 3)]:
        with pytest.raises(ValueError):
            ElasticPool(*args)
    with pytest.raises(ValueError):
        simulate([], 2, elastic=ElasticPool(3, 2))
    with pytest.raises(ValueError):
        simulate([], 2, ROUND_ROBIN, elastic=ElasticPool(1, 2))
    with pytest.raises(ValueError):
        simulate([], 2, windows=plan(2, 2, 1), elastic=ElasticPool(1, 2))
