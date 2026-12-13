"""Visual theme shared by desktop views."""

THEME = """
QWidget { font: 14px "Microsoft YaHei UI", "Noto Sans CJK SC", sans-serif; color: #18334e; }
QWidget#root { background: #f0f4f8; }
QFrame#card, QTabWidget::pane { background: white; border: 1px solid #dfe7ee; border-radius: 10px; }
QLabel { background: transparent; border: none; }
QLabel#title { font-size: 23px; font-weight: 700; color: #142d48; }
QLabel#brand { font-size: 22px; font-weight: 800; color: #00796f; }
QLabel#section { font-size: 15px; font-weight: 700; color: #173858; }
QLabel#sub { font-size: 12px; color: #61758b; }
QLabel#number { font-size: 23px; font-weight: 700; color: #163451; }
QLabel#time { font-size: 16px; font-weight: 700; color: #00776d; }
QLabel#queue { background: #ebf7f5; color: #056860; font-weight: 600; border-radius: 7px; padding: 10px; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
 background: #f8fafc; border: 1px solid #d7e2eb; border-radius: 6px; padding: 6px; min-height: 19px; }
QLineEdit:focus, QComboBox:focus { border-color: #138679; }
QPushButton { background: white; border: 1px solid #cfdbe6; border-radius: 6px;
 padding: 7px 10px; font-weight: 600; }
QPushButton:hover { background: #e6f5f3; border-color: #138679; }
QPushButton#primary { color: white; background: #007e73; border-color: #007e73; }
QPushButton#primary:hover { background: #08665d; }
QPushButton:disabled, QComboBox:disabled, QLineEdit:disabled { background: #f2f5f8; color: #9eabb9; border-color: #ebeff4; }
QTabBar::tab { padding: 10px 20px; font-weight: 600; color: #66798f; }
QTabBar::tab:selected { color: #007e73; border-bottom: 3px solid #007e73; }
QScrollArea,QTableWidget { border: none; background: white; }
QHeaderView::section { background: #eef4f8; padding: 8px; border: none; font-weight: 600; }
QTableWidget { gridline-color: #e6edf3; alternate-background-color: #f7fafc; }
QSlider::groove:horizontal { background: #dbe5ee; height: 5px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #11877b; }
QSlider::handle:horizontal { width: 13px; margin: -4px 0; border-radius: 6px; background: #08776e; }
"""
