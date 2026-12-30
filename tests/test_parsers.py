from __future__ import annotations

from pathlib import Path

import pytest
from pypdf import PdfWriter

from idiom_docminer.models import DocumentError
from idiom_docminer.parsers import SUPPORTED_EXTENSIONS, parse_document, smart_join


def test_supported_extensions():
    assert set(SUPPORTED_EXTENSIONS) == {".txt", ".md", ".markdown", ".docx", ".pdf"}
    assert SUPPORTED_EXTENSIONS[".md"] == "markdown"
    assert SUPPORTED_EXTENSIONS[".docx"] == "docx"


def test_smart_join():
    assert smart_join(["第一行", "第二行"]) == "第一行第二行"
    assert smart_join(["hello", "world"]) == "hello world"
    assert smart_join(["人工智能", "AI"]) == "人工智能AI"
    assert smart_join(["exam-", "ple"]) == "example"
    assert smart_join(["  hello   world  ", "", "next"]) == "hello world next"


def test_txt_utf8_and_blank_line_paragraphs(tmp_path):
    path = tmp_path / "note.txt"
    path.write_text("第一段第一行\n第一段第二行\n\n\n第二段只有一行。\n", encoding="utf-8-sig")
    doc = parse_document(path)
    assert doc.source_format == "txt"
    assert doc.title == "note"
    assert [b.kind for b in doc.blocks] == ["paragraph", "paragraph"]
    assert doc.blocks[0].text == "第一段第一行第一段第二行"
    assert doc.blocks[1].text == "第二段只有一行。"
    assert doc.pages is None and doc.warnings == []


def test_txt_gb18030_fallback(tmp_path):
    path = tmp_path / "gbk.txt"
    path.write_bytes("中文旧编码文本\n\n第二段。".encode("gb18030"))
    doc = parse_document(path)
    assert len(doc.blocks) == 2
    assert doc.blocks[0].text == "中文旧编码文本"
    assert doc.blocks[1].text == "第二段。"


def test_markdown_structures(md_sample):
    doc = parse_document(md_sample)
    assert doc.source_format == "markdown"
    kinds = [b.kind for b in doc.blocks]
    assert kinds.count("heading") == 2
    headings = [b for b in doc.blocks if b.kind == "heading"]
    assert [(b.level, b.text) for b in headings] == [(1, "大模型应用开发笔记"), (2, "第一章 基本流程")]
    assert kinds.count("list_item") == 5
    items = [b for b in doc.blocks if b.kind == "list_item"]
    assert [b.ordered for b in items] == [False, False, False, True, True]
    assert [b.text for b in items[:2]] == ["切分文档", "生成向量"]
    tables = [b for b in doc.blocks if b.kind == "table"]
    assert len(tables) == 1 and "| 步骤 | 目的 |" in tables[0].text and "| 切分 | 控制上下文长度 |" in tables[0].text
    quote = [b for b in doc.blocks if b.kind == "quote"]
    assert len(quote) == 1 and quote[0].text == "好的分块应该尽量保留完整的语义。"
    code = [b for b in doc.blocks if b.kind == "code"]
    assert len(code) == 1 and "print('hello docminer')" in code[0].text
    paragraph = next(b for b in doc.blocks if b.kind == "paragraph")
    assert "**检索增强生成**" in paragraph.text


def test_markdown_unclosed_fence_is_kept(tmp_path):
    path = tmp_path / "broken.md"
    path.write_text("# 标题\n\n```python\nprint(1)\n", encoding="utf-8")
    doc = parse_document(path)
    assert any(b.kind == "code" and "print(1)" in b.text for b in doc.blocks)


def test_markdown_rule_skipped(tmp_path):
    path = tmp_path / "rule.md"
    path.write_text("前文\n\n---\n\n后文\n", encoding="utf-8")
    doc = parse_document(path)
    assert [b.text for b in doc.blocks if b.kind == "paragraph"] == ["前文", "后文"]


