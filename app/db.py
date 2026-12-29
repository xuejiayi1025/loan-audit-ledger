"""SQLite 数据访问层。"""
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS loan (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    borrower    TEXT NOT NULL,
    amount_wan  REAL,
    branch_l1   TEXT,
    branch_l2   TEXT,
    manager     TEXT,
    reviewer    TEXT,
    review_date TEXT,
    default_due TEXT,
    remark      TEXT,
    main_issue  TEXT,
    loan_date   TEXT,
    status      TEXT DEFAULT 'open',
    attachment  TEXT,
    custom_json TEXT DEFAULT '{}',
    created_at  TEXT,
    updated_at  TEXT
);
CREATE TABLE IF NOT EXISTS item (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    loan_id   INTEGER NOT NULL REFERENCES loan(id) ON DELETE CASCADE,
    seq       INTEGER,
    content   TEXT NOT NULL,
    due_date  TEXT,
    status    TEXT DEFAULT 'open',
    done_date TEXT,
    remark    TEXT
);
CREATE TABLE IF NOT EXISTS field_def (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT NOT NULL,
    ftype        TEXT DEFAULT 'text',
    show_in_list INTEGER DEFAULT 0,
    sort         INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS setting (
    key   TEXT PRIMARY KEY,
    value TEXT
);
CREATE INDEX IF NOT EXISTS idx_item_loan   ON item(loan_id);
CREATE INDEX IF NOT EXISTS idx_item_status ON item(status);
CREATE INDEX IF NOT EXISTS idx_loan_branch ON loan(branch_l1);
"""


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect() -> sqlite3.Connection:
    config.ensure_dirs()
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def session():
    """用完即关，避免句柄泄漏导致库文件被占用。"""
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


REQUIRED_TABLES = ("loan", "item", "field_def", "setting")


def init_db():
    """建库建表。库文件损坏或不可写时抛出 RuntimeError，由入口统一提示。"""
    config.ensure_dirs()
    try:
        with session() as conn:
            conn.executescript(SCHEMA)
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(loan)")}
            if "main_issue" not in cols:  # 老库补列
                conn.execute("ALTER TABLE loan ADD COLUMN main_issue TEXT")
            if "loan_date" not in cols:
                conn.execute("ALTER TABLE loan ADD COLUMN loan_date TEXT")
            # 老数据的「需退回重报」统一转回待补材料
            conn.execute("UPDATE loan SET status='open' WHERE status='returned'")
            names = {
                r[0] for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
            missing = [t for t in REQUIRED_TABLES if t not in names]
            if missing:
                raise sqlite3.DatabaseError(f"缺少数据表：{'、'.join(missing)}")
    except (sqlite3.DatabaseError, OSError) as exc:
        raise RuntimeError(f"{exc}（库文件：{config.DB_PATH}）") from exc
    backup()


def backup(keep: int = 7):
    """启动时备份一次，保留最近 keep 份。"""
    if not config.DB_PATH.exists():
        return
    config.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    shutil.copy2(config.DB_PATH, config.BACKUP_DIR / f"ledger_{stamp}.db")
    files = sorted(config.BACKUP_DIR.glob("ledger_*.db"))
    for f in files[:-keep]:
        try:
            f.unlink()
        except OSError:
            pass


# ---------- 设置 ----------
def get_setting(key: str, default: str = "") -> str:
    with session() as conn:
        row = conn.execute("SELECT value FROM setting WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str):
    with session() as conn:
        conn.execute(
            "INSERT INTO setting(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, value),
        )


# ---------- 贷款 ----------
def due_days() -> int:
    try:
        return int(get_setting("due_days", str(config.DEFAULT_DUE_DAYS)))
    except ValueError:
        return config.DEFAULT_DUE_DAYS


def add_loan(data: dict, items: list[dict]) -> int:
    ts = now()
    with session() as conn:
        cur = conn.execute(
            """INSERT INTO loan(borrower, amount_wan, branch_l1, branch_l2, manager,
                                reviewer, review_date, default_due, remark, main_issue,
                                loan_date, status, attachment, created_at, updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                data.get("borrower", ""),
                data.get("amount_wan"),
                data.get("branch_l1", ""),
                data.get("branch_l2", ""),
                data.get("manager", ""),
                data.get("reviewer", ""),
                data.get("review_date", ""),
                data.get("default_due", ""),
                data.get("remark", ""),
                data.get("main_issue", ""),
                data.get("loan_date", ""),
                data.get("status", "open"),
                data.get("attachment", ""),
                ts,
                ts,
            ),
        )
        loan_id = cur.lastrowid
        for i, it in enumerate(items, 1):
            conn.execute(
                "INSERT INTO item(loan_id, seq, content, due_date, status) VALUES(?,?,?,?,'open')",
                (loan_id, i, it.get("content", ""), it.get("due_date", "")),
            )
    return loan_id


