"""Reproducible workloads. A seed controls local, independent random streams."""

from math import isfinite
from random import Random

from .model import Job

PROFILES = ("poisson", "burst", "mixed")


def generate(profile: str, count: int, seed: int, rate: float = 1.6) -> list[Job]:
    """Generate integer time bins of a Poisson process or compound burst process.

    Rate is the expected number of jobs per time unit. For mixed services the
    arrival stream is identical to the Poisson profile at the same seed.
    """
    if profile not in PROFILES:
        raise ValueError(f"未知负载 {profile}")
    if type(count) is not int or count < 0 or type(seed) is not int:
        raise ValueError("任务数应为非负整数，种子应为整数")
    if type(rate) not in (int, float) or not isfinite(rate) or rate <= 0:
        raise ValueError("到达率应为有限正数")
    arrivals = Random(seed)
    demand = Random(seed ^ 0x5A17)
    batches = profile == "burst"
    intensity = rate / 16 if batches else rate
    jobs = []
    time = 0.0
    while len(jobs) < count:
        size = arrivals.randint(8, 24) if batches else 1
        time += arrivals.expovariate(intensity)
        for _ in range(min(size, count - len(jobs))):
            if profile == "mixed":
                duration = demand.randint(12, 32) if demand.random() < 0.1 else demand.randint(1, 3)
            else:
                duration = demand.randint(1, 5)
            jobs.append(Job(f"J{len(jobs):06}", int(time), duration))
    return jobs
