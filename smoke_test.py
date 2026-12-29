"""离屏自检：验证界面能建起来、数据能进出、导出能合并。"""
import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app import config, db, exporter, parser, template

tmp = Path(tempfile.mkdtemp(prefix="ledger_test_"))
config.APP_DIR = tmp
config.DATA_DIR = tmp / "data"
config.DB_PATH = config.DATA_DIR / "ledger.db"
config.ATTACH_DIR = config.DATA_DIR / "attachments"
config.BACKUP_DIR = config.DATA_DIR / "backup"

from app.ui.main_window import MainWindow

db.init_db()

# 1. 模板生成
tpl = str(tmp / "tpl.xlsx")
template.build_template(tpl)
print("模板已生成:", Path(tpl).exists())

# 2. 解析
parsed = parser.parse_xlsx(tpl, 5)
print("解析:", len(parsed["loans"]), "笔 /", parsed["total_items"], "条 / 警告", parsed["warnings"])

# 3. 入库
ids = []
for row in parsed["loans"]:
    ids.append(db.add_loan({**row, "attachment": ""}, row["items"]))
print("入库 id:", ids)

# 再造一笔逾期，便于看颜色
db.add_loan(
    {"borrower": "李四", "amount_wan": 800, "branch_l1": "城西支行",
     "default_due": (date.today() - timedelta(days=2)).isoformat()},
    [{"content": "房产证复印件", "due_date": (date.today() - timedelta(days=2)).isoformat()}],
)
db.add_loan(
    {"borrower": "王五", "amount_wan": 1500, "branch_l1": "城东支行",
     "default_due": (date.today() + timedelta(days=5)).isoformat()},
    [{"content": "借款合同签字页缺章",
      "due_date": (date.today() + timedelta(days=5)).isoformat()}],
)

app = QApplication(sys.argv)
app.setStyleSheet(open("assets/style.qss", encoding="utf-8").read())

win = MainWindow()
win.show()
app.processEvents()

print("标题:", win.windowTitle())
print("列表行数:", win.model.rowCount())
print("横幅:", win.banner.text())

win.select_loan(ids[0])
app.processEvents()
print("详情:", win.detail.lbl_title.text(), "|", win.detail.lbl_sub.text())
print("详情加载:", win.detail.lbl_title.text())

it = win.detail.items.item(0)
it.setCheckState(Qt.Checked)
app.processEvents()
row = {r["id"]: r for r in db.list_loans()}[ids[0]]
print("勾掉一项后:", row["item_done"], "/", row["item_total"], "|", win.detail.lbl_sub.text())


item = win.detail.items.item(0)
db.update_item(item.data(Qt.UserRole),
               due_date=(date.today() + timedelta(days=2)).isoformat())
win.reload()
app.processEvents()
print("改期限后首个待补项期限:", db.list_items(ids[0])[0]["due_date"])

target = os.path.join(tempfile.gettempdir(), "ledger_export_test.xlsx")
n = exporter.export(target, include_done=True)
print("导出条数:", n)

from openpyxl import load_workbook

wb = load_workbook(target)
ws = wb["待补明细"]
print("工作表:", wb.sheetnames)
print("放款时间列:", ws.cell(row=2, column=5).value, "| 主要问题列:", ws.cell(row=2, column=13).value)
print("合并区域:", sorted(str(r) for r in ws.merged_cells.ranges))
print("总行数:", ws.max_row)
print("SMOKE OK")
