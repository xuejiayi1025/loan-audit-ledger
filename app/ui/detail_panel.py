"""右侧详情面板：基本信息 + 待补项清单。"""
from PySide6.QtCore import QDate, QTimer, Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QComboBox, QDateEdit, QDialog, QDialogButtonBox, QFormLayout, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
    QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSplitter, QStackedWidget,
    QVBoxLayout, QWidget,
)

from .. import db, remind
from .widgets import apply_calendar


class ItemDialog(QDialog):
    """新增或编辑一条待补项。"""

    def __init__(self, parent=None, content="", due=""):
        super().__init__(parent)
        self.setWindowTitle("待补材料")
        self.setMinimumWidth(440)
        form = QFormLayout(self)
        self.edit_content = QLineEdit(content)
        self.edit_content.setPlaceholderText("例如：账户监管协议第 2 页空白处未填写完整")
        self.edit_due = apply_calendar(QDateEdit())
        d = remind.parse_date(due) or QDate.currentDate().toPython()
        self.edit_due.setDate(QDate(d.year, d.month, d.day))
        form.addRow("材料要求", self.edit_content)
        form.addRow("补充期限", self.edit_due)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        form.addRow(box)

    def values(self):
        return (
            self.edit_content.text().strip(),
            self.edit_due.date().toString("yyyy-MM-dd"),
        )


