"""Business measurements in simulated time units."""

from dataclasses import dataclass

from .model import Result, Time


@dataclass(frozen=True, slots=True)
class Metrics:
    count: int
    mean_wait: float
    max_wait: Time
    finish: Time
    utilization: tuple[float, ...]
    throughput: float
    wait_p50: Time
    wait_p95: Time
    wait_p99: Time
    latency_p50: Time
    latency_p95: Time
    latency_p99: Time


def percentiles(values: list[Time]) -> tuple[Time, Time, Time]:
    """Nearest ranks on an owned scratch list. No interpolation across jobs."""
    if not values:
        return (0, 0, 0)
    values.sort()

    def pick(p: int) -> Time:
        return values[(len(values) * p - 1) // 100]

    return pick(50), pick(95), pick(99)


def measure(result: Result) -> Metrics:
    busy = [0] * result.lanes
    waits: list[Time] = []
    latencies: list[Time] = []
    for service in result.records:
        busy[service.lane - 1] += service.job.service
        waits.append(service.wait)
        latencies.append(service.finish - service.job.arrival)
    total = sum(waits)
    if total != result.at(result.finish).area:
        raise RuntimeError("逐件等待与队长积分不一致")
    utilization = tuple(float(t / result.finish) if result.finish else 0.0 for t in busy)
    return Metrics(
        len(waits),
        float(total / len(waits)) if waits else 0.0,
        max(waits, default=0),
        result.finish,
        utilization,
        float(len(waits) / result.finish) if result.finish else 0.0,
        *percentiles(waits),
        *percentiles(latencies),
    )
