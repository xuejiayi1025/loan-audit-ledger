"""批量导入确认页：一个 xlsx 可能有多笔，逐笔核对后再入库。"""
from datetime import date, timedelta

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QDateEdit, QDialog, QHBoxLayout, QHeaderView,
    QLabel, QListWidget, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget,
)

from .widgets import apply_calendar

COLS = ["导入", "一级支行", "二级支行", "客户名称", "额度(万元)", "放款时间", "条数", "提示"]
C_NOTE = 7
WIDTHS = [52, 110, 110, 130, 95, 100, 50]


def _check_cell(checked: bool) -> QWidget:
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setAlignment(Qt.AlignCenter)
    chk = QCheckBox()
    chk.setChecked(checked)
    lay.addWidget(chk)
    box.chk = chk
    return box


class ImportDialog(QDialog):
    def __init__(self, parsed: dict, src_path: str, due_days: int = 5, parent=None):
        super().__init__(parent)
        self.parsed = parsed
        self.src_path = src_path
        self.setWindowTitle("确认导入审核意见")
        self.resize(980, 650)
        self._build(due_days)

    def _build(self, due_days):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(10)

        title = QLabel("确认识别结果")
        title.setObjectName("dialogTitle")
        root.addWidget(title)

        name = self.src_path.replace("\\", "/").split("/")[-1]
        loans = self.parsed["loans"]
        summary = QLabel(
            f"{name}　识别到 {len(loans)} 笔贷款、{self.parsed['total_items']} 条待补材料"
        )
        summary.setObjectName("detailSub")
        root.addWidget(summary)

        warnings = self.parsed.get("warnings") or []
        if warnings:
            shown = "；".join(warnings[:3])
            more = f"　等 {len(warnings)} 处" if len(warnings) > 3 else ""
            warn = QLabel(f"⚠ {shown}{more}")
            warn.setWordWrap(True)
            warn.setStyleSheet("color:#FF9500;")
            root.addWidget(warn)

        self.table = QTableWidget(len(loans), len(COLS))
        self.table.setHorizontalHeaderLabels(COLS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        hh = self.table.horizontalHeader()
        for i, w in enumerate(WIDTHS):
            self.table.setColumnWidth(i, w)
        hh.setSectionResizeMode(C_NOTE, QHeaderView.Stretch)

        self._checks = []
        for r, loan in enumerate(loans):
            cell = _check_cell(not loan["skip"])
            self.table.setCellWidget(r, 0, cell)
            self._checks.append(cell.chk)

            for c, key in ((1, "branch_l1"), (2, "branch_l2"), (3, "borrower")):
                self.table.setItem(r, c, QTableWidgetItem(loan[key] or ""))
            amount = loan["amount_wan"]
            self.table.setItem(r, 4, QTableWidgetItem("" if amount is None else f"{amount:g}"))
            self.table.setItem(r, 5, QTableWidgetItem(loan.get("loan_date") or ""))

            n = QTableWidgetItem(str(len(loan["items"])))
            n.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            n.setTextAlignment(Qt.AlignCenter)
            self.table.setItem(r, 6, n)

            note = QTableWidgetItem(loan["note"] or "")
            note.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            if loan["note"]:
                note.setForeground(Qt.red)
            self.table.setItem(r, C_NOTE, note)

        self.table.itemSelectionChanged.connect(self._show_items)
        root.addWidget(self.table, 1)

        preview_title = QLabel("选中行的待补材料（程序拆分结果，确认无误再导入）")
        preview_title.setObjectName("sectionTitle")
        root.addWidget(preview_title)
        self.preview = QListWidget()
        self.preview.setObjectName("items")
        self.preview.setMaximumHeight(120)
        root.addWidget(self.preview)

        bottom = QHBoxLayout()
        bottom.addWidget(QLabel("整批补充期限"))
        self.f_due = apply_calendar(QDateEdit())
        d = date.today() + timedelta(days=due_days)
        self.f_due.setDate(QDate(d.year, d.month, d.day))
        self.f_due.dateChanged.connect(self._apply_due)
        bottom.addWidget(self.f_due)
        tip = QLabel("导入后仍可逐笔改")
        tip.setObjectName("detailSub")
        bottom.addWidget(tip)
        bottom.addStretch(1)
        btn_cancel = QPushButton("取消")
        btn_cancel.setObjectName("ghost")
        btn_cancel.clicked.connect(self.reject)
        self.btn_ok = QPushButton("确认导入")
        self.btn_ok.setObjectName("primary")
        self.btn_ok.clicked.connect(self._accept)
        bottom.addWidget(btn_cancel)
        bottom.addWidget(self.btn_ok)
        root.addLayout(bottom)

        if loans:
            self.table.selectRow(0)

    # ---------- 交互 ----------
    def _show_items(self):
        self.preview.clear()
        r = self.table.currentRow()
        if r < 0:
            return
        items = self.parsed["loans"][r]["items"]
        for it in items:
            self.preview.addItem(it["content"])
        if not items:
            self.preview.addItem("（这一行没有拆出待补材料）")

    def _apply_due(self, _d=None):
        due = self.f_due.date().toString("yyyy-MM-dd")
        for loan in self.parsed["loans"]:
            loan["default_due"] = due
            for it in loan["items"]:
                it["due_date"] = due

    def _accept(self):
        picked = 0
        for r in range(len(self.parsed["loans"])):
            if not self._checks[r].isChecked():
                continue
            if not (self.table.item(r, 3).text() or "").strip():
                QMessageBox.warning(self, "缺少客户名称", f"第 {r + 1} 行没有客户名称，不能导入。")
                self.table.selectRow(r)
                return
            picked += 1
        if not picked:
            QMessageBox.information(self, "没有选中", "至少勾选一笔再导入。")
            return
        self.accept()

    # ---------- 结果 ----------
    def results(self) -> list[dict]:
        self._apply_due()
        out = []
        for r, loan in enumerate(self.parsed["loans"]):
            if not self._checks[r].isChecked():
                continue
            amount_txt = (self.table.item(r, 4).text() or "").strip()
            try:
                amount = float(amount_txt) if amount_txt else None
            except ValueError:
                amount = loan["amount_wan"]
            out.append({
                "branch_l1": (self.table.item(r, 1).text() or "").strip(),
                "branch_l2": (self.table.item(r, 2).text() or "").strip(),
                "borrower": (self.table.item(r, 3).text() or "").strip(),
                "amount_wan": amount,
                "loan_date": (self.table.item(r, 5).text() or "").strip(),
                "main_issue": loan.get("main_issue", ""),
                "default_due": loan["default_due"],
                "items": loan["items"],
            })
        return out
