"""共用小部件工厂。"""
from PySide6.QtWidgets import QCalendarWidget, QDateEdit


def styled_calendar() -> QCalendarWidget:
    cal = QCalendarWidget()
    cal.setVerticalHeaderFormat(QCalendarWidget.NoVerticalHeader)  # 去掉左侧周数
    cal.setGridVisible(False)
    cal.setMinimumSize(340, 270)
    return cal


def apply_calendar(edit: QDateEdit):
    """给 QDateEdit 换上统一的日历弹窗。"""
    edit.setCalendarPopup(True)
    edit.setDisplayFormat("yyyy-MM-dd")
    edit.setCalendarWidget(styled_calendar())
    return edit
