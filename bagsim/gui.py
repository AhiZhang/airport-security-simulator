"""PySide6 main window. All model computations live outside Qt."""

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
    QComboBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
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

NAMES = {
    "shared": "共享队列",
    "round_robin": "固定分流",
    "shortest_queue": "最短队列",
    "least_workload": "最少工作量",
    "baseline": "不停用",
    "simultaneous": "同时停用",
    "staggered": "错峰停用",
}
TITLES = {
    "recommend": "最少通道数",
    "scenario": "停用方式",
    "policy": "策略",
    "lanes": "通道数",
    "count": "行李件数",
    "mean_wait": "平均等待",
    "max_wait": "最长等待",
    "finish": "最后完成",
    "total_wait": "累计等待",
    "knows_duration": "需预知时长",
    "throughput": "吞吐量",
    "outage_start": "停用起点",
    "duration": "停用时长",
    "gap": "错峰间隔",
    **{
        f"{key}_p{p}": f"{name} P{p}"
        for key, name in (("wait", "等待"), ("latency", "到达至完成"))
        for p in (50, 95, 99)
    },
}


class Window(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        # The Windows offscreen Qt plugin may start with an empty font database.
        if sys.platform == "win32" and not QFontDatabase.families():
            fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
            for name in ("msyh.ttc", "msyhbd.ttc"):
                QFontDatabase.addApplicationFont(str(fonts / name))
        self.setWindowTitle("机场行李安检排队仿真")
        self.resize(1060, 680)
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.advance)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="simulation")
        self.jobs: list[Job] = []
        self.result: Result | None = None
        self.replay: Replay | None = None
        self.rows: list[dict[str, object]] = []

        self.build_menus()
        root = QWidget()
        self.setCentralWidget(root)
        body = QHBoxLayout(root)
        body.addLayout(self.build_settings())
        self.tabs = QTabWidget()
        self.tabs.addTab(self.build_replay(), "仿真过程")
        self.tabs.addTab(self.build_table(), "对比结果")
        body.addWidget(self.tabs, 1)

        self.lanes.textChanged.connect(self.invalidate)
        self.policy.currentIndexChanged.connect(self.policy_changed)
        self.mode.currentIndexChanged.connect(self.policy_changed)
        for entry in self.params:
            entry.textChanged.connect(self.invalidate)
        self.set_jobs(course(), "规模样例")
        self.policy_changed()
        self.calculate()

    def build_menus(self) -> None:
        file = self.menuBar().addMenu("文件(&F)")
        file.addAction("导入行李表...", "Ctrl+O", self.import_csv)
        file.addAction("保存行李表...", "Ctrl+S", self.save_data)
        file.addSeparator()
        file.addAction("打开小样例（5 件）", lambda: self.set_jobs(small(), "小样例"))
        file.addAction("打开规模样例（72 件）", lambda: self.set_jobs(course(), "规模样例"))
        file.addAction("随机生成...", self.generate_jobs)
        file.addSeparator()
        self.save_action = file.addAction("导出结果...", "Ctrl+E", self.save_result)
        file.addSeparator()
        file.addAction("退出", self.close)
        tests = self.menuBar().addMenu("实验(&E)")
        tests.addAction("比较各种策略", lambda: self.compare("policy"))
        tests.addAction("比较 1 至 4 条通道", lambda: self.compare("capacity"))
        tests.addAction("比较同时停用与错峰停用", lambda: self.compare("outage"))
        self.menus = (file, tests)

    def build_settings(self) -> QVBoxLayout:
        side = QVBoxLayout()
        self.source = QLabel()
        self.source.setTextFormat(Qt.TextFormat.PlainText)
        self.source.setWordWrap(True)
        self.lanes = QLineEdit("3")
        self.policy = QComboBox()
        for key in POLICIES:
            self.policy.addItem(NAMES.get(key, key), key)
        self.mode = QComboBox()
        self.mode.addItems(["不停用", "同时停用", "错峰停用"])
        self.params = [QLineEdit(t) for t in ("16", "6", "6")]
        basic = QGroupBox("仿真设置")
        form = QFormLayout(basic)
        form.addRow("行李表", self.source)
        form.addRow("通道数", self.lanes)
        form.addRow("策略", self.policy)
        outage = QGroupBox("计划停用")
        form = QFormLayout(outage)
        form.addRow("方式", self.mode)
        for name, entry in zip(("起点", "时长", "间隔"), self.params, strict=True):
            form.addRow(name, entry)
        self.apply_button = QPushButton("运行")
        self.apply_button.setShortcut("F5")
        self.apply_button.clicked.connect(lambda: self.calculate())
        for widget in (basic, outage, self.apply_button):
            widget.setFixedWidth(210)
            side.addWidget(widget)
        side.addStretch()
        return side

    def build_replay(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.stats = QLabel()
        layout.addWidget(self.stats)
        self.timeline = Timeline()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.timeline)
        layout.addWidget(scroll, 1)
        self.moment = QLabel()
        layout.addWidget(self.moment)
        self.queue = QLabel()
        self.queue.setTextFormat(Qt.TextFormat.PlainText)
        self.queue.setWordWrap(True)
        layout.addWidget(self.queue)

        playback = QHBoxLayout()
        self.play = QPushButton("播放")
        self.play.clicked.connect(self.start)
        self.pause_button = QPushButton("暂停")
        self.pause_button.clicked.connect(self.pause)
        self.reset_button = QPushButton("重置")
        self.reset_button.clicked.connect(self.reset)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 10000)
        self.slider.valueChanged.connect(self.seek)
        self.slider.sliderPressed.connect(self.pause)
        self.speed = QComboBox()
        self.speed.addItems(["0.5 倍", "1 倍", "2 倍", "4 倍", "8 倍"])
        self.speed.setCurrentIndex(1)
        for widget in (self.play, self.pause_button, self.reset_button):
            playback.addWidget(widget)
        playback.addWidget(self.slider, 1)
        playback.addWidget(QLabel("速度"))
        playback.addWidget(self.speed)
        layout.addLayout(playback)
        return page

    def build_table(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        self.table_note = QLabel("在“实验”菜单中选择一项对比。")
        layout.addWidget(self.table_note)
        self.table = QTableWidget()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().hide()
        layout.addWidget(self.table)
        return page

    def policy_changed(self) -> None:
        shared = self.policy.currentData() == "shared"
        self.mode.setEnabled(shared)
        if not shared:
            self.mode.setCurrentIndex(0)
        for entry in self.params:
            entry.setEnabled(shared)
        self.invalidate()

    def invalidate(self) -> None:
        self.pause()
        self.result = None
        self.replay = None
        self.rows = []
        self.table.setRowCount(0)
        self.table.setColumnCount(0)
        self.table_note.setText("在“实验”菜单中选择一项对比。")
        self.save_action.setEnabled(False)
        self.slider.setEnabled(False)
        self.timeline.load(None)
        for text in (self.stats, self.moment, self.queue):
            text.clear()
        self.statusBar().showMessage("参数已修改，尚未运行")

    def set_jobs(self, jobs: list[Job], name: str) -> None:
        self.jobs = jobs
        self.source.setText(f"{name}，{len(jobs)} 件")
        self.invalidate()

    def generate_jobs(self) -> None:
        dialog = GeneratorDialog(self)
        if dialog.exec():
            self.set_jobs(dialog.jobs(), dialog.profile.currentText())

    def set_busy(self, busy: bool) -> None:
        self.centralWidget().setEnabled(not busy)
        for menu in self.menus:
            menu.setEnabled(not busy)

    def execute(self, work: Callable, done: Callable) -> None:
        """Keep long experiments off the event loop. Only the GUI thread touches Qt."""
        if len(self.jobs) < 5000:
            done(work())
            return
        self.set_busy(True)
        self.statusBar().showMessage("正在计算...")
        pending = self.executor.submit(work)

        def poll() -> None:
            if not pending.done():
                QTimer.singleShot(40, self, poll)
                return
            self.set_busy(False)
            if exc := pending.exception():
                self.statusBar().showMessage("计算失败")
                self.error(exc)
            else:
                done(pending.result())

        poll()

    def error(self, exc: Exception) -> None:
        QMessageBox.warning(self, "输入有误", str(exc))

    def import_csv(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "导入行李表", "", "CSV 文件 (*.csv)")
        if path:
            try:
                self.set_jobs(read_jobs(path), Path(path).name)
            except (ValueError, OSError) as exc:
                self.error(exc)

    def save_data(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "保存行李表", "bags.csv", "CSV 文件 (*.csv)")
        if path:
            try:
                save_jobs(Path(path), self.jobs)
                self.statusBar().showMessage(f"行李表已保存到 {path}")
            except OSError as exc:
                self.error(exc)

    def save_result(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择导出文件夹")
        if path:
            try:
                directory = Path(path)
                if self.result:
                    export(directory, self.result)
                if self.rows:
                    write_table(directory / "comparison.csv", self.rows)
                self.statusBar().showMessage(f"结果已导出到 {path}")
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
        stats = measure(result)
        self.stats.setText(
            f"平均等待 {stats.mean_wait:.2f}，最长等待 {clock(stats.max_wait)}，"
            f"最后完成时刻 {clock(stats.finish)}，"
            f"平均利用率 {sum(stats.utilization) / result.lanes:.1%}"
        )
        self.timeline.load(self.replay)
        self.tabs.setCurrentIndex(0)
        self.slider.setEnabled(True)
        self.save_action.setEnabled(True)
        self.statusBar().showMessage(
            f"运行完成：{self.policy.currentText()}，{result.lanes} 条通道，"
            f"{self.mode.currentText()}"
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
        if self.result is None or self.replay is None:
            return
        now = self.result.finish * Fraction(value, 10000)
        sample = self.result.at(now)
        states, preview = self.replay.frame(now)
        self.timeline.seek(now, states)
        self.moment.setText(
            f"时刻 {float(now):.2f}：等待 {sample.waiting} 件，正在检查 {sample.busy} 件，"
            f"已完成 {sample.completed} / {len(self.jobs)} 件"
        )
        shared = self.result.policy == "shared"
        names = [r.job.id if shared else f"{r.job.id}（通道 {r.lane}）" for r in preview]
        tail = " 等" if sample.waiting > len(names) else ""
        self.queue.setText("排队行李：" + ("、".join(names) + tail if names else "无"))

    def compare(self, kind: str) -> None:
        self.pause()
        try:
            params = tuple(parse_time(p.text()) for p in self.params) if kind == "outage" else ()
            lanes = self.count()
            self.execute(
                lambda: comparison_rows(kind, self.jobs, lanes, params),
                lambda rows: self.show_comparison(rows, kind, lanes),
            )
        except ValueError as exc:
            self.error(exc)

    def show_comparison(self, rows: list[dict[str, object]], kind: str, lanes: int) -> None:
        self.rows = rows
        self.table_note.setText(
            {
                "policy": f"同一行李表，{lanes} 条通道，不停用。",
                "capacity": "不停用。最少通道数指平均等待不超过 2 所需的最少通道。",
                "outage": f"共享队列，{lanes} 条通道，各通道停用时长相同。",
            }[kind]
        )
        keys = list(dict.fromkeys(k for row in rows for k in row))
        self.table.setColumnCount(len(keys))
        self.table.setRowCount(len(rows))
        self.table.setHorizontalHeaderLabels(
            [TITLES.get(k, k.replace("util_", "利用率 ")) for k in keys]
        )
        for i, row in enumerate(rows):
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
        # The native style pads cells more than its size hint says, which cuts off names.
        self.table.resizeColumnsToContents()
        for j in range(len(keys)):
            self.table.setColumnWidth(j, self.table.columnWidth(j) + 16)
        self.tabs.setCurrentIndex(1)
        self.save_action.setEnabled(True)
        self.statusBar().showMessage(f"对比完成，共 {len(rows)} 组")


def main() -> None:
    app = QApplication(sys.argv[:1])
    # The charts have a white background, so keep the window light in dark mode too.
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    window = Window()
    window.show()
    app.exec()
