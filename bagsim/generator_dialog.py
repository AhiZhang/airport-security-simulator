"""Desktop settings for the same generator used by the CLI."""

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QSpinBox,
    QWidget,
)

from .model import Job
from .workloads import PROFILES, generate


class GeneratorDialog(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("随机生成行李")
        form = QFormLayout(self)
        self.profile = QComboBox()
        for title, key in zip(("泊松到达", "成批到达", "长短混合"), PROFILES, strict=True):
            self.profile.addItem(title, key)
        self.count = QSpinBox()
        self.count.setRange(1, 300000)
        self.count.setValue(120)
        self.rate = QDoubleSpinBox()
        self.rate.setRange(0.01, 10000)
        self.rate.setValue(0.8)
        self.seed = QSpinBox()
        self.seed.setRange(0, 2147483647)
        self.seed.setValue(42)
        form.addRow("类型", self.profile)
        form.addRow("行李件数", self.count)
        form.addRow("每单位时间到达件数", self.rate)
        form.addRow("随机种子", self.seed)
        actions = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        actions.button(QDialogButtonBox.StandardButton.Ok).setText("确定")
        actions.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        actions.accepted.connect(self.accept)
        actions.rejected.connect(self.reject)
        form.addRow(actions)

    def jobs(self) -> list[Job]:
        return generate(
            self.profile.currentData(), self.count.value(), self.seed.value(), self.rate.value()
        )
