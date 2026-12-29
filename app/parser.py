"""放款审核意见（xlsx 模板）解析器。

约定：一笔贷款的第一行填一级支行/二级支行/客户名称/额度/放款时间，后续行只填审核意见；
遇到「一级支行有值」即视为新起一笔。也兼容旧模板（一个单元格里写 1. 2. 3.）。
"""
import re
from datetime import date, datetime, timedelta

from openpyxl import load_workbook

COLUMN_ALIASES = {
    "branch_l1": ("一级支行",),
    "branch_l2": ("二级支行", "网点"),
    "borrower": ("授信客户", "客户名称", "借款人", "客户"),
    "amount": ("放款额度", "额度", "金额"),
    "loan_date": ("放款时间", "放款日期", "放款日"),
    "opinion": ("审核意见", "审查意见"),
    "main_issue": ("主要问题",),
}

NUMBERED = re.compile(
    r"(?:^|\n)\s*(?:[（(]?\d{1,2}[)）.、．]|[①-⑳]|[一二三四五六七八九十]{1,2}[、.．])"
)


def _norm(value) -> str:
    if value is None:
        return ""
    return str(value).replace("\r", "").strip()


def _to_wan(value):
    """返回 (金额, 是否合法)。支持 4200 / 4,200 / 4200万元 / 4200元。"""
    if value is None or value == "":
        return None, True
    if isinstance(value, (int, float)):
        return float(value), True
    text = str(value).strip().replace(",", "").replace("，", "").replace(" ", "")
    unit_yuan = text.endswith("元")
    if unit_yuan:
        text = text[:-1]
    for suffix in ("万元", "万"):
        if text.endswith(suffix):
            text = text[: -len(suffix)]
            break
    try:
        num = float(text)
    except ValueError:
        return None, False
    return (num / 10000 if unit_yuan else num), True


def _to_date(value) -> str:
    """把 Excel 日期或各种写法统一成 yyyy-mm-dd，认不出返回空串。"""
    if value is None or value == "":
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    m = re.search(r"(\d{4})\s*[年\-./]\s*(\d{1,2})\s*[月\-./]\s*(\d{1,2})", text)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError:
            return ""
    return ""


def _split_items(raw: str) -> list[str]:
    """把一个单元格拆成多条待补材料。优先按换行，其次按编号。"""
    text = _norm(raw)
    if not text:
        return []
    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    if len(lines) > 1:
        out = []
        for ln in lines:
            cleaned = re.sub(r"^\s*(?:[（(]?\d{1,2}[)）.、．]|[①-⑳])\s*", "", ln)
            cleaned = cleaned.strip(" ；;。")
            if cleaned:
                out.append(cleaned)
        return out
    if NUMBERED.search(text):
        return [p.strip(" ；;。") for p in NUMBERED.split(text) if p.strip(" ；;。")]
    return [text.strip(" ；;。")]


def _match_headers(row_values) -> dict:
    mapping = {}
    for idx, value in enumerate(row_values):
        text = _norm(value)
        if not text:
            continue
        for field, aliases in COLUMN_ALIASES.items():
            if field in mapping:
                continue
            if any(a in text for a in aliases):
                mapping[field] = idx
                break
    return mapping


def parse_xlsx(path: str, due_days: int = 5) -> dict:
    """返回 {loans, total_items, warnings}。任何字段缺失都不阻断，标黄交给人工。"""
    wb = load_workbook(path, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))

    header_idx, mapping = None, {}
    for i, row in enumerate(rows[:10]):
        found = _match_headers(row)
        if "borrower" in found and "opinion" in found:
            header_idx, mapping = i, found
            break
    if header_idx is None:
        return {
            "loans": [],
            "total_items": 0,
            "warnings": ["没找到表头。表格里应同时有「授信客户名称」和「审核意见」两列。"],
        }

    note_rows = set()
    for rng in ws.merged_cells.ranges:
        if rng.min_col == 1 and rng.max_col > 1:
            for r in range(rng.min_row, rng.max_row + 1):
                note_rows.add(r)

    def cell(row, field):
        idx = mapping.get(field)
        if idx is None or idx >= len(row):
            return None
        return row[idx]

    due = (date.today() + timedelta(days=due_days)).isoformat()
    loans, warnings = [], []
    current = None

    for excel_row, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        if not any(_norm(v) for v in row):
            continue
        if excel_row in note_rows:
            continue
        first = _norm(row[0]) if row else ""
        if first.startswith(("填写说明", "说明", "注：", "注:", "备注：")):
            continue

        branch1 = _norm(cell(row, "branch_l1"))
        branch2 = _norm(cell(row, "branch_l2"))
        borrower = _norm(cell(row, "borrower"))
        raw_amount = cell(row, "amount")
        loan_date = _to_date(cell(row, "loan_date"))
        opinion = _norm(cell(row, "opinion"))
        main_issue = _norm(cell(row, "main_issue"))

        if branch1 or borrower or raw_amount not in (None, ""):
            amount, ok = _to_wan(raw_amount)
            note = ""
            if not borrower:
                note = "客户名称为空"
            elif not ok:
                note = "放款额度不是数字"
            current = {
                "excel_row": excel_row,
                "branch_l1": branch1,
                "branch_l2": branch2,
                "borrower": borrower,
                "amount_wan": amount,
                "loan_date": loan_date,
                "main_issue": main_issue,
                "default_due": due,
                "items": [],
                "skip": bool(note),
                "note": note,
            }
            loans.append(current)
            if note:
                warnings.append(f"第 {excel_row} 行：{note}")
        elif current is None:
            if opinion:
                warnings.append(f"第 {excel_row} 行：前面没有客户信息，该行意见被忽略")
            continue

        if main_issue and current and not current["main_issue"]:
            current["main_issue"] = main_issue
        if loan_date and current and not current["loan_date"]:
            current["loan_date"] = loan_date
        for item in _split_items(opinion):
            current["items"].append({"content": item, "due_date": due})

    for loan in loans:
        if not loan["items"] and not loan["skip"]:
            loan["note"] = "没有审核意见"
            loan["skip"] = True
            warnings.append(
                f"第 {loan['excel_row']} 行：{loan['borrower'] or '未知客户'} 没有审核意见"
            )

    total = sum(len(l["items"]) for l in loans)
    return {"loans": loans, "total_items": total, "warnings": warnings}
