"""PySide6 controls and presentation. All model computations live outside Qt."""

import os
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QBoxLayout,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .charts import Timeline
from .data import course, export, read_jobs, save_jobs, small, write_table
from .engine import plan, simulate
from .experiments import comparison_rows
from .generator_dialog import GeneratorDialog
from .metrics import measure
from .model import Job, Result, clock, parse_time
from .policies import POLICIES
from .replay import Replay
from .style import THEME

NAMES = {
    "shared": "共享队列",
    "round_robin": "固定分流",
    "shortest_queue": "最短队列",
    "least_workload": "最少工作量 · 已知时长",
    "baseline": "不停用",
    "simultaneous": "同时停用",
    "staggered": "错峰停用",
}


def label(text: str, role: str = "") -> QLabel:
    widget = QLabel(text)
    widget.setObjectName(role)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    return widget


def button(text: str, action: Callable, primary: bool = False) -> QPushButton:
    widget = QPushButton(text)
    if primary:
        widget.setObjectName("primary")
    widget.clicked.connect(action)
    return widget


def card(parent: QHBoxLayout | QVBoxLayout, horizontal: bool = False) -> QBoxLayout:
    widget = QFrame()
    widget.setObjectName("card")
    parent.addWidget(widget)
    layout = QHBoxLayout(widget) if horizontal else QVBoxLayout(widget)
    layout.setContentsMargins(16, 12, 16, 12)
    layout.setSpacing(10)
    return layout