def test_docx_preserves_heading_lists_and_table(docx_sample):
    doc = parse_document(docx_sample)
    assert doc.source_format == "docx"
    assert doc.title == "demo"
    blocks = doc.blocks
    assert [b.kind for b in blocks] == ["heading", "heading", "paragraph", "list_item", "list_item", "list_item", "table", "heading", "paragraph"]
    assert [b.level for b in blocks if b.kind == "heading"] == [1, 2, 2]
    assert [b.ordered for b in blocks if b.kind == "list_item"] == [False, False, True]
    table = next(b for b in blocks if b.kind == "table")
    assert table.text.splitlines() == [
        "| 术语 | 含义 |",
        "| --- | --- |",
        "| 机器学习 | 从数据中学习规律 |",
        "| 深度学习 | 使用多层神经网络 |",
    ]


def test_docx_table_escapes_pipes_and_newlines(tmp_path):
    from docx import Document

    document = Document()
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "字段"
    table.cell(0, 1).text = "说明"
    table.cell(1, 0).text = "a|b"
    table.cell(1, 1).text = "第一行\n第二行"
    path = tmp_path / "table.docx"
    document.save(str(path))
    doc = parse_document(path)
    text = next(b for b in doc.blocks if b.kind == "table").text
    assert "a\\|b" in text
    assert "第一行 第二行" in text and "\n" in text


def test_docx_with_image_warning(tmp_path):
    from docx import Document
    from docx.shared import Inches
    from PIL import Image

    image_path = tmp_path / "pixel.png"
    Image.new("RGB", (16, 16), "#FF9568").save(image_path)
    document = Document()
    document.add_paragraph("带图片的说明段落")
    document.add_picture(str(image_path), width=Inches(0.2))
    path = tmp_path / "with-image.docx"
    document.save(str(path))
    doc = parse_document(path)
    assert any(b.text == "带图片的说明段落" for b in doc.blocks)
    assert any("图片" in warning for warning in doc.warnings)


def test_pdf_pages_and_paragraphs(pdf_sample):
    doc = parse_document(pdf_sample)
    assert doc.source_format == "pdf"
    assert doc.pages == 2
    assert doc.warnings == []
    assert len(doc.blocks) == 2
    assert [b.page for b in doc.blocks] == [1, 2]
    assert "Alpha beta gamma delta." in doc.blocks[0].text
    assert "Second line of the first paragraph." in doc.blocks[0].text
    assert "Second page epsilon zeta." in doc.blocks[1].text
    assert all(b.kind == "paragraph" for b in doc.blocks)


def test_blank_pdf_mentions_ocr(tmp_path):
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    path = tmp_path / "scan.pdf"
    with path.open("wb") as handle:
        writer.write(handle)
    with pytest.raises(DocumentError) as info:
        parse_document(path)
    assert "OCR" in str(info.value) or "没有可提取的文字" in str(info.value)


def test_missing_file_and_directory_errors(tmp_path):
    with pytest.raises(DocumentError, match="找不到文件"):
        parse_document(tmp_path / "nope.txt")
    with pytest.raises(DocumentError, match="不是文件"):
        parse_document(tmp_path)


def test_unsupported_and_empty_and_corrupt_files(tmp_path):
    csv = tmp_path / "data.csv"
    csv.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(DocumentError, match="暂不支持"):
        parse_document(csv)
    empty = tmp_path / "empty.txt"
    empty.write_bytes(b"")
    with pytest.raises(DocumentError, match="空的"):
        parse_document(empty)
    spaces = tmp_path / "spaces.txt"
    spaces.write_text("\n \n\t\n", encoding="utf-8")
    with pytest.raises(DocumentError, match="没有可提取"):
        parse_document(spaces)
    for suffix in (".docx", ".pdf"):
        bad = tmp_path / ("bad" + suffix)
        bad.write_bytes(b"not a real document at all")
        with pytest.raises(DocumentError):
            parse_document(bad)


def test_extension_is_case_insensitive(tmp_path):
    path = tmp_path / "README.MD"
    path.write_text("# hello\n\nworld\n", encoding="utf-8")
    assert parse_document(path).source_format == "markdown"


def test_pdf_encrypted_without_password_raises(tmp_path):
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt("secret")
    path = tmp_path / "locked.pdf"
    with path.open("wb") as handle:
        writer.write(handle)
    with pytest.raises(DocumentError, match="加密"):
        parse_document(path)