class DetailPanel(QWidget):
    changed = Signal()
    openAttachment = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("detail")
        self.loan = None
        self._loading = False
        self._user_moved = False
        self._build()

    def resizeEvent(self, event):
        """用户没手动拖过之前，每次都按比例重排，保证比例准确。"""
        super().resizeEvent(event)
        if not self._user_moved:
            self._apply_split()

    def _apply_split(self):
        h = self.split.height()
        if h <= 150:
            return
        try:
            ratio = float(db.get_setting("detail_split_ratio", ""))
        except Exception:
            ratio = 0.34
        ratio = min(max(ratio, 0.15), 0.80)
        top = max(170, int(h * ratio))
        self.split.setSizes([top, h - top])

    def _on_split_moved(self, *args):
        self._user_moved = True
        self._split_timer.start()

    def _persist_split(self):
        sizes = self.split.sizes()
        total = sum(sizes)
        if total > 0:
            db.set_setting("detail_split_ratio", f"{sizes[0] / total:.4f}")

    # ---------- 构建 ----------
    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.stack = QStackedWidget()
        outer.addWidget(self.stack)

        empty = QWidget()
        el = QVBoxLayout(empty)
        el.setContentsMargins(24, 24, 24, 24)
        self.lbl_empty = QLabel("从左侧列表选择一笔贷款\n或点击右上角「导入审核意见」新建台账")
        self.lbl_empty.setObjectName("emptyHint")
        self.lbl_empty.setAlignment(Qt.AlignCenter)
        el.addStretch(1)
        el.addWidget(self.lbl_empty)
        el.addStretch(1)
        self.stack.addWidget(empty)

        body = QWidget()
        bl = QVBoxLayout(body)
        bl.setContentsMargins(16, 12, 16, 10)
        bl.setSpacing(8)

        self.lbl_title = QLabel("")
        self.lbl_title.setObjectName("detailTitle")
        self.lbl_sub = QLabel("")
        self.lbl_sub.setObjectName("detailSub")
        self.lbl_sub.setWordWrap(True)
        bl.addWidget(self.lbl_title)
        bl.addWidget(self.lbl_sub)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setMinimumHeight(150)
        scroll.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Ignored)
        holder = QWidget()
        inner = QVBoxLayout(holder)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.setSpacing(8)

        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(4)

        self.f_borrower = QLineEdit()
        self.f_amount = QLineEdit()
        self.f_amount.setPlaceholderText("万元")
        self.f_branch1 = QComboBox()
        self.f_branch1.setEditable(True)
        self.f_branch2 = QLineEdit()
        self.f_manager = QLineEdit()
        self.f_reviewer = QLineEdit()
        self.f_review_date = QLineEdit()
        self.f_review_date.setPlaceholderText("yyyy-mm-dd")
        self.f_loan_date = QLineEdit()
        self.f_loan_date.setPlaceholderText("yyyy-mm-dd")
        self.f_due = apply_calendar(QDateEdit())
        self.f_remark = QLineEdit()
        self.f_issue = QPlainTextEdit()
        self.f_issue.setPlaceholderText("汇总用，不生成待补事项")
        self.f_issue.setFixedHeight(38)

        pairs = [
            (0, "借款人", self.f_borrower, "金额（万元）", self.f_amount),
            (1, "一级支行", self.f_branch1, "二级支行", self.f_branch2),
            (2, "客户经理", self.f_manager, "审核人", self.f_reviewer),
            (3, "放款时间", self.f_loan_date, "审核日期", self.f_review_date),
            (4, "默认期限", self.f_due, "备注", self.f_remark),
        ]
        for row, t1, w1, t2, w2 in pairs:
            for col, text, widget in ((0, t1, w1), (2, t2, w2)):
                lab = QLabel(text)
                lab.setObjectName("fieldLabel")
                lab.setFixedWidth(72)
                grid.addWidget(lab, row, col)
                grid.addWidget(widget, row, col + 1)

        lab_issue = QLabel("主要问题")
        lab_issue.setObjectName("fieldLabel")
        lab_issue.setFixedWidth(72)
        grid.addWidget(lab_issue, 5, 0)
        grid.addWidget(self.f_issue, 5, 1, 1, 3)

        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        inner.addLayout(grid)

        scroll.setWidget(holder)

        self.split = QSplitter(Qt.Vertical)
        self.split.setChildrenCollapsible(False)
        self.split.addWidget(scroll)

        list_box = QWidget()
        lb = QVBoxLayout(list_box)
        lb.setContentsMargins(0, 0, 0, 0)
        lb.setSpacing(6)

        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title = QLabel("待补材料清单")
        title.setObjectName("sectionTitle")
        title_row.addWidget(title)
        title_row.addStretch(1)
        self.btn_attach = QPushButton("打开原稿")
        self.btn_attach.setObjectName("ghost")
        self.btn_attach.clicked.connect(self._open_attach)
        title_row.addWidget(self.btn_attach)
        lb.addLayout(title_row)

        self.items = QListWidget()
        self.items.setObjectName("items")
        self.items.setMinimumHeight(120)
        self.items.setWordWrap(True)
        self.items.itemChanged.connect(self._on_item_checked)
        self.items.itemDoubleClicked.connect(self._edit_item)
        self.items.setContextMenuPolicy(Qt.CustomContextMenu)
        self.items.customContextMenuRequested.connect(self._item_menu)
        lb.addWidget(self.items, 1)

        self.split.addWidget(list_box)
        bl.addWidget(self.split, 1)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.btn_add = QPushButton("＋ 添加待补项")
        self.btn_add.setObjectName("ghost")
        self.btn_add.clicked.connect(self._add_item)
        self.btn_due = QPushButton("修改期限")
        self.btn_due.setObjectName("ghost")
        self.btn_due.clicked.connect(self._edit_selected)
        self.btn_del = QPushButton("删除选中")
        self.btn_del.setObjectName("ghost")
        self.btn_del.clicked.connect(self._delete_item)
        bar.addWidget(self.btn_add)
        bar.addWidget(self.btn_due)
        bar.addWidget(self.btn_del)
        bar.addStretch(1)
        bl.addLayout(bar)

        self.stack.addWidget(body)

        self._fields = {
            "borrower": self.f_borrower,
            "amount_wan": self.f_amount,
            "branch_l1": self.f_branch1,
            "branch_l2": self.f_branch2,
            "manager": self.f_manager,
            "reviewer": self.f_reviewer,
            "review_date": self.f_review_date,
            "loan_date": self.f_loan_date,
            "default_due": self.f_due,
            "remark": self.f_remark,
            "main_issue": self.f_issue,
        }

        self._issue_timer = QTimer(self)
        self._issue_timer.setSingleShot(True)
        self._issue_timer.setInterval(500)
        self._issue_timer.timeout.connect(lambda: self._save_field("main_issue"))
        self.f_issue.textChanged.connect(self._issue_timer.start)

        for name, w in self._fields.items():
            if isinstance(w, QLineEdit):
                w.editingFinished.connect(lambda n=name: self._save_field(n))
            elif isinstance(w, QComboBox):
                w.currentIndexChanged.connect(lambda _i, n=name: self._save_field(n))
            elif isinstance(w, QDateEdit):
                w.dateChanged.connect(lambda _d, n=name: self._save_field(n))

        # 拖动分隔条后延迟写入，避免每动一像素就写一次库
        self._split_timer = QTimer(self)
        self._split_timer.setSingleShot(True)
        self._split_timer.setInterval(600)
        self._split_timer.timeout.connect(self._persist_split)
        self.split.splitterMoved.connect(self._on_split_moved)

    # ---------- 数据 ----------
    def load(self, loan_id):
        self._loading = True
        self.loan = None
        try:
            rows = [r for r in db.list_loans() if r["id"] == loan_id]
            if not rows:
                self.loan = None
                self.items.clear()
                self.stack.setCurrentIndex(0)
                return
            loan = rows[0]
            self.loan = loan
            self.stack.setCurrentIndex(1)

            self.lbl_title.setText(loan["borrower"] or "（未填借款人）")
            amount = loan["amount_wan"]
            amount_txt = f"{amount:g} 万元" if amount else "金额未填"
            branch = loan["branch_l1"] or "支行未填"
            lvl, text = remind.level_of(loan["status"], loan["nearest_due"])
            self.lbl_sub.setText(
                f"{branch} · {amount_txt} · 已补 {loan['item_done']}/{loan['item_total']} 项 · {text}"
            )
            self.lbl_sub.setStyleSheet(f"color: {remind.color_of(lvl)};")

            self.f_borrower.setText(loan["borrower"] or "")
            self.f_amount.setText("" if amount is None else f"{amount:g}")
            self.f_branch1.setCurrentText(loan["branch_l1"] or "")
            self.f_branch2.setText(loan["branch_l2"] or "")
            self.f_manager.setText(loan["manager"] or "")
            self.f_reviewer.setText(loan["reviewer"] or "")
            self.f_review_date.setText(loan["review_date"] or "")
            self.f_loan_date.setText(loan["loan_date"] or "")
            self.f_remark.setText(loan["remark"] or "")
            self.f_issue.setPlainText(loan["main_issue"] or "")

            d = remind.parse_date(loan["default_due"]) or QDate.currentDate().toPython()
            self.f_due.setDate(QDate(d.year, d.month, d.day))
            self.btn_attach.setEnabled(bool(loan["attachment"]))

            self.items.blockSignals(True)
            self.items.clear()
            for it in db.list_items(loan_id):
                done = it["status"] == "done"
                lv, txt = remind.level_of("done" if done else "open", it["due_date"])
                due_short = (it["due_date"] or "")[5:] or "无期限"
                item = QListWidgetItem(f"{it['content']}\n{due_short} 到期 · {txt}")
                item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
                item.setCheckState(Qt.Checked if done else Qt.Unchecked)
                item.setData(Qt.UserRole, it["id"])
                item.setData(Qt.UserRole + 1, it["content"])
                item.setData(Qt.UserRole + 2, it["due_date"])
                item.setForeground(QBrush(QColor(remind.color_of(lv))))
                if done:
                    f = item.font()
                    f.setStrikeOut(True)
                    item.setFont(f)
                self.items.addItem(item)
            self.items.blockSignals(False)
        finally:
            self._loading = False

    # ---------- 保存 ----------
    def _save_field(self, name):
        if self._loading or not self.loan:
            return
        w = self._fields[name]
        if name == "default_due":
            value = w.date().toString("yyyy-MM-dd")
        elif name == "amount_wan":
            text = w.text().strip()
            try:
                value = float(text) if text else None
            except ValueError:
                QMessageBox.warning(self, "输入有误", "金额请填写数字，单位为万元。")
                w.setText("" if self.loan["amount_wan"] is None else f"{self.loan['amount_wan']:g}")
                return
        elif name == "main_issue":
            value = w.toPlainText().strip()
        elif name == "branch_l1":
            value = w.currentText().strip()
        else:
            value = w.text().strip()

        if self.loan.get(name) == value:
            return
        db.update_loan(self.loan["id"], **{name: value})
        self.loan[name] = value
        self.changed.emit()

    def _on_item_checked(self, item):
        if self._loading or not self.loan:
            return
        done = item.checkState() == Qt.Checked
        db.update_item(
            item.data(Qt.UserRole),
            status="done" if done else "open",
            done_date=db.today_str() if done else None,
        )
        db.refresh_loan_status(self.loan["id"])
        self.changed.emit()

    def _add_item(self):
        if not self.loan:
            return
        dlg = ItemDialog(self, due=self.loan["default_due"] or "")
        if dlg.exec() == QDialog.Accepted:
            content, due = dlg.values()
            if content:
                db.add_item(self.loan["id"], content, due)
                self.changed.emit()

    def _edit_item(self, item):
        dlg = ItemDialog(self, item.data(Qt.UserRole + 1), item.data(Qt.UserRole + 2) or "")
        if dlg.exec() == QDialog.Accepted:
            content, due = dlg.values()
            if content:
                db.update_item(item.data(Qt.UserRole), content=content, due_date=due)
                self.changed.emit()

    def _edit_selected(self):
        item = self.items.currentItem()
        if not item:
            QMessageBox.information(self, "提示", "请先在清单中选择一项。")
            return
        self._edit_item(item)

    def _delete_item(self):
        item = self.items.currentItem()
        if not item:
            QMessageBox.information(self, "提示", "请先在清单中选择要删除的一项。")
            return
        self._confirm_delete(item)

    def _item_menu(self, pos):
        item = self.items.itemAt(pos)
        if not item:
            return
        menu = QMenu(self)
        act_edit = menu.addAction("编辑内容与期限")
        act_del = menu.addAction("删除此项")
        act = menu.exec(self.items.mapToGlobal(pos))
        if act == act_edit:
            self._edit_item(item)
        elif act == act_del:
            self._confirm_delete(item)

    def _confirm_delete(self, item):
        name = item.data(Qt.UserRole + 1)
        ret = QMessageBox.question(
            self, "删除待补项",
            f"确定删除「{name}」吗？\n\n删除表示这条要求作废或录错了，"
            "与「支行已补齐」（勾选）不是一回事。",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if ret == QMessageBox.Yes:
            db.delete_item(item.data(Qt.UserRole))
            db.refresh_loan_status(self.loan["id"])
            self.changed.emit()

    def _open_attach(self):
        if self.loan and self.loan["attachment"]:
            self.openAttachment.emit(self.loan["attachment"])
