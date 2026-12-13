"""Routing decisions for identical FIFO servers. Indices here start at zero."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .model import Time


@dataclass(slots=True)
class Load:
    count: int = 0  # includes the job currently in service
    committed_until: Time = 0  # populated only for duration-aware policies


Route = Callable[[int, Time, Sequence[Load]], int]


@dataclass(frozen=True, slots=True)
class Strategy:
    name: str
    route: Route | None = None
    knows_duration: bool = False


def round_robin(rank: int, now: Time, loads: Sequence[Load]) -> int:
    return rank % len(loads)


def shortest_queue(rank: int, now: Time, loads: Sequence[Load]) -> int:
    """Compare assigned but unfinished job counts, including the active job."""
    return min(range(len(loads)), key=lambda i: loads[i].count)


def least_workload(rank: int, now: Time, loads: Sequence[Load]) -> int:
    """Oracle routing. Assumes exact service demands for all assigned jobs."""
    # Idle servers tie at zero even if they became free at different times.
    return min(range(len(loads)), key=lambda i: max(0, loads[i].committed_until - now))


SHARED = Strategy("shared")
ROUND_ROBIN = Strategy("round_robin", round_robin)
SHORTEST_QUEUE = Strategy("shortest_queue", shortest_queue)
LEAST_WORKLOAD = Strategy("least_workload", least_workload, knows_duration=True)
POLICIES = {p.name: p for p in (SHARED, ROUND_ROBIN, SHORTEST_QUEUE, LEAST_WORKLOAD)}