class Window(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        # The Windows offscreen Qt plugin may start with an empty font database.
        if sys.platform == "win32" and not QFontDatabase.families():
            fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
            for name in ("msyh.ttc", "msyhbd.ttc"):
                QFontDatabase.addApplicationFont(str(fonts / name))
        self.setWindowTitle("BagSim   ·   机场行李安检排队仿真")
        self.resize(1280, 850)
        self.setStyleSheet(THEME)
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.advance)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="simulation")
        self.jobs = course()
        self.result: Result | None = None
        self.rows: list[dict[str, object]] = []
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        page = QVBoxLayout(root)
        page.setContentsMargins(22, 14, 22, 15)
        page.setSpacing(12)
        header = QHBoxLayout()
        page.addLayout(header)
        header.addWidget(label("BagSim   /  ", "brand"))
        header.addWidget(label("安检调度实验室", "title"))
        header.addStretch()
        self.notice = label("", "sub")
        header.addWidget(self.notice)
        self.save_button = button("导出实验结果", self.save_result)
        header.addWidget(self.save_button)
        body = QHBoxLayout()
        body.setSpacing(16)
        page.addLayout(body, 1)
        sidebar = QScrollArea()
        sidebar.setWidgetResizable(True)
        sidebar.setFixedWidth(292)
        side_panel = QFrame()
        side_panel.setObjectName("card")
        sidebar.setWidget(side_panel)
        body.addWidget(sidebar)
        side = QVBoxLayout(side_panel)
        side.setContentsMargins(16, 14, 16, 14)
        side.setSpacing(9)
        self.controls(side)
        dashboard = QVBoxLayout()
        dashboard.setSpacing(10)
        body.addLayout(dashboard, 1)
        metrics = QHBoxLayout()
        self.values = []
        for title in ["平均等待", "最长等待", "最后完成", "平均利用率", "已完成 / 总数"]:
            tile = card(metrics)
            tile.addWidget(label(title, "sub"))
            value = label("—", "number")
            tile.addWidget(value)
            self.values.append(value)
        dashboard.addLayout(metrics)
        self.tabs = QTabWidget()
        dashboard.addWidget(self.tabs, 1)
        live = QWidget()
        layout = QVBoxLayout(live)
        self.timeline = Timeline()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.timeline)
        layout.addWidget(scroll)
        self.detail = label("", "sub")
        self.detail.setWordWrap(True)
        layout.addWidget(self.detail)
        self.queue = label("")
        self.queue.setObjectName("queue")
        self.queue.setWordWrap(True)
        self.queue.setMinimumHeight(42)
        layout.addWidget(self.queue)
        self.tabs.addTab(live, "现场回放")
        self.table = QTableWidget()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tabs.addTab(self.table, "实验对比")
        playback = card(dashboard, True)
        self.play = button("开始", self.start, True)
        self.pause_button = button("暂停", self.pause)
        self.reset_button = button("重置", self.reset)
        self.time = label("", "time")
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 10000)
        self.slider.valueChanged.connect(self.seek)
        self.slider.sliderPressed.connect(self.pause)
        self.speed = QComboBox()
        self.speed.addItems(["0.5×", "1×", "2×", "4×", "8×"])
        self.speed.setCurrentIndex(1)
        for w in (
            self.play,
            self.pause_button,
            self.reset_button,
            self.time,
            self.slider,
            self.speed,
        ):
            playback.addWidget(w)
        self.slider.setMinimumWidth(90)
        self.lanes.textChanged.connect(self.invalidate)
        self.policy.currentIndexChanged.connect(self.policy_changed)
        self.mode.currentIndexChanged.connect(self.policy_changed)
        for entry in self.params:
            entry.textChanged.connect(self.invalidate)
        self.policy_changed()
        self.calculate()

    def controls(self, side: QVBoxLayout) -> None:
        side.addWidget(label("01    行李数据", "section"))
        self.source = label("规模样例  ·  72 件", "time")
        self.source.setWordWrap(True)
        side.addWidget(self.source)
        presets = QHBoxLayout()
        presets.addWidget(button("小样例", lambda: self.set_jobs(small(), "小样例")))
        presets.addWidget(button("规模样例", lambda: self.set_jobs(course(), "规模样例")))
        side.addLayout(presets)
        data = QHBoxLayout()
        data.addWidget(button("导入 CSV", self.import_csv))
        data.addWidget(button("保存数据", self.save_data))
        side.addLayout(data)
        side.addWidget(button("生成随机负载", self.generate_jobs))
        side.addSpacing(9)
        side.addWidget(label("02    通道配置", "section"))
        form = QFormLayout()
        form.setSpacing(10)
        self.lanes = QLineEdit("3")
        self.lanes.setPlaceholderText("1 – 64")
        form.addRow("通道数", self.lanes)
        self.policy = QComboBox()
        for key in POLICIES:
            self.policy.addItem(NAMES.get(key, key), key)
        form.addRow("调度", self.policy)
        self.mode = QComboBox()
        self.mode.addItems(["不停用", "同时停用", "错峰停用"])
        form.addRow("停用", self.mode)
        self.params = [QLineEdit(t) for t in ("16", "6", "6")]
        for name, entry in zip(("起点", "时长", "间隔"), self.params, strict=True):
            form.addRow(name, entry)
        side.addLayout(form)
        self.apply_button = button("计算并更新", lambda: self.calculate(), True)
        side.addWidget(self.apply_button)
        side.addSpacing(9)
        side.addWidget(label("03    对照实验", "section"))
        side.addWidget(button("相同通道数  ·  策略对比", lambda: self.compare("policy")))
        side.addWidget(button("1 – 4 条  ·  通道推荐", lambda: self.compare("capacity")))
        side.addWidget(button("同时与错峰  ·  停用对比", lambda: self.compare("outage")))
        side.addStretch()

    def policy_changed(self) -> None:
        shared = self.policy.currentData() == "shared"
        self.mode.setEnabled(shared)
        if not shared:
            self.mode.setCurrentIndex(0)
        # Keep parameters editable for the independent outage experiment.
        for entry in self.params:
            entry.setEnabled(shared)
        self.invalidate()

    def invalidate(self) -> None:
        self.pause()
        self.result = None
        self.rows.clear()
        self.table.clearContents()
        self.table.setRowCount(0)
        self.save_button.setEnabled(False)
        self.notice.setText("配置已变更，请重新计算")
        self.slider.setEnabled(False)
        self.detail.clear()
        self.timeline.replay = None
        self.timeline.cache = None
        self.replay = None
        self.timeline.hide()
        self.queue.setText("点击「计算并更新」或「开始」运行新配置。")
        self.time.setText("t  —")
        for value in self.values:
            value.setText("—")

    def set_jobs(self, jobs: list[Job], name: str) -> None:
        self.jobs = jobs
        self.source.setText(f"{name}  ·  {len(jobs)} 件")
        self.invalidate()

    def generate_jobs(self) -> None:
        dialog = GeneratorDialog(self)
        if dialog.exec():
            self.set_jobs(dialog.jobs(), dialog.profile.currentText())

    def execute(self, work: Callable, done: Callable) -> None:
        """Keep long experiments off the event loop. Only the GUI thread touches Qt."""
        if len(self.jobs) < 5000:
            done(work())
            return
        self.centralWidget().setEnabled(False)
        self.notice.setText("正在计算，请稍候…")
        pending = self.executor.submit(work)

        def poll() -> None:
            if not pending.done():
                QTimer.singleShot(40, self, poll)
                return
            self.centralWidget().setEnabled(True)
            if exc := pending.exception():
                self.notice.setText("计算未完成")
                self.error(exc)
            else:
                done(pending.result())

        poll()

    def error(self, exc: Exception) -> None:
        QMessageBox.warning(self, "请检查输入", str(exc))

    def import_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "导入行李表", "", "CSV (*.csv)")
        if path:
            try:
                self.set_jobs(read_jobs(path), Path(path).name)
            except (ValueError, OSError) as exc:
                self.error(exc)

    def save_data(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "保存输入", "bags.csv", "CSV (*.csv)")
        if path:
            try:
                save_jobs(Path(path), self.jobs)
            except OSError as exc:
                self.error(exc)

    def save_result(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择结果目录")
        if path:
            try:
                directory = Path(path)
                if self.result:
                    export(directory, self.result)
                if self.rows:
                    write_table(directory / "comparison.csv", self.rows)
                self.notice.setText("已导出至 " + directory.name)
            except OSError as exc:
                self.error(exc)

    def count(self) -> int:
        text = self.lanes.text().strip()
        if not text.isdecimal() or not 1 <= int(text) <= 64:
            raise ValueError("通道数应为 1 到 64 的整数")
        return int(text)

    def calculate(self, *, autoplay: bool = False) -> None:
        self.pause()
        try:
            lanes = self.count()
            mode = self.mode.currentIndex()
            windows = ()
            if mode:
                start, duration = (parse_time(p.text()) for p in self.params[:2])
                gap = parse_time(self.params[2].text()) if mode == 2 else 0
                if mode == 2 and not gap:
                    raise ValueError("错峰间隔必须大于 0")
                windows = plan(lanes, start, duration, gap)
            policy = POLICIES[self.policy.currentData()]
            self.execute(
                lambda: simulate(self.jobs, lanes, policy, windows),
                lambda result: self.display(result, autoplay),
            )
        except ValueError as exc:
            self.error(exc)

    def display(self, result: Result, autoplay: bool) -> None:
        self.result = result
        self.replay = Replay(result)
        lanes = result.lanes
        stats = measure(result)
        self.detail.setText(
            f"全程统计     等待 P95   {clock(stats.wait_p95)}     /     等待 P99   {clock(stats.wait_p99)}"
            f"     /     端到端 P95   {clock(stats.latency_p95)}     /     吞吐量   {stats.throughput:.3f} 件 / 时间单位"
        )
        for field, value in zip(
            self.values[:4],
            [
                f"{stats.mean_wait:.2f}",
                clock(stats.max_wait),
                clock(stats.finish),
                f"{sum(stats.utilization) / lanes:.1%}",
            ],
            strict=True,
        ):
            field.setText(value)
        self.timeline.load(self.replay)
        self.timeline.show()
        self.tabs.setCurrentIndex(0)
        self.slider.setEnabled(True)
        self.save_button.setEnabled(True)
        self.notice.setText(
            f"{self.policy.currentText()}   /   {lanes} 条通道   /   {self.mode.currentText()}"
        )
        self.reset()
        if autoplay:
            self.start()

    def start(self) -> None:
        if self.result is None:
            self.calculate(autoplay=True)
            return
        if self.result.finish:
            self.tabs.setCurrentIndex(0)
            if self.slider.value() == 10000:
                self.slider.setValue(0)
            self.play.setEnabled(False)
            self.pause_button.setEnabled(True)
            self.timer.start()

    def advance(self) -> None:
        step = [10, 20, 40, 80, 160][self.speed.currentIndex()]
        self.slider.setValue(min(10000, self.slider.value() + step))
        if self.slider.value() == 10000:
            self.pause()

    def pause(self) -> None:
        self.timer.stop()
        self.play.setEnabled(True)
        self.pause_button.setEnabled(False)

    def reset(self) -> None:
        self.pause()
        self.slider.setValue(0)
        self.seek(0)

    def seek(self, value: int) -> None:
        if self.result is None:
            return
        now = self.result.finish * Fraction(value, 10000)
        sample = self.result.at(now)
        states, preview = self.replay.frame(now)
        self.timeline.seek(now, states)
        self.time.setText(f"t   {float(now):.2f}")
        self.values[-1].setText(f"{sample.completed} / {len(self.jobs)}")
        shared = self.result.policy == "shared"
        names = [r.job.id if shared else f"{r.job.id} → {r.lane}号" for r in preview]
        tail = "  …" if sample.waiting > len(names) else ""
        self.queue.setText(
            f"等待   {sample.waiting} 件     /     在办   {sample.busy} 件       "
            + ("   ·   ".join(names) if names else "当前无排队行李")
            + tail
        )

    def compare(self, kind: str) -> None:
        self.pause()
        try:
            params = tuple(parse_time(p.text()) for p in self.params) if kind == "outage" else ()
            lanes = self.count()
            self.execute(
                lambda: comparison_rows(kind, self.jobs, lanes, params),
                lambda rows: self.show_comparison(rows, kind),
            )
        except ValueError as exc:
            self.error(exc)

    def show_comparison(self, rows: list[dict[str, object]], kind: str) -> None:
        note = {
            "policy": "同一输入与通道数   /   不停用",
            "capacity": "平均等待 ≤ 2 的最少通道数   /   不停用",
            "outage": "共享队列   /   等长窗口",
        }[kind]
        self.rows = rows
        titles = {
            "recommend": "推荐通道数",
            "scenario": "方案",
            "policy": "策略",
            "lanes": "通道",
            "count": "行李",
            "mean_wait": "平均等待",
            "max_wait": "最长等待",
            "finish": "完成时刻",
            "total_wait": "累计等待",
            "knows_duration": "预知时长",
            "throughput": "吞吐量",
            "outage_start": "停用起点",
            "duration": "时长",
            "gap": "间隔",
            **{
                f"{key}_p{p}": f"{name} P{p}"
                for key, name in (("wait", "等待"), ("latency", "端到端"))
                for p in (50, 95, 99)
            },
        }
        keys = list(dict.fromkeys(k for row in rows for k in row))
        self.table.setColumnCount(len(keys))
        self.table.setRowCount(len(rows))
        self.table.setHorizontalHeaderLabels(
            [titles.get(k, k.replace("util_", "利用率 ")) for k in keys]
        )
        for i, row in enumerate(rows):
            self.table.setRowHeight(i, 42)
            for j, key in enumerate(keys):
                value = row.get(key, "")
                if isinstance(value, bool):
                    text = "是" if value else "否"
                elif isinstance(value, float):
                    text = f"{value:.1%}" if key.startswith("util_") else f"{value:.3f}"
                elif isinstance(value, Fraction):
                    text = clock(value)
                else:
                    text = NAMES.get(str(value), str(value))
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(i, j, item)
        self.notice.setText(note)
        self.tabs.setCurrentIndex(1)
        self.save_button.setEnabled(True)


def main() -> None:
    app = QApplication(sys.argv[:1])
    window = Window()
    window.show()
    app.exec()