def update_loan(loan_id: int, **fields):
    if not fields:
        return
    fields["updated_at"] = now()
    keys = ", ".join(f"{k}=?" for k in fields)
    with session() as conn:
        conn.execute(f"UPDATE loan SET {keys} WHERE id=?", (*fields.values(), loan_id))


def delete_loan(loan_id: int):
    with session() as conn:
        conn.execute("DELETE FROM loan WHERE id=?", (loan_id,))


def find_duplicate(borrower: str, amount, review_date: str):
    with session() as conn:
        return conn.execute(
            "SELECT id FROM loan WHERE borrower=? AND IFNULL(amount_wan,0)=IFNULL(?,0) "
            "AND IFNULL(review_date,'')=IFNULL(?,'')",
            (borrower, amount, review_date),
        ).fetchone()


def list_loans() -> list[dict]:
    """返回贷款列表，附带待补项统计与最近期限。"""
    with session() as conn:
        rows = conn.execute(
            """SELECT l.*,
                      (SELECT COUNT(*) FROM item i WHERE i.loan_id=l.id) AS item_total,
                      (SELECT COUNT(*) FROM item i WHERE i.loan_id=l.id AND i.status='done') AS item_done,
                      (SELECT MIN(i.due_date) FROM item i
                        WHERE i.loan_id=l.id AND i.status='open' AND IFNULL(i.due_date,'')<>'') AS nearest_due
                 FROM loan l ORDER BY l.id DESC"""
        ).fetchall()
    return [dict(r) for r in rows]


def branches() -> list[str]:
    with session() as conn:
        rows = conn.execute(
            "SELECT DISTINCT branch_l1 FROM loan WHERE IFNULL(branch_l1,'')<>'' ORDER BY branch_l1"
        ).fetchall()
    return [r["branch_l1"] for r in rows]


# ---------- 待补项 ----------
def list_items(loan_id: int) -> list[dict]:
    """未完成项按期限升序在前，已完成项沉底。"""
    with session() as conn:
        rows = conn.execute(
            """SELECT * FROM item WHERE loan_id=?
               ORDER BY CASE status WHEN 'open' THEN 0 ELSE 1 END,
                        IFNULL(due_date, '9999'), seq, id""",
            (loan_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def add_item(loan_id: int, content: str, due_date: str) -> int:
    with session() as conn:
        seq = conn.execute(
            "SELECT IFNULL(MAX(seq),0)+1 FROM item WHERE loan_id=?", (loan_id,)
        ).fetchone()[0]
        cur = conn.execute(
            "INSERT INTO item(loan_id, seq, content, due_date, status) VALUES(?,?,?,?,'open')",
            (loan_id, seq, content, due_date),
        )
        return cur.lastrowid


def update_item(item_id: int, **fields):
    if not fields:
        return
    keys = ", ".join(f"{k}=?" for k in fields)
    with session() as conn:
        conn.execute(f"UPDATE item SET {keys} WHERE id=?", (*fields.values(), item_id))


def delete_item(item_id: int):
    with session() as conn:
        conn.execute("DELETE FROM item WHERE id=?", (item_id,))


def refresh_loan_status(loan_id: int):
    """两态：仍有未完成项 -> open；全部完成 -> done。"""
    with session() as conn:
        row = conn.execute(
            """SELECT COUNT(*) AS total,
                      SUM(CASE WHEN status='open' THEN 1 ELSE 0 END) AS open_cnt
                 FROM item WHERE loan_id=?""",
            (loan_id,),
        ).fetchone()
        total = row["total"] or 0
        open_cnt = row["open_cnt"] or 0
        status = "done" if total and open_cnt == 0 else "open"
        conn.execute(
            "UPDATE loan SET status=?, updated_at=? WHERE id=?", (status, now(), loan_id)
        )


def today_str() -> str:
    return date.today().isoformat()