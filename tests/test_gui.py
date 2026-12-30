"""Exercise the real widgets without opening a visible desktop."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from bagsim import ROUND_ROBIN, simulate
from bagsim.data import small
from bagsim.gui import QApplication, QFileDialog, QMessageBox, Window


@pytest.fixture
def window():
    app = QApplication.instance() or QApplication([])
    view = Window()
    view.show()
    app.processEvents()
    yield view
    view.close()


def test_seek_pause_and_recalculate(window):
    window.set_jobs(small(), "sample")
    window.lanes.setText("2")
    window.play.click()
    assert window.timer.isActive()
    window.pause_button.click()
    assert not window.timer.isActive()
    first = window.result
    assert first == simulate(small(), 2)
    window.speed.setCurrentIndex(4)
    window.advance()
    assert window.slider.value() == 160
    window.slider.setValue(5000)
    assert "B4" in window.queue.text()
    window.reset_button.click()
    assert window.slider.value() == 0 and window.result == first
    window.policy.setCurrentIndex(1)
    window.apply_button.click()
    assert window.result == simulate(small(), 2, ROUND_ROBIN)
    assert "平均等待 1.20，" in window.stats.text()
    window.lanes.setText("1")
    window.calculate()
    assert window.result.lanes == 1


def test_window_controls(window):
    window.mode.setCurrentIndex(1)
    window.calculate()
    assert len(window.result.outages) == 3
    window.slider.setValue(2100)
    assert any(s.blocked for s in window.timeline.states)
    assert not window.grab().isNull()
    window.compare("outage")
    assert window.table.rowCount() == 3
    window.compare("capacity")
    assert len(window.rows) == 8
    assert all(r["recommend"] == 4 for r in window.rows)


def test_invalid_and_export(window, monkeypatch, tmp_path):
    errors = []
    monkeypatch.setattr(QMessageBox, "warning", lambda w, title, text: errors.append(text))
    window.lanes.setText("65")
    window.calculate()
    assert "通道数" in errors.pop()
    path = tmp_path / "input.csv"
    path.write_text("bad", encoding="utf-8")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(path), ""))
    window.import_csv()
    assert "表头" in errors.pop()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))
    window.save_data()
    window.import_csv()
    window.lanes.setText("3")
    window.calculate()
    window.compare("policy")
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_: str(tmp_path))
    window.save_result()
    assert (tmp_path / "services.csv").exists()
    assert (tmp_path / "comparison.csv").exists()


def test_generate_and_background_calculation(window, monkeypatch):
    from time import monotonic

    from PySide6.QtTest import QTest

    from bagsim import generate
    from bagsim.generator_dialog import GeneratorDialog

    def configure(dialog):
        dialog.profile.setCurrentIndex(2)
        dialog.count.setValue(5100)
        dialog.seed.setValue(12)
        return 1

    monkeypatch.setattr(GeneratorDialog, "exec", configure)
    window.generate_jobs()
    assert window.jobs == generate("mixed", 5100, 12, 0.8)
    # Record each switch, since a fast machine may finish before start() returns.
    menu_states = []
    set_busy = window.set_busy

    def record(busy):
        set_busy(busy)
        menu_states.append([menu.isEnabled() for menu in window.menus])

    monkeypatch.setattr(window, "set_busy", record)
    window.start()
    deadline = monotonic() + 10
    while not window.centralWidget().isEnabled() and monotonic() < deadline:
        QTest.qWait(10)
    assert window.timer.isActive()
    assert menu_states == [[False, False], [True, True]]
    window.pause()
    assert window.result == simulate(window.jobs, 3)
