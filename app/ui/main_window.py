"""主窗口：侧边栏分组 + 台账列表 + 详情面板。"""
import os
import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPushButton, QSplitter, QTableView,
    QVBoxLayout, QWidget,
)

from .. import config, db, exporter, parser, remind, template
from ..config import STATUS_TEXT
from .detail_panel import DetailPanel
from .import_dialog import ImportDialog

COLUMNS = ["借款人", "一级支行", "金额(万)", "放款时间", "进度", "最近期限", "剩余天数", "状态"]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{config.APP_NAME} {config.APP_VERSION}")
        icon = config.resource_path("assets", "icon.ico")
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.resize(1280, 800)
        self.setMinimumSize(1024, 680)
        self.all_loans = []
        self.filter_key = "all"
        self.filter_value = None
        self.search_text = ""
        self._ui_ready = False
        self._build()
        self._restore_geometry()
        self.reload()

    # ---------------- 窗口状态记忆 ----------------
    def _restore_geometry(self):
        geo = db.get_setting("win_geometry", "")
        if geo:
            try:
                self.restoreGeometry(QByteArray.fromBase64(geo.encode()))
            except Exception:
                pass

    def showEvent(self, event):
        super().showEvent(event)
        if self._ui_ready:
            return
        self._ui_ready = True
        raw = db.get_setting("main_split_ratio", "")
        if not raw:
            return
        try:
            parts = [float(x) for x in raw.split(",")]
        except ValueError:
            return
        if len(parts) != 3 or sum(parts) <= 0:
            return
        width = self.splitter.width()
        self.splitter.setSizes([max(120, int(width * p / sum(parts))) for p in parts])

    def closeEvent(self, event):
        try:
            db.set_setting("win_geometry", bytes(self.saveGeometry().toBase64()).decode())
            sizes = self.splitter.sizes()
            total = sum(sizes)
            if total > 0:
                db.set_setting(
                    "main_split_ratio", ",".join(f"{s / total:.4f}" for s in sizes)
                )
        except Exception:
            pass
        super().closeEvent(event)

    # ---------------- 界面 ----------------
    def _build(self):
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # 工具栏
        bar = QWidget()
        bar.setObjectName("toolbar")
        hb = QHBoxLayout(bar)
        hb.setContentsMargins(16, 10, 16, 10)
        hb.setSpacing(10)
        title = QLabel(config.APP_NAME)
        title.setObjectName("appTitle")
        hb.addWidget(title)
        meta = QLabel(f"制作人：{config.APP_AUTHOR}　版本 {config.APP_VERSION}")
        meta.setObjectName("appMeta")
        hb.addWidget(meta)
        hb.addStretch(1)

        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("搜索借款人 / 支行 / 材料要求")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._on_search)
        hb.addWidget(self.search)

        self.btn_import = QPushButton("导入审核意见")
        self.btn_import.setObjectName("primary")
        self.btn_import.clicked.connect(self.import_xlsx)
        hb.addWidget(self.btn_import)

        self.btn_template = QPushButton("导出模板")
        self.btn_template.setObjectName("ghost")
        self.btn_template.clicked.connect(self.export_template)
        hb.addWidget(self.btn_template)

        self.btn_export = QPushButton("导出 Excel")
        self.btn_export.setObjectName("ghost")
        self.btn_export.clicked.connect(self.export_excel)
        hb.addWidget(self.btn_export)

        layout.addWidget(bar)

        # 汇总横幅
        self.banner = QLabel("")
        self.banner.setObjectName("banner")
        layout.addWidget(self.banner)

        # 主体三栏
        splitter = QSplitter(Qt.Horizontal)
        self.sidebar = QListWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(200)
        self.sidebar.currentItemChanged.connect(self._on_group)
        splitter.addWidget(self.sidebar)

        self.model = QStandardItemModel(0, len(COLUMNS), self)
        self.model.setHorizontalHeaderLabels(COLUMNS)
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(34)
        self.table.setSortingEnabled(True)
        self.table.setShowGrid(False)
        self.model.setSortRole(Qt.UserRole + 1)
        self.table.sortByColumn(6, Qt.AscendingOrder)
        hh = self.table.horizontalHeader()
        hh.setStretchLastSection(False)
        for i, w in enumerate([78, 70, 62, 92, 44, 86, 96, 76]):
            self.table.setColumnWidth(i, w)
        hh.setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.selectionModel().currentRowChanged.connect(self._on_row)
        self.table.setContextMenuPolicy(Qt.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._table_menu)
        splitter.addWidget(self.table)

        self.detail = DetailPanel()
        self.detail.setMinimumWidth(430)
        self.detail.changed.connect(self.reload)
        self.detail.openAttachment.connect(self._open_file)
        splitter.addWidget(self.detail)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([190, 660, 430])
        self.splitter = splitter
        layout.addWidget(splitter, 1)

    # ---------------- 数据 ----------------
    def reload(self):
        current = self._current_loan_id()
        self.all_loans = db.list_loans()
        for loan in self.all_loans:
            loan["level"], loan["level_text"] = remind.level_of(
                loan["status"], loan["nearest_due"]
            )
        self._refresh_sidebar()
        self._rebuild_table()
        self._refresh_banner()
        if current:
            self.select_loan(current)

    def _refresh_banner(self):
        pending = [l for l in self.all_loans if l["status"] == "open"]
        overdue = [l for l in pending if (d := remind.days_left(l["nearest_due"])) is not None and d < 0]
        soon = [l for l in pending if (d := remind.days_left(l["nearest_due"])) is not None
                and 0 <= d <= config.REMIND_BLUE]
        pending_items = sum(l["item_total"] - l["item_done"] for l in pending)
        self.banner.setText(
            f"待补材料 {len(pending)} 笔 · "
            f"五天内到期 {len(soon)} 笔 · 已逾期 {len(overdue)} 笔 · 待补事项合计 {pending_items} 项"
        )
        self.banner.setProperty("urgent", "true" if overdue else "false")
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)

    def _refresh_sidebar(self):
        groups = [
            ("all", "全部贷款"),
            ("open", "待补材料"),
            ("d5", "5 天内到期"),
            ("d3", "3 天内到期"),
            ("urgent", "1 天内及逾期"),
            ("done", "已补齐"),
        ]

        def count(key):
            return len([l for l in self.all_loans if self._match_group(l, key, None)])

        self.sidebar.blockSignals(True)
        self.sidebar.clear()
        for key, name in groups:
            item = QListWidgetItem(f"{name}    {count(key)}")
            item.setData(Qt.UserRole, (key, None))
            self.sidebar.addItem(item)
        branches = db.branches()
        if branches:
            sep = QListWidgetItem("按支行")
            sep.setFlags(Qt.NoItemFlags)
            sep.setForeground(QBrush(QColor("#86868B")))
            self.sidebar.addItem(sep)
            for b in branches:
                n = len([l for l in self.all_loans if l["branch_l1"] == b])
                item = QListWidgetItem(f"{b}    {n}")
                item.setData(Qt.UserRole, ("branch", b))
                self.sidebar.addItem(item)
        self.sidebar.blockSignals(False)

        target = 0
        for i in range(self.sidebar.count()):
            data = self.sidebar.item(i).data(Qt.UserRole)
            if data and data[0] == self.filter_key and data[1] == self.filter_value:
                target = i
                break
        self.sidebar.setCurrentRow(target)

    def _match_group(self, loan, key, value):
        d = remind.days_left(loan["nearest_due"])
        if key == "all":
            return True
        if key == "open":
            return loan["status"] == "open"
        if key == "done":
            return loan["status"] == "done"
        if key == "d5":
            return loan["status"] == "open" and d is not None and 0 <= d <= config.REMIND_BLUE
        if key == "d3":
            return loan["status"] == "open" and d is not None and 0 <= d <= config.REMIND_ORANGE
        if key == "urgent":
            return loan["status"] == "open" and d is not None and d <= config.REMIND_RED
        if key == "branch":
            return (loan["branch_l1"] or "") == (value or "")
        return True

    def _filtered(self):
        out = []
        kw = self.search_text.strip().lower()
        for loan in self.all_loans:
            if not self._match_group(loan, self.filter_key, self.filter_value):
                continue
            if kw:
                hay = " ".join(
                    str(loan.get(k) or "")
                    for k in ("borrower", "branch_l1", "branch_l2", "manager", "reviewer", "remark")
                ).lower()
                if kw not in hay:
                    extra = " ".join(i["content"] for i in db.list_items(loan["id"])).lower()
                    if kw not in extra:
                        continue
            out.append(loan)
        return out

    def _cell(self, text, sortval=None):
        item = QStandardItem(text)
        item.setData(text if sortval is None else sortval, Qt.UserRole + 1)
        return item

    def _rebuild_table(self):
        hh = self.table.horizontalHeader()
        sort_col = hh.sortIndicatorSection()
        sort_order = hh.sortIndicatorOrder()

        self.table.setSortingEnabled(False)
        self.model.removeRows(0, self.model.rowCount())
        for loan in self._filtered():
            total, done = loan["item_total"], loan["item_done"]
            d = remind.days_left(loan["nearest_due"])
            finished = loan["status"] == "done" or d is None
            remain_val = 99999 if finished else d
            remain_text = "—" if finished else str(d)
            ratio = (done / total) if total else -1.0
            amount = loan["amount_wan"]

            row = [
                self._cell(loan["borrower"] or "（未填）"),
                self._cell(loan["branch_l1"] or "—"),
                self._cell("" if amount is None else f"{amount:g}",
                           -1 if amount is None else amount),
                self._cell(loan["loan_date"] or "—", loan["loan_date"] or "0000-00-00"),
                self._cell(f"{done}/{total}" if total else "—", ratio),
                self._cell(loan["nearest_due"] or "—", loan["nearest_due"] or "9999-99-99"),
                self._cell(remain_text, remain_val),
            ]

            status = self._cell(STATUS_TEXT.get(loan["status"], "待补材料"))
            row.append(status)

            color = QColor(remind.color_of(loan["level"]))
            row[6].setForeground(QBrush(color))
            status.setForeground(QBrush(color))
            if loan["level"] in ("red", "overdue"):
                f = status.font()
                f.setBold(True)
                status.setFont(f)
            row[0].setData(loan["id"], Qt.UserRole)

            for it in row:
                it.setTextAlignment(Qt.AlignVCenter | Qt.AlignLeft)
            for c in (3, 4, 5, 6):
                row[c].setTextAlignment(Qt.AlignVCenter | Qt.AlignCenter)
            self.model.appendRow(row)
        self.table.setSortingEnabled(True)
        if sort_col >= 0:
            self.table.sortByColumn(sort_col, sort_order)

        if self.model.rowCount() == 0:
            self.detail.load(None)

    # ---------------- 交互 ----------------
    def _current_loan_id(self):
        idx = self.table.currentIndex()
        if not idx.isValid():
            return None
        item = self.model.item(idx.row(), 0)
        return item.data(Qt.UserRole) if item else None

    def select_loan(self, loan_id):
        for r in range(self.model.rowCount()):
            item = self.model.item(r, 0)
            if item and item.data(Qt.UserRole) == loan_id:
                self.table.selectRow(r)
                return

    def _on_row(self, current, _previous):
        if not current.isValid():
            return
        item = self.model.item(current.row(), 0)
        if item:
            self.detail.load(item.data(Qt.UserRole))

    def _table_menu(self, pos):
        idx = self.table.indexAt(pos)
        if not idx.isValid():
            return
        self.table.selectRow(idx.row())
        loan_id = self.model.item(idx.row(), 0).data(Qt.UserRole)
        loan = next((l for l in self.all_loans if l["id"] == loan_id), None)
        if not loan:
            return
        menu = QMenu(self)
        act_del = menu.addAction("删除这一笔贷款")
        act = menu.exec(self.table.viewport().mapToGlobal(pos))
        if act == act_del:
            ret = QMessageBox.question(
                self, "删除整笔贷款",
                f"确定删除「{loan['borrower']}」及其全部待补项吗？此操作不可恢复。",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if ret == QMessageBox.Yes:
                db.delete_loan(loan_id)
                self.reload()

    def _on_group(self, current, _previous):
        if not current:
            return
        data = current.data(Qt.UserRole)
        if not data:
            return
        self.filter_key, self.filter_value = data
        self._rebuild_table()

    def _on_search(self, text):
        self.search_text = text
        self._rebuild_table()

    # ---------------- 动作 ----------------
    def import_xlsx(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择放款审核意见表", str(Path.home() / "Desktop"),
            "Excel 工作簿 (*.xlsx *.xlsm)"
        )
        if not path:
            return
        try:
            due_days = db.due_days()
        except Exception as exc:
            QMessageBox.critical(
                self, "数据库异常",
                f"读取台账配置失败，数据库可能已损坏。\n\n{exc}\n\n"
                f"库文件：{config.DB_PATH}\n"
                "处理办法：关闭程序，删除 data 文件夹后重新打开程序（先备份要保留的数据）。",
            )
            return
        try:
            parsed = parser.parse_xlsx(path, due_days)
        except Exception as exc:
            QMessageBox.critical(self, "无法读取这个文件", f"{exc}")
            return
        if not parsed["loans"]:
            QMessageBox.warning(self, "没有数据", "\n".join(parsed["warnings"]) or "表里没有可导入的行。")
            return

        dlg = ImportDialog(parsed, path, db.due_days(), self)
        if dlg.exec() != QDialog.Accepted:
            return
        rows = dlg.results()
        if not rows:
            return

        dups = [r for r in rows if db.find_duplicate(r["borrower"], r["amount_wan"], "") is not None]
        if dups:
            names = "、".join(r["borrower"] for r in dups[:5])
            ret = QMessageBox.question(
                self, "疑似重复",
                f"这些客户名和金额在台账里已存在：{names}。\n仍然导入吗？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if ret != QMessageBox.Yes:
                return

        attachment = self._store_source(path)
        first_id = None
        for row in rows:
            loan_id = db.add_loan({**row, "attachment": attachment}, row["items"])
            first_id = first_id or loan_id

        self.filter_key, self.filter_value = "all", None
        self.reload()
        if first_id:
            self.select_loan(first_id)
        QMessageBox.information(self, "导入完成", f"已导入 {len(rows)} 笔贷款。")

    def _store_source(self, path: str) -> str:
        """把源表复制一份存档，便于日后「打开原稿」对照。"""
        try:
            config.ATTACH_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            target = config.ATTACH_DIR / f"{stamp}_{Path(path).name}"
            shutil.copy2(path, target)
            return str(target)
        except OSError:
            return ""

    def export_template(self):
        default = Path.home() / "Desktop" / "放款审核意见_模板.xlsx"
        path, _ = QFileDialog.getSaveFileName(
            self, "导出空白模板", str(default), "Excel 工作簿 (*.xlsx)"
        )
        if not path:
            return
        if not path.lower().endswith(".xlsx"):
            path += ".xlsx"
        try:
            template.build_template(path)
        except Exception as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        QMessageBox.information(self, "已导出", f"空白模板已生成：\n{path}")

    def export_excel(self):
        default = Path.home() / "Desktop" / exporter.default_filename()
        path, _ = QFileDialog.getSaveFileName(
            self, "导出台账", str(default), "Excel 工作簿 (*.xlsx)"
        )
        if not path:
            return
        try:
            rows = exporter.export(path, include_done=False)
        except Exception as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        if rows == 0:
            QMessageBox.information(self, "导出完成", "当前没有待补材料，已生成空台账。")
        else:
            QMessageBox.information(self, "导出完成", f"已导出 {rows} 条待补记录。\n{path}")

    def _open_file(self, path):
        if path and os.path.exists(path):
            os.startfile(path)  # noqa: S606
        else:
            QMessageBox.information(self, "文件不存在", "原稿副本已丢失，请重新导入。")
