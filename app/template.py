"""生成空白导入模板（与内置模板保持一致）。"""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

HEADERS = ["一级支行", "二级支行", "授信客户名称", "放款额度(万元)", "放款时间", "审核意见", "主要问题"]
WIDTHS = [16, 16, 22, 15, 14, 50, 32]
NOTE = (
    "填写说明：一笔贷款涉及多条审核意见时，一条占一行；"
    "前五列的支行、客户、额度、放款时间只在第一条填，往下的行留空即可，程序会自动归到同一笔。"
    "审核意见里不要再写 1. 2. 3. 编号。"
)
SAMPLE = [
    ["城东支行", "营业部", "张三", 4200, "2026-11-05",
     "账户监管协议第 2 页空白处未填写完整", "合同文本填写质量差，同类问题反复出现"],
    ["", "", "", "", "", "抵押合同尾页需补个人身份证及单位统一信用代码", ""],
    ["", "", "", "", "", "担保人与借款人关系证明", ""],
]

HEAD_FILL = PatternFill("solid", fgColor="F0F2F5")
NOTE_FILL = PatternFill("solid", fgColor="FFFDF5")
THIN = Side(style="thin", color="D0D0D5")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def build_template(path: str, with_sample: bool = True) -> str:
    wb = Workbook()
    ws = wb.active
    ws.title = "审核意见"
    ncol = len(HEADERS)

    for i, (h, w) in enumerate(zip(HEADERS, WIDTHS), 1):
        c = ws.cell(row=1, column=i, value=h)
        c.font = Font(name="微软雅黑", size=10.5, bold=True)
        c.fill = HEAD_FILL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
        ws.column_dimensions[c.column_letter].width = w
    ws.row_dimensions[1].height = 32

    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncol)
    note = ws.cell(row=2, column=1, value=NOTE)
    note.font = Font(name="微软雅黑", size=9, color="7A6A3A")
    note.fill = NOTE_FILL
    note.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    for col in range(1, ncol + 1):
        ws.cell(row=2, column=col).border = BORDER
    ws.row_dimensions[2].height = 34

    start = 3
    if with_sample:
        for r, row in enumerate(SAMPLE, start):
            for cidx, val in enumerate(row, 1):
                cell = ws.cell(row=r, column=cidx, value=val if val != "" else None)
                cell.font = Font(name="微软雅黑", size=10.5)
                cell.border = BORDER
                cell.alignment = Alignment(
                    vertical="center", wrap_text=cidx in (6, 7),
                    horizontal="center" if cidx in (4, 5) else "left",
                )
                if cidx == 4 and val not in ("", None):
                    cell.number_format = "#,##0.00"

    ws["F1"].comment = Comment(
        "每条意见占一行，不要写 1. 2. 3.，也不要用分号串成一段。\n"
        "同一笔贷款的后续意见，前五列留空。", "AlphaX", height=110, width=280
    )
    ws["A1"].comment = Comment(
        "建议从下拉里选，避免「城东」和「城东支行」被当成两个支行。", "AlphaX",
        height=80, width=240
    )
    ws["D1"].comment = Comment("只填数字，单位万元。不要写「4200万」。", "AlphaX",
                               height=70, width=240)
    ws["E1"].comment = Comment(
        "填日期，如 2026-11-05，也可以写 2026/11/5 或 2026年11月5日。留空也可以。",
        "AlphaX", height=70, width=260
    )

    opts = wb.create_sheet("选项")
    opts["A1"] = "支行名单"
    opts.sheet_state = "hidden"

    dv_branch = DataValidation(
        type="list", formula1="=选项!$A$2:$A$50", allow_blank=True,
        showErrorMessage=False, promptTitle="一级支行", prompt="从下拉选，或直接输入",
    )
    ws.add_data_validation(dv_branch)
    dv_branch.add(f"A{start}:A500")

    dv_amount = DataValidation(
        type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=True,
        showErrorMessage=True, errorTitle="格式不对",
        error="放款额度请只填数字，单位万元，例如 4200",
        promptTitle="放款额度", prompt="只填数字，单位万元",
    )
    ws.add_data_validation(dv_amount)
    dv_amount.add(f"D{start}:D500")

    ws.freeze_panes = "A3"
    ws.print_title_rows = "1:2"
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
