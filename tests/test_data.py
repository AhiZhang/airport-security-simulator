import csv
from fractions import Fraction

import pytest

from bagsim import Job, plan, simulate
from bagsim.data import export, read_jobs, save_jobs, small


@pytest.mark.parametrize(
    "data", ["", "arrival,id,service", "id,service", "id,arrival,service,extra"]
)
def test_header(tmp_path, data):
    path = tmp_path / "test.csv"
    path.write_text(data, encoding="utf-8")
    with pytest.raises(ValueError, match="表头"):
        read_jobs(path)


@pytest.mark.parametrize(
    "data",
    [
        "a,0,0",
        "a,0,-1",
        "a,0,3.0",
        "a,x,1",
        "a,NaN,1",
        "a,-1,1",
        "a,inf,1",
        " ,1,3",
        "a,1",
        "a,1,2,3",
        "a,1,2\n a ,1,2",
        '"unclosed,2,1',
    ],
)
def test_bad_row(tmp_path, data):
    path = tmp_path / "test.csv"
    path.write_text("id,arrival,service\n" + data, encoding="utf-8-sig")
    with pytest.raises(ValueError, match="行错误"):
        read_jobs(path)


@pytest.mark.parametrize(
    "args", [("x", True, 1), ("x", 0, True), (None, 3, 3), ("x", 0, 1.5), ("x", -1, 3)]
)
def test_invalid_job(args):
    with pytest.raises(ValueError):
        Job(*args)


def test_round_trip(tmp_path):
    path = tmp_path / "jobs.csv"
    save_jobs(path, [])
    assert read_jobs(path) == []
    jobs = [Job("测试,1", 0.1, 1), Job("第二件", 1.1, 3), Job("三", Fraction(111, 100), 1)]
    save_jobs(path, jobs)
    assert read_jobs(path) == jobs
    result = simulate(jobs, 1)
    assert len(result.samples) == 5
    assert result.records[1].wait == 0
    assert result.records[2].wait == Fraction(299, 100)
    export(tmp_path, result)
    assert "1.11" in (tmp_path / "services.csv").read_text(encoding="utf-8")


def test_audit_csv(tmp_path):
    result = simulate(small(), 2, windows=plan(2, 2, 3))
    export(tmp_path, result)
    with (tmp_path / "outages.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert [r["continuing"] for r in rows] == ["B1", ""]
    assert [r["idle_start"] for r in rows] == ["4", "2"]
    assert rows[0]["increase"] == "7"
    with (tmp_path / "services.csv").open() as f:
        assert [r["id"] for r in csv.DictReader(f)] == [j.id for j in small()]
