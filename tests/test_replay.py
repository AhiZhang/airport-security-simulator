import pytest

from bagsim import POLICIES, simulate
from bagsim.data import course
from bagsim.replay import Replay


@pytest.mark.parametrize("strategy", POLICIES.values())
def test_replay_all_event_boundaries(strategy):
    result = simulate(course(), 3, strategy)
    replay = Replay(result)
    for s in reversed(result.samples):
        states, waiting = replay.frame(s.time)
        assert sum(lane.active is not None for lane in states) == s.busy
        assert sum(lane.waiting for lane in states) == s.waiting
        expected = [r for r in result.records if r.job.arrival <= s.time < r.start]
        expected.sort(key=lambda r: (r.job.arrival, r.sequence))
        assert waiting == expected[:10]
