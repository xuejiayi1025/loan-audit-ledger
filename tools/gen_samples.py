"""按现有底稿样式批量生成测试用 docx。"""
from pathlib import Path

from docx import Document
from docx.shared import Pt

DESKTOP = Path.home() / "Desktop" / "测试底稿"

SAMPLES = [
    {
        "file": "底稿01_张建国.docx",
        "borrower": "张建国",
        "amount": "1200 万",
        "reviewer": "江丽丽",
        "date": "2026 年 11 月 03 日",
        "items": [
            "账户监管协议第 2 页空白处未填写完整；",
            "抵押合同尾页需补上个人身份证及单位统一信用代码；",
            "张建国、李秀兰关系证明。",
        ],
    },
    {
        "file": "底稿02_刘美华.docx",
        "borrower": "刘美华",
        "amount": "850 万元",
        "reviewer": "周敏",
        "date": "2026 年 11 月 05 日",
        "items": [
            "保证人收入证明未提供近六个月银行流水；",
            "房产他项权证复印件不清晰，需重新提供；",
            "借款用途说明缺少用款计划表；",
            "面签照片缺失，需补充双人面签影像。",
        ],
    },
    {
        "file": "底稿03_陈志强.docx",
        "borrower": "陈志强",
        "amount": "5600 万",
        "reviewer": "江丽丽",
        "date": "2026 年 11 月 08 日",
        "items": [
            "授信批复中要求的自有资金比例证明未附；",
            "项目环评批复文件过期，需提供延期证明；",
            "抵押物评估报告出具时间超过一年，需重新评估；",
            "股东会决议缺少全体股东签字；",
            "工程进度影像资料未提供；",
            "还款来源说明过于笼统，需补充现金流测算表。",
        ],
    },
    {
        "file": "底稿04_王晓东.docx",
        "borrower": "王晓东",
        "amount": "3,200,000 元",
        "reviewer": "李强",
        "date": "2026.11.10",
        "items": [
            "身份证复印件模糊，需重新复印并加盖支行校对章；",
            "征信查询授权书未签字。",
        ],
    },
    {
        "file": "底稿05_李国栋.docx",
        "borrower": "李国栋",
        "amount": None,
        "reviewer": "周敏",
        "date": "2026 年 11 月 11 日",
        "items": [
            "担保人经营场所租赁合同剩余期限不足一年，需补充续租意向书；",
            "近三个月电费缴纳凭证缺失，无法佐证生产经营正常；",
            "原贷款结清证明未提供。",
        ],
    },
]


def build(sample: dict) -> Path:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "宋体"
    style.font.size = Pt(12)
    style.element.rPr.rFonts.set(
        "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}eastAsia", "宋体"
    )

    paras = ["放款审核工作底稿", f"借款人：{sample['borrower']}"]
    if sample["amount"]:
        paras.append(f"金额：{sample['amount']}")
    paras.append("审核意见如下，请落实：")
    for i, item in enumerate(sample["items"], 1):
        paras.append(f"{i}. {item}")
    paras.append(f"审核人：{sample['reviewer']}")
    paras.append(sample["date"])

    for text in paras:
        p = doc.add_paragraph(text)
        p.paragraph_format.space_after = Pt(6)
        for run in p.runs:
            run.font.name = "宋体"
            run.font.size = Pt(12)

    target = DESKTOP / sample["file"]
    doc.save(target)
    return target


if __name__ == "__main__":
    DESKTOP.mkdir(parents=True, exist_ok=True)
    for s in SAMPLES:
        print("生成:", build(s))
