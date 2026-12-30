from __future__ import annotations

from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture
def docx_sample(tmp_path) -> Path:
    from docx import Document

    document = Document()
    document.add_heading("人工智能导论：第一章", level=1)
    document.add_heading("一、基本概念", level=2)
    document.add_paragraph("人工智能是研究如何让机器表现出智能行为的学科。这门课关注搜索、推理与学习。")
    document.add_paragraph("搜索方法", style="List Bullet")
    document.add_paragraph("知识表示", style="List Bullet")
    document.add_paragraph("第一步：理解问题", style="List Number")
    table = document.add_table(rows=3, cols=2)
    for r, row in enumerate((("术语", "含义"), ("机器学习", "从数据中学习规律"), ("深度学习", "使用多层神经网络"))):
        for c, value in enumerate(row):
            table.cell(r, c).text = value
    document.add_heading("二、本章小结", level=2)
    document.add_paragraph("理解基本概念，并能够区分搜索与学习。请结合示例复习。")
    path = tmp_path / "demo.docx"
    document.save(str(path))
    return path


@pytest.fixture
def pdf_sample(tmp_path) -> Path:
    from reportlab.pdfgen import canvas

    path = tmp_path / "demo.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.setFont("Helvetica", 12)
    pages = []
    pages.append(["Alpha beta gamma delta.", "Second line of the first paragraph."])
    pages.append(["Second page epsilon zeta.", "Another line on page two."])
    for lines in pages:
        y = 780
        for line in lines:
            pdf.drawString(72, y, line)
            y -= 18
        pdf.showPage()
    pdf.save()
    return path


@pytest.fixture
def md_sample(tmp_path) -> Path:
    path = tmp_path / "notes.md"
    path.write_text(
        "# 大模型应用开发笔记\n\n"
        "第一章讲的是 **检索增强生成**，也就是 RAG。\n\n"
        "## 第一章 基本流程\n\n"
        "- 切分文档\n"
        "- 生成向量\n"
        "- 检索上下文\n\n"
        "1. 先理解问题\n"
        "2. 再设计方案\n\n"
        "| 步骤 | 目的 |\n| --- | --- |\n| 切分 | 控制上下文长度 |\n| 检索 | 找到相关片段 |\n\n"
        "> 好的分块应该尽量保留完整的语义。\n\n"
        "```python\nprint('hello docminer')\n```\n",
        encoding="utf-8",
    )
    return path
