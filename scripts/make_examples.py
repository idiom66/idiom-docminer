"""生成 examples/ 下的演示文档（不会修改其它文件）。

运行：.venv\\Scripts\\python.exe scripts\\make_examples.py
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
EXAMPLES.mkdir(exist_ok=True)


def make_docx() -> None:
    from docx import Document

    document = Document()
    document.add_heading("人工智能导论：期中复习笔记", level=0)
    document.add_heading("一、人工智能的基本概念", level=1)
    document.add_paragraph("人工智能研究如何让机器完成通常需要人类智能才能完成的任务，例如感知、推理、学习和决策。")
    document.add_heading("1.1 搜索与问题求解", level=2)
    document.add_paragraph("搜索算法把问题看成从初始状态到目标状态的一条路径。经典方法包括广度优先、深度优先和 A* 搜索。")
    document.add_paragraph("状态：描述当前的局面", style="List Bullet")
    document.add_paragraph("动作：从一个状态转移到另一个状态", style="List Bullet")
    document.add_paragraph("目标测试：判断是否已经到达目标", style="List Bullet")
    document.add_paragraph("问题形式化", style="List Number")
    document.add_paragraph("选择合适的搜索策略", style="List Number")
    document.add_paragraph("记录路径并回溯答案", style="List Number")
    table = document.add_table(rows=3, cols=3)
    for r, row in enumerate((
        ("搜索方法", "特点", "典型场景"),
        ("广度优先搜索", "逐层扩展，能找到最短步数解", "状态空间较小"),
        ("深度优先搜索", "一条路走到底再回溯", "内存受限"),
    )):
        for c, value in enumerate(row):
            table.cell(r, c).text = value
    document.add_heading("1.2 机器学习", level=2)
    document.add_paragraph("机器学习让程序从数据中总结规律。根据是否有标签，可以分为监督学习、无监督学习和强化学习。")
    document.add_paragraph("训练集用于拟合模型，验证集用于调参，测试集只用于最后评估泛化能力。", style="List Bullet")
    document.add_heading("二、复习建议", level=1)
    document.add_paragraph("先把基本概念讲清楚，再配合例题练习。复习时重点比较不同搜索策略的时间、空间和适用条件。")
    document.save(EXAMPLES / "ai_notes.docx")


def make_txt() -> None:
    (EXAMPLES / "reading_notes.txt").write_text(
        "读书摘录\n\n"
        "好的工具应该让人专注于真正重要的事情，而不是花时间学习复杂的操作。\n\n"
        "把大任务拆成小步骤，每一步都留下可以检查的结果，这样更容易发现问题。\n",
        encoding="utf-8",
    )


def make_markdown() -> None:
    (EXAMPLES / "rag_learning.md").write_text(
        "# RAG 学习笔记\n\n"
        "检索增强生成（RAG）先从资料库中找出相关片段，再交给大模型回答，可以减少凭空编造。\n\n"
        "## 基本流程\n\n"
        "- 文档解析与文本切分\n"
        "- 生成向量并建立索引\n"
        "- 根据问题检索、重排上下文\n"
        "- 把上下文和问题一起交给大模型\n\n"
        "## 分块示例\n\n"
        "> 分块要尽量保留完整段落和标题信息，并记录来源与页码。\n\n"
        "```python\nchunks = [chunk for chunk in chunks if chunk['text'].strip()]\n```\n",
        encoding="utf-8",
    )


def make_pdf() -> None:
    from reportlab.pdfgen import canvas

    path = EXAMPLES / "demo_report.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(72, 760, "A Short Field Report on Local Tools")
    pdf.setFont("Helvetica", 12)
    y = 720
    paragraphs = [
        [
            "Local-first tools keep working without a network connection.",
            "A small utility can still save time every day.",
        ],
        [
            "Clear input and output formats make a tool easier to compose.",
            "Good error messages are part of the user experience.",
        ],
    ]
    for page_index, page_paragraphs in enumerate(paragraphs, start=1):
        if page_index > 1:
            pdf.showPage()
            pdf.setFont("Helvetica", 12)
            y = 760
        for paragraph in page_paragraphs:
            pdf.drawString(72, y, paragraph)
            y -= 60
        pdf.setFont("Helvetica", 9)
        pdf.drawString(72, 40, f"Demo report - page {page_index} of 2")
        pdf.setFont("Helvetica", 12)
    pdf.save()


def main() -> None:
    make_docx()
    make_txt()
    make_markdown()
    make_pdf()
    for path in sorted(EXAMPLES.iterdir()):
        if path.is_file():
            print(f"{path.name}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
