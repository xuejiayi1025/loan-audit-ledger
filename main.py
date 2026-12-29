import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from app import config, db
from app.ui.main_window import MainWindow


def _fatal(message: str):
    box = QMessageBox()
    box.setIcon(QMessageBox.Critical)
    box.setWindowTitle("数据库无法初始化")
    box.setText("台账数据库打不开，程序无法启动。")
    box.setInformativeText(
        f"数据目录：{config.DATA_DIR}\n\n{message}\n\n"
        "处理办法：关闭程序，把上面这个 data 文件夹整个删掉，再重新打开程序，"
        "会重建一套空台账。\n若 data 里有要保留的数据，请先备份再删。"
    )
    box.exec()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)

    icon = config.resource_path("assets", "icon.ico")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))

    qss = config.resource_path("assets", "style.qss")
    if qss.exists():
        app.setStyleSheet(qss.read_text(encoding="utf-8"))

    try:
        db.init_db()
    except Exception as exc:
        _fatal(str(exc))
        return

    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
