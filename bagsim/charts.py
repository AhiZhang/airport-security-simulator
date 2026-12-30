"""Queue-length plot and lane Gantt chart. The static part is cached between frames."""

from bisect import bisect_right
from math import ceil
from operator import attrgetter

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QToolTip, QWidget

from .model import Service, Time, clock
from .replay import LaneState, Replay

INK = QColor("#222222")
GRAY = QColor("#666666")
GRID = QColor("#dcdce2")
BAR, BAR_EDGE = QColor("#bcd5eb"), QColor("#4a7fb0")
NOW, NOW_EDGE = QColor("#f5cf9f"), QColor("#b9772a")
LINE = QColor("#1f5f99")
CURSOR = QColor("#c0392b")
LEFT, RIGHT, TOP = 124, 24, 34
GAP = 66  # between the two plots: tick labels and the second title
BOTTOM = 50
MIN_ROW, MAX_ROW, MIN_QUEUE = 40, 60, 110

ALIGN_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
ALIGN_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
CENTER = Qt.AlignmentFlag.AlignCenter


def tick_step(limit: float, count: int) -> int:
    """Smallest 1/2/5 step that needs at most count intervals."""
    base = 1
    while True:
        for factor in (1, 2, 5):
            if limit / (base * factor) <= count:
                return base * factor
        base *= 10


