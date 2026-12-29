# 放款材料审核台账

银行放款审核岗用的单机桌面台账。导入按统一模板填写的「放款审核意见」Excel，把散在各笔底稿里的待补材料汇成一张可查询、可提醒、可导出 Excel 的台账。

- 版本：v0.2
- 制作人：AlphaX
- 技术栈：Python 3.13 + PySide6（Qt） + SQLite + openpyxl
- 运行方式：Windows 单机绿色免安装，PyInstaller 打包为单文件 exe

## 功能

- 导入 xlsx 审核意见模板，按表头名匹配列、按「一级支行有值即新起一笔」分组，兼容一个单元格内 `1. 2. 3.` / `①` / `一、` 的旧写法
- 批量确认页：逐笔核对支行、客户、金额、放款时间、拆分出的待补材料，可勾选跳过问题行
- 左侧按状态与期限分组，中间列表按剩余天数升序（逾期在前、已补齐沉底），支持搜索与筛选
- 右侧详情：基本信息两列录入，待补材料清单逐项勾销、单独改期限、增删
- 四色到期提醒：>5 天灰、≤5 天蓝、≤3 天橙、≤1 天红、逾期深红、已补齐绿
- 导出 Excel：待补明细（同一笔贷款的公共字段纵向合并）+ 支行汇总
- 导出空白导入模板（带填写说明、批注、支行下拉、额度数字校验）
- 窗口大小、左右及上下分栏比例自动记忆

## 目录结构

```
main.py                 程序入口
app/
  config.py             配置、路径、颜色与状态常量
  db.py                 SQLite 读写与备份
  parser.py             xlsx 模板解析
  template.py           空白模板生成
  remind.py             到期天数与提醒级别
  exporter.py           Excel 台账导出
  ui/
    main_window.py      主窗口
    detail_panel.py     右侧详情面板
    import_dialog.py    批量导入确认页
    widgets.py          共用控件
assets/
  style.qss             界面样式
  icon.ico              应用图标
tools/                  示例数据生成脚本
smoke_test.py           离屏全链路自检
放款材料审核台账.spec     PyInstaller 打包配置
```

## 本地运行

```bash
pip install PySide6 openpyxl
python main.py
```

数据库自动建在**程序所在目录的 `data` 子目录**下（`ledger.db`、原稿副本 `attachments`、备份 `backup`）。移动程序时请把 exe 与 `data` 一起搬。

## 打包

```bash
pip install PyInstaller
pyinstaller --noconfirm --windowed --onefile --name "放款材料审核台账" \
  --icon "assets/icon.ico" \
  --add-data "assets/style.qss;assets" \
  --add-data "assets/icon.ico;assets" main.py
```

## 自检

```bash
python smoke_test.py
```

> 说明：仓库不含 `data` 目录（运行时数据不入库），也不含打包产物 `dist/`、`build/`。
