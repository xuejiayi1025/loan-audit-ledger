"""全局配置与路径。"""
import sys
from pathlib import Path

APP_NAME = "放款材料审核台账"
APP_VERSION = "v0.2"
APP_AUTHOR = "AlphaX"


def app_dir() -> Path:
    """程序所在目录：打包后是 exe 同目录，开发时是项目根目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_path(*parts) -> Path:
    """随程序分发的只读资源（打包后解压在 _MEIPASS）。"""
    base = Path(getattr(sys, "_MEIPASS", app_dir()))
    return base.joinpath(*parts)


APP_DIR = app_dir()
DATA_DIR = APP_DIR / "data"
DB_PATH = DATA_DIR / "ledger.db"
ATTACH_DIR = DATA_DIR / "attachments"
BACKUP_DIR = DATA_DIR / "backup"

DEFAULT_DUE_DAYS = 5      # 导入当天 + N 天
REMIND_BLUE = 5           # 剩余 = 5 天，蓝
REMIND_ORANGE = 3         # 剩余 = 3 天，橙
REMIND_RED = 1            # 剩余 <= 1 天，红

COLORS = {
    "normal": "#8E8E93",
    "blue": "#007AFF",
    "orange": "#FF9500",
    "red": "#FF3B30",
    "overdue": "#D70015",
    "done": "#34C759",
}

STATUS_TEXT = {"open": "待补材料", "done": "已补齐"}


def ensure_dirs():
    for d in (DATA_DIR, ATTACH_DIR, BACKUP_DIR):
        d.mkdir(parents=True, exist_ok=True)
