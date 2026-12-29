"""剩余天数与颜色级别计算。"""
from datetime import date, datetime

from . import config


def parse_date(s: str):
    if not s:
        return None
    s = str(s).strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y%m%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def days_left(due: str):
    d = parse_date(due)
    if not d:
        return None
    return (d - date.today()).days


def level_of(status: str, nearest_due: str):
    """返回 (级别, 显示文字)。级别对应 config.COLORS 的键。"""
    if status == "done":
        return "done", "已补齐"
    d = days_left(nearest_due)
    if d is None:
        return "normal", "—"
    if d < 0:
        return "overdue", f"逾期 {-d} 天"
    if d == 0:
        return "red", "今天到期"
    if d <= config.REMIND_RED:
        return "red", f"剩 {d} 天"
    if d <= config.REMIND_ORANGE:
        return "orange", f"剩 {d} 天"
    if d <= config.REMIND_BLUE:
        return "blue", f"剩 {d} 天"
    return "normal", f"剩 {d} 天"


def color_of(level: str) -> str:
    return config.COLORS.get(level, config.COLORS["normal"])


def is_urgent(level: str) -> bool:
    return level in ("red", "overdue")
