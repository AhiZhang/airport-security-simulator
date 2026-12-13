"""Immutable input, execution trace and exact simulation time."""

from bisect import bisect_right
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext
from fractions import Fraction
from operator import attrgetter

Time = int | Fraction


def parse_time(value: str | int | float | Decimal | Fraction) -> Time:
    """Interpret decimal clocks exactly, including floats via their printed value."""
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, Fraction) and value >= 0:
        # CSV clocks must have a terminating decimal expansion.
        denominator = value.denominator
        for factor in (2, 5):
            while denominator % factor == 0:
                denominator //= factor
        if denominator == 1:
            return value
    if isinstance(value, (str, float, Decimal)):
        try:
            decimal = Decimal(str(value))
            if decimal.is_finite() and decimal >= 0:
                return int(decimal) if decimal == decimal.to_integral_value() else Fraction(decimal)
        except (InvalidOperation, ValueError):
            pass
    raise ValueError("时刻必须是有限非负十进制数")


def clock(value: Time) -> str:
    if isinstance(value, int):
        return str(value)
    with localcontext() as ctx:
        ctx.prec = len(str(value.numerator)) + value.denominator.bit_length()
        return format(Decimal(value.numerator) / value.denominator, "f")


def positive(value: int, name: str) -> None:
    if type(value) is not int or value <= 0:
        raise ValueError(f"{name}必须是正整数")


@dataclass(frozen=True, slots=True)
class Job:
    id: str
    arrival: Time
    service: int

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("编号不能为空")
        object.__setattr__(self, "id", self.id.strip())
        object.__setattr__(self, "arrival", parse_time(self.arrival))
        positive(self.service, "服务时长")


@dataclass(frozen=True, slots=True)
class Window:
    lane: int
    start: Time
    end: Time

    def __post_init__(self) -> None:
        positive(self.lane, "通道编号")
        object.__setattr__(self, "start", parse_time(self.start))
        object.__setattr__(self, "end", parse_time(self.end))
        if self.end <= self.start:
            raise ValueError("停用结束时刻必须大于起点")


@dataclass(frozen=True, slots=True)
class Service:
    job: Job
    sequence: int
    lane: int
    start: Time
    finish: Time

    @property
    def wait(self) -> Time:
        return self.start - self.job.arrival


@dataclass(frozen=True, slots=True)
class ElasticPool:
    """Instantaneous scaling of a shared pool, capped at the physical lane count."""

    minimum: int
    jobs_per_lane: int

    def __post_init__(self) -> None:
        positive(self.minimum, "最小资源数")
        positive(self.jobs_per_lane, "每通道目标任务数")

    def target(self, busy: int, waiting: int, maximum: int) -> int:
        needed = (busy + waiting + self.jobs_per_lane - 1) // self.jobs_per_lane
        # Shrink only by retiring idle slots, even when demand collapses.
        return min(maximum, max(self.minimum, busy, needed))


@dataclass(frozen=True, slots=True)
class Sample:
    time: Time
    waiting: int
    busy: int
    completed: int
    area: Time
    allocated: int


@dataclass(frozen=True, slots=True)
class Outage:
    window: Window
    continuing: Service | None

    @property
    def idle_start(self) -> Time | None:
        start = self.continuing.finish if self.continuing else self.window.start
        return start if start < self.window.end else None


@dataclass(frozen=True, slots=True)
class Result:
    policy: str
    lanes: int
    records: tuple[Service, ...]  # in dispatch order
    samples: tuple[Sample, ...]
    outages: tuple[Outage, ...]
    knows_duration: bool
    elastic: ElasticPool | None

    @property
    def finish(self) -> Time:
        return self.samples[-1].time if self.samples else 0

    def at(self, time: Time) -> Sample:
        """Right-continuous queue state and accrued waiting through time."""
        index = bisect_right(self.samples, time, key=attrgetter("time"))
        if not index:
            return Sample(time, 0, 0, 0, 0, self.elastic.minimum if self.elastic else self.lanes)
        last = self.samples[index - 1]
        area = last.area + last.waiting * (time - last.time)
        return Sample(time, last.waiting, last.busy, last.completed, area, last.allocated)

    @property
    def resource_time(self) -> Time:
        """Integral of provisioned concurrency, including the idle prefix."""
        if self.elastic is None:
            return self.finish * self.lanes
        total: Time = 0
        previous: Time = 0
        allocated = self.elastic.minimum
        for sample in self.samples:
            total += (sample.time - previous) * allocated
            previous, allocated = sample.time, sample.allocated
        return total