class Timeline(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setMouseTracking(True)
        self.replay: Replay | None = None
        self.now: Time = 0
        self.states: list[LaneState] = []
        self.cache: QPixmap | None = None

    def load(self, replay: Replay | None) -> None:
        self.replay = replay
        self.states = []
        self.cache = None
        lanes = replay.result.lanes if replay else 1
        self.setMinimumHeight(TOP + MIN_QUEUE + GAP + MIN_ROW * lanes + BOTTOM)
        self.update()

    def seek(self, now: Time, states: list[LaneState]) -> None:
        self.now, self.states = now, states
        self.update()

    # Geometry. The queue plot takes whatever height the lanes leave over.
    @property
    def row(self) -> float:
        assert self.replay
        spare = self.height() - TOP - MIN_QUEUE - GAP - BOTTOM
        return max(MIN_ROW, min(MAX_ROW, spare / self.replay.result.lanes))

    @property
    def lanes_top(self) -> float:
        assert self.replay
        return self.height() - BOTTOM - self.row * self.replay.result.lanes

    @property
    def right(self) -> float:
        return self.width() - RIGHT

    def x(self, time: Time | float) -> float:
        assert self.replay
        return LEFT + float(time / (self.replay.result.finish or 1)) * (self.right - LEFT)

    def bar(self, lane: int, start: Time, end: Time) -> QRectF:
        height = self.row * 0.62
        y = self.lanes_top + (lane - 1) * self.row + (self.row - height) / 2
        left = self.x(start)
        return QRectF(left, y, self.x(end) - left, height)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.replay is None:
            return
        point = event.position()
        index = int((point.y() - self.lanes_top) // self.row)
        if 0 <= index < len(self.replay.lanes) and point.x() >= LEFT:
            lane = self.replay.lanes[index]
            finish = float(self.replay.result.finish)
            time = (point.x() - LEFT) / (self.right - LEFT) * finish
            pos = bisect_right(lane, time, key=attrgetter("start"))
            if pos and time < lane[pos - 1].finish:
                r = lane[pos - 1]
                if self.bar(r.lane, r.start, r.finish).contains(point):
                    QToolTip.showText(
                        event.globalPosition().toPoint(),
                        f"{r.job.id}（通道 {r.lane}）\n到达 {clock(r.job.arrival)}，"
                        f"等待 {clock(r.wait)}\n检查 {clock(r.start)} 至 {clock(r.finish)}",
                        self,
                    )
                    return
        QToolTip.hideText()

    def text(self, p: QPainter, rect: QRectF, text: str, align=CENTER, color=INK) -> None:
        p.setPen(color)
        p.drawText(
            rect,
            align,
            p.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, int(rect.width()) + 1),
        )

    def draw_service(self, p: QPainter, r: Service, fill: QColor, edge: QColor) -> None:
        rect = self.bar(r.lane, r.start, r.finish)
        if rect.width() < 3:  # outlines would hide the fill of very short bars
            rect.setWidth(max(0.8, rect.width()))
            p.fillRect(rect, edge)
            return
        p.setPen(QPen(edge, 1))
        p.setBrush(fill)
        p.drawRect(rect)
        if p.fontMetrics().horizontalAdvance(r.job.id) + 4 <= rect.width():
            self.text(p, rect, r.job.id)

    def draw_axis(self, p: QPainter, top: float, bottom: float) -> None:
        assert self.replay
        finish = float(self.replay.result.finish or 1)
        step = tick_step(finish, max(2, int((self.right - LEFT) / 60)))
        for t in range(0, int(finish) + 1, step):
            x = self.x(t)
            p.setPen(QPen(GRID, 1))
            p.drawLine(QPointF(x, top), QPointF(x, bottom))
            self.text(p, QRectF(x - 40, bottom + 4, 80, 18), str(t))
        p.setPen(QPen(INK, 1))
        p.drawLine(QPointF(LEFT, bottom), QPointF(self.right, bottom))

    def draw_queue(self, p: QPainter) -> None:
        assert self.replay
        samples = self.replay.result.samples
        bottom = self.lanes_top - GAP
        self.text(p, QRectF(LEFT, 6, 300, 20), "等待队列长度（件）", ALIGN_LEFT)
        peak = max((s.waiting for s in samples), default=0) or 1
        step = tick_step(peak, 5)
        limit = ceil(peak / step) * step
        scale = (bottom - TOP) / limit
        self.draw_axis(p, TOP, bottom)
        for value in range(0, limit + 1, step):
            y = bottom - value * scale
            if value:
                p.setPen(QPen(GRID, 1))
                p.drawLine(QPointF(LEFT, y), QPointF(self.right, y))
            self.text(p, QRectF(LEFT - 70, y - 9, 62, 18), str(value), ALIGN_RIGHT)
        path = QPainterPath(QPointF(LEFT, bottom))
        previous = bottom
        for s in samples:
            x = self.x(s.time)
            path.lineTo(x, previous)
            previous = bottom - s.waiting * scale
            path.lineTo(x, previous)
        p.setPen(QPen(LINE, 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

    def draw_legend(self, p: QPainter, y: float) -> None:
        assert self.replay
        items = [("正在检查", QBrush(NOW), NOW_EDGE)]
        if self.replay.result.outages:
            items.append(("计划停用", QBrush(GRAY, Qt.BrushStyle.BDiagPattern), GRAY))
        x = self.right
        for name, brush, edge in items:
            width = p.fontMetrics().horizontalAdvance(name) + 2
            x -= width
            self.text(p, QRectF(x, y, width, 20), name, ALIGN_LEFT)
            x -= 26
            p.setPen(QPen(edge, 1))
            p.setBrush(brush)
            p.drawRect(QRectF(x, y + 5, 20, 10))
            x -= 16

    def draw_lanes(self, p: QPainter) -> None:
        assert self.replay
        run = self.replay.result
        top, bottom = self.lanes_top, self.height() - BOTTOM
        self.text(p, QRectF(LEFT, top - 28, 300, 20), "通道工作时间", ALIGN_LEFT)
        self.draw_legend(p, top - 28)
        self.draw_axis(p, top, bottom)
        self.text(p, QRectF(LEFT, bottom + 24, self.right - LEFT, 20), "时刻（时间单位）")
        frames = [
            self.bar(o.window.lane, o.window.start, min(o.window.end, run.finish)).adjusted(
                0, -4, 0, 4
            )
            for o in run.outages
            if o.window.start < run.finish
        ]
        # Hatching stays visible only where the lane is really idle. The frame shows the plan.
        for frame in frames:
            p.fillRect(frame, QBrush(GRAY, Qt.BrushStyle.BDiagPattern))
        for lane in self.replay.lanes:
            for r in lane:
                self.draw_service(p, r, BAR, BAR_EDGE)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(GRAY, 1, Qt.PenStyle.DashLine))
        for frame in frames:
            p.drawRect(frame)

    def draw_state(self, p: QPainter, lane: int, state: LaneState) -> None:
        y = self.lanes_top + (lane - 1) * self.row + self.row / 2
        if state.active:
            status = ("续做 " if state.blocked else "检查 ") + state.active.job.id
            self.draw_service(p, state.active, NOW, NOW_EDGE)
        else:
            status = "停用" if state.blocked else "空闲"
        self.text(p, QRectF(4, y - 18, LEFT - 14, 18), f"通道 {lane}", ALIGN_RIGHT)
        self.text(p, QRectF(4, y, LEFT - 14, 18), status, ALIGN_RIGHT, GRAY)

    def base(self) -> QPixmap:
        """Render at the screen's pixel ratio, so text stays sharp on scaled displays."""
        ratio = self.devicePixelRatioF()
        size = self.size() * ratio
        if self.cache is None or self.cache.size() != size:
            self.cache = QPixmap(size)
            self.cache.setDevicePixelRatio(ratio)
            self.cache.fill(QColor("white"))
            with QPainter(self.cache) as p:
                p.setFont(self.font())
                p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
                self.draw_queue(p)
                self.draw_lanes(p)
        return self.cache

    def paintEvent(self, event: QPaintEvent) -> None:
        with QPainter(self) as p:
            if self.replay is None:
                p.fillRect(self.rect(), QColor("white"))
                self.text(p, QRectF(self.rect()), "参数已修改，请点击“运行”", color=GRAY)
                return
            p.drawPixmap(0, 0, self.base())
            for lane, state in enumerate(self.states, 1):
                self.draw_state(p, lane, state)
            x = self.x(self.now)
            p.setPen(QPen(CURSOR, 1))
            p.drawLine(QPointF(x, TOP), QPointF(x, self.lanes_top - GAP))
            p.drawLine(QPointF(x, self.lanes_top), QPointF(x, self.height() - BOTTOM))
