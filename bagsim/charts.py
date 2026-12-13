"""Cached Qt timeline with a lightweight, independently movable playhead."""

from bisect import bisect_right
from operator import attrgetter

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QToolTip, QWidget

from .model import Time, clock
from .replay import LaneState, Replay

INK = "#172d49"
MUTED = "#657a91"
GREEN = "#007d76"
AMBER = "#c8661f"
COLORS = ("#14887e", "#4d70c9", "#6370a7", "#358bab")
LEFT, TOP, ROW = 157, 217, 48


def label(
    p: QPainter,
    x: float,
    y: float,
    text: str,
    color: str = INK,
    size: int = 13,
    bold: bool = False,
    width: float = 0,
) -> None:
    font = p.font()
    font.setPixelSize(size)
    font.setBold(bold)
    p.setFont(font)
    p.setPen(QColor(color))
    if width:
        text = p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(width))
    p.drawText(QPointF(x, y), text)


class Timeline(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)
        self.replay: Replay | None = None
        self.now: Time = 0
        self.states: list[LaneState] = []
        self.cache: QPixmap | None = None

    def load(self, replay: Replay) -> None:
        self.replay = replay
        self.cache = None
        self.setMinimumHeight(TOP + ROW * replay.result.lanes + 26)
        self.update()

    def seek(self, now: Time, states: list[LaneState]) -> None:
        self.now, self.states = now, states
        self.update()

    def x(self, time: Time) -> float:
        assert self.replay
        return LEFT + float(time / (self.replay.result.finish or 1)) * (self.width() - LEFT - 32)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.replay is None:
            return
        x, y = event.position().toTuple()
        index = int((y - TOP) // ROW)
        if 0 <= index < len(self.replay.lanes) and (y - TOP) % ROW < 28 and x >= LEFT:
            lane = self.replay.lanes[index]
            time = (x - LEFT) / (self.width() - LEFT - 32) * float(self.replay.result.finish)
            pos = bisect_right(lane, time, key=attrgetter("start"))
            if pos and time < lane[pos - 1].finish:
                r = lane[pos - 1]
                QToolTip.showText(
                    event.globalPosition().toPoint(),
                    f"通道 {r.lane}    {r.job.id}\n到达 {clock(r.job.arrival)}    等待 {clock(r.wait)}"
                    f"\n服务 [{clock(r.start)}, {clock(r.finish)})",
                    self,
                )
                return
        QToolTip.hideText()

    def draw_base(self, p: QPainter) -> None:
        assert self.replay
        run = self.replay.result
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        label(p, 18, 25, "等待队长", size=15, bold=True)
        peak = max((s.waiting for s in run.samples), default=0)
        label(p, 18, 53, f"峰值   {peak}", MUTED)
        label(p, 18, 76, f"事件时刻   {len(run.samples)}", MUTED)
        label(p, 18, 187, "通道时间线", size=15, bold=True)
        label(p, LEFT, 187, "服务区间   /   橙色为计划停用   /   竖线为当前时刻", MUTED, 12)
        for i in range(6):
            t = float(run.finish or 1) * i / 5
            x = self.x(t)
            p.setPen(QPen(QColor("#e5ecf3"), 1))
            p.drawLine(QPointF(x, 18), QPointF(x, 132))
            p.drawLine(QPointF(x, TOP - 10), QPointF(x, TOP + run.lanes * ROW - 6))
            label(p, x - 8, 150, f"{t:.4g}", MUTED, 11)
        for i in (0, 1, 2):
            y = 132 - i * 52
            p.setPen(QColor("#e5ecf3"))
            p.drawLine(QPointF(LEFT, y), QPointF(self.width() - 32, y))
            if i != 1 or (peak or 1) % 2 == 0:
                label(p, LEFT - 36, y + 3, str(i * (peak or 1) // 2), MUTED, 11)
        line = QPainterPath(QPointF(LEFT, 132))
        previous = 132.0
        for s in run.samples:
            x = self.x(s.time)
            line.lineTo(x, previous)
            previous = 132 - 104 * s.waiting / (peak or 1)
            line.lineTo(x, previous)
        line.lineTo(self.width() - 32, 132)
        p.fillPath(line, QColor("#d9f1ee"))
        p.setPen(QPen(QColor(GREEN), 2))
        p.drawPath(line)
        for i, lane in enumerate(self.replay.lanes):
            y = TOP + i * ROW
            p.fillRect(QRectF(LEFT, y, self.width() - LEFT - 32, 28), QColor("#f0f4f8"))
            for r in lane:
                x = self.x(r.start)
                width = self.x(r.finish) - x
                p.fillRect(QRectF(x, y, max(0.8, width - 1), 28), QColor(COLORS[i % len(COLORS)]))
                if width >= 40:
                    label(p, x + 4, y + 19, r.job.id, "white", 11, True, width - 7)
        for o in run.outages:
            w = o.window
            if w.start >= run.finish:
                continue
            left, right = self.x(w.start), self.x(min(w.end, run.finish))
            y = TOP + (w.lane - 1) * ROW
            if o.idle_start is not None and o.idle_start < run.finish:
                x = self.x(o.idle_start)
                p.fillRect(QRectF(x, y, right - x, 28), QColor("#ffe0bf"))
            p.setPen(QPen(QColor(AMBER), 2))
            p.drawRect(QRectF(left, y - 2, right - left, 32))

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self.replay:
            return
        if self.cache is None or self.cache.size() != self.size():
            self.cache = QPixmap(self.size())
            self.cache.fill(QColor("white"))
            with QPainter(self.cache) as painter:
                self.draw_base(painter)
        with QPainter(self) as p:
            p.drawPixmap(0, 0, self.cache)
            for i, state in enumerate(self.states):
                y = TOP + i * ROW
                active = state.active
                status = (
                    "续做"
                    if state.blocked and active
                    else "工作"
                    if active
                    else "停用"
                    if state.blocked
                    else "空闲"
                )
                color = AMBER if state.blocked else GREEN if active else MUTED
                label(
                    p,
                    18,
                    y + 10,
                    f"{i + 1:02}    {status}   {active.job.id if active else ''}",
                    color,
                    13,
                    True,
                    131,
                )
                if active:
                    label(p, 18, y + 28, f"结束于 {clock(active.finish)}", MUTED, 11, width=124)
            x = self.x(self.now)
            p.setPen(QPen(QColor(INK), 1.7))
            p.drawLine(QPointF(x, 18), QPointF(x, 132))
            p.drawLine(QPointF(x, TOP - 7), QPointF(x, TOP + ROW * len(self.states) - 12))
