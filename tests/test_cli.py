import csv
import subprocess
import sys

import pytest


def run(*args):
    return subprocess.run([sys.executable, "-m", "bagsim", *args], capture_output=True, check=False)


def test_no_gui_needed(tmp_path):
    # -S omits site-packages, so an accidental dependency on Qt or NumPy fails.
    subprocess.run(
        [sys.executable, "-S", "-m", "bagsim", "run", "examples/small.csv", "--out", str(tmp_path)],
        check=True,
    )
    with (tmp_path / "summary.csv").open(encoding="utf-8") as stream:
        row = next(csv.DictReader(stream))
    assert float(row["mean_wait"]) == 0.8 and int(row["finish"]) == 7
    assert run("run", "examples/small.csv", "--lanes", "0", "--out", str(tmp_path)).returncode == 2


def test_cli_outage_and_elastic(tmp_path):
    result = run("run", "examples/small.csv", "--outage", "2", "3", "0", "--out", str(tmp_path))
    assert result.returncode == 0, result.stderr
    with (tmp_path / "outages.csv").open(encoding="utf-8") as stream:
        assert [row["continuing"] for row in csv.DictReader(stream)] == ["B1", ""]
    result = run(
        "run", "examples/bags.csv", "--lanes", "4", "--elastic", "1", "2", "--out", str(tmp_path)
    )
    assert result.returncode == 0, result.stderr
    with (tmp_path / "queue.csv").open(encoding="utf-8") as stream:
        assert {int(row["allocated"]) for row in csv.DictReader(stream)} == {1, 2, 3, 4}


def test_course_report(tmp_path):
    pytest.importorskip("matplotlib")
    result = run("course", "--out", str(tmp_path))
    assert result.returncode == 0, result.stderr
    for name in ("small", "shared", "round_robin", "outages"):
        assert (tmp_path / f"{name}.png").read_bytes().startswith(b"\x89PNG")
    with (tmp_path / "capacity.csv").open(encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 8
    assert [(r["policy"], r["lanes"]) for r in rows if float(r["mean_wait"]) <= 2] == [
        ("shared", "4"),
        ("round_robin", "4"),
    ]
    with (tmp_path / "outages" / "simultaneous" / "outages.csv").open(encoding="utf-8") as stream:
        assert [row["continuing"] for row in csv.DictReader(stream)] == ["B012", "", "B014"]
