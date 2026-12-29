"""导出 Excel 台账：同一笔贷款的公共信息合并单元格。"""
from datetime import date

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import db, remind

HEAD_FILL = PatternFill("solid", fgColor="F5F5F7")
OVERDUE_FILL = PatternFill("solid", fgColor="FFF1F0")
RETURNED_FILL = PatternFill("solid", fgColor="FDF3E7")
DONE_FILL = PatternFill("solid", fgColor="F1F9F2")
HEAD_FONT = Font(bold=True)

DETAIL_COLS = [
    ("序号", 6), ("一级支行", 15), ("借款人", 13), ("金额(万元)", 11), ("放款时间", 12),
    ("待补材料要求", 44), ("补充期限", 11), ("剩余天数", 9), ("状态", 11),
    ("审核人", 9), ("审核日期", 11), ("备注", 18), ("主要问题", 32),
]
SUMMARY_COLS = [
    ("一级支行", 18), ("涉及贷款笔数", 13), ("待补项数", 11),
    ("其中逾期项数", 13), ("涉及金额合计(万元)", 18), ("最早到期日", 13),
]

# 贷款级列：同一笔贷款的这些列纵向合并
LOAN_COLS = (2, 3, 4, 5, 10, 11, 12, 13)
# 材料级列：每行独立
ITEM_COLS = (1, 6, 7, 8, 9)


def _style_header(ws, cols):
    for i, (name, width) in enumerate(cols, 1):
        cell = ws.cell(row=1, column=i, value=name)
        cell.fill = HEAD_FILL
        cell.font = HEAD_FONT
        cell.alignment = Alignment(vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.freeze_panes = "A2"
    ws.row_dimensions[1].height = 22


def _merge_block(ws, start_row, end_row, loan_fill):
    """把一段连续行的借款人、金额等贷款级列合并成一格。"""
    if end_row <= start_row:
        return
    for col in LOAN_COLS:
        ws.merge_cells(
            start_row=start_row, start_column=col, end_row=end_row, end_column=col
        )
        cell = ws.cell(row=start_row, column=col)
        cell.alignment = Alignment(vertical="center", wrap_text=(col in (12, 13)))
        if loan_fill:
            cell.fill = loan_fill


def export(path: str, include_done: bool = False) -> int:
    loans = db.list_loans()
    wb = Workbook()

    # ---------------- 待补明细 ----------------
    ws = wb.active
    ws.title = "待补明细"
    _style_header(ws, DETAIL_COLS)

    seq = 0
    for loan in loans:
        items = [
            it for it in db.list_items(loan["id"])
            if include_done or it["status"] != "done"
        ]
        if not items:
            continue

        start_row = ws.max_row + 1
        any_overdue = False
        for it in items:
            seq += 1
            done = it["status"] == "done"
            d = remind.days_left(it["due_date"])
            if done:
                status = "已补"
            elif d is not None and d < 0:
                status = "已逾期"
                any_overdue = True
            else:
                status = "待补"

            ws.append([
                seq,
                loan["branch_l1"] or "",
                loan["borrower"] or "",
                loan["amount_wan"],
                loan["loan_date"] or "",
                it["content"],
                it["due_date"] or "",
                "" if d is None else d,
                status,
                loan["reviewer"] or "",
                loan["review_date"] or "",
                loan["remark"] or "",
                loan["main_issue"] or "",
            ])
            row = ws.max_row
            if status == "已逾期":
                fill = OVERDUE_FILL
            elif done:
                fill = DONE_FILL
            else:
                fill = None
            if fill:
                for col in ITEM_COLS:
                    ws.cell(row=row, column=col).fill = fill

        if any_overdue:
            loan_fill = OVERDUE_FILL
        elif loan["status"] == "done":
            loan_fill = DONE_FILL
        else:
            loan_fill = None
        _merge_block(ws, start_row, ws.max_row, loan_fill)

    # ---------------- 支行汇总 ----------------
    ws2 = wb.create_sheet("支行汇总")
    _style_header(ws2, SUMMARY_COLS)
    stat = {}
    for loan in loans:
        items = [i for i in db.list_items(loan["id"]) if i["status"] == "open"]
        if not items:
            continue
        key = loan["branch_l1"] or "（未填支行）"
        s = stat.setdefault(
            key, {"loans": set(), "items": 0, "overdue": 0, "amount": 0.0, "first": None}
        )
        s["loans"].add(loan["id"])
        s["items"] += len(items)
        s["amount"] += loan["amount_wan"] or 0
        for it in items:
            d = remind.days_left(it["due_date"])
            if d is not None and d < 0:
                s["overdue"] += 1
            if it["due_date"] and (s["first"] is None or it["due_date"] < s["first"]):
                s["first"] = it["due_date"]
    for key in sorted(stat):
        s = stat[key]
        ws2.append([key, len(s["loans"]), s["items"], s["overdue"],
                    round(s["amount"], 2), s["first"] or ""])

    wb.save(path)
    return seq


def default_filename() -> str:
    return f"放款材料补充台账_{date.today().strftime('%Y%m%d')}.xlsx"
