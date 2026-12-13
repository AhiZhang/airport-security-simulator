"""Read-only replay index. Seeking never mutates or reruns the engine."""

from bisect import bisect_right
from dataclasses import dataclass
from heapq import merge
from itertools import islice
from operator import attrgetter

from .model import Result, Service, Time


@dataclass(frozen=True, slots=True)
class LaneState:
    active: Service | None
    blocked: bool
    waiting: int


class Replay:
    def __init__(self, result: Result) -> None:
        self.result = result
        self.lanes: list[list[Service]] = [[] for _ in range(result.lanes)]
        for service in result.records:
            self.lanes[service.lane - 1].append(service)

    def frame(self, now: Time, limit: int = 10) -> tuple[list[LaneState], list[Service]]:
        """Every lane's FIFO is sorted by arrival and by start, even with one shared queue."""
        blocked = {
            o.window.lane for o in self.result.outages if o.window.start <= now < o.window.end
        }
        states = []
        previews = []
        for i, lane in enumerate(self.lanes, 1):
            arrived = bisect_right(lane, now, key=attrgetter("job.arrival"))
            started = bisect_right(lane, now, key=attrgetter("start"))
            active = lane[started - 1] if started and lane[started - 1].finish > now else None
            states.append(LaneState(active, i in blocked, arrived - started))
            previews.append(lane[started : min(arrived, started + limit)])
        ordered = merge(*previews, key=attrgetter("job.arrival", "sequence"))
        return states, list(islice(ordered, limit))
