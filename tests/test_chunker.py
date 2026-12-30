from __future__ import annotations

import hashlib

import pytest

from idiom_docminer.chunker import (
    DEFAULT_MAX_CHARS,
    build_sections,
    chunk_document,
    split_long_text,
)
from idiom_docminer.models import Block, ParsedDocument
from idiom_docminer.markdown import render_markdown


def make_doc(blocks: list[Block]) -> ParsedDocument:
    from pathlib import Path

    return ParsedDocument(Path("sample.docx"), "docx", "sample", blocks, None, [])


def test_render_markdown_all_block_types():
    blocks = [
        Block("heading", "标题", level=1),
        Block("paragraph", "普通段落。"),
        Block("list_item", "第一项"),
        Block("list_item", "第二项"),
        Block("list_item", "步骤一", ordered=True),
        Block("list_item", "步骤二", ordered=True),
        Block("quote", "第一行\n第二行"),
        Block("code", "```python\nprint(1)\n```"),
        Block("table", "| A | B |\n| --- | --- |\n| 1 | 2 |"),
        Block("heading", "七级标题会被限制到 6 级", level=9),
    ]
    output = render_markdown(blocks)
    assert output.startswith("# 标题\n\n普通段落。")
    assert "- 第一项\n- 第二项" in output
    assert "1. 步骤一\n2. 步骤二" in output
    assert "> 第一行\n> 第二行" in output
    assert "```python\nprint(1)\n```" in output
    assert "| A | B |" in output
    assert "###### 七级标题" in output
    assert output.endswith("\n")


def test_build_sections_preamble_and_heading_scoping():
    blocks = [
        Block("paragraph", "前言"),
        Block("heading", "第一部分", level=1),
        Block("paragraph", "甲的正文"),
        Block("heading", "小节", level=2),
        Block("paragraph", "乙的正文"),
        Block("heading", "空标题"),
    ]
    sections = build_sections(blocks, "文档标题")
    assert [(s.title, s.level) for s in sections] == [("文档标题", 0), ("第一部分", 1), ("小节", 2)]
    assert [b.text for b in sections[0].blocks] == ["前言"]
    assert [b.text for b in sections[1].blocks] == ["甲的正文"]
    assert [b.text for b in sections[2].blocks] == ["乙的正文"]


def test_only_headings_produce_no_chunks():
    doc = make_doc([Block("heading", "只有标题", level=1)])
    chunks, sections = chunk_document(doc)
    assert chunks == [] and sections == []


def test_split_long_text_prefers_sentence_end():
    text = "第一句话内容很长。" * 8
    pieces = split_long_text(text, 50)
    assert len(pieces) >= 2
    assert all(len(piece) <= 50 for piece in pieces)
    assert all(piece.endswith("。") for piece in pieces)
    assert "".join(pieces) == text


def test_split_long_text_fallback_without_punctuation():
    text = "甲乙丙丁" * 30
    pieces = split_long_text(text, 50)
    assert [len(piece) for piece in pieces] == [50, 50, 20]
    assert "".join(pieces) == text
    assert split_long_text("短文本", 50) == ["短文本"]


def test_split_long_text_prefers_whitespace():
    text = "word " * 30
    pieces = split_long_text(text.strip(), 52)
    assert all(len(piece) <= 52 for piece in pieces)
    assert all(" " not in piece[:1] and " " not in piece[-1:] for piece in pieces)


def test_chunks_respect_section_boundaries_limits_and_ids():
    blocks = [
        Block("heading", "第一章 总论", level=1),
        Block("paragraph", "甲一" + "内容文字" * 15 + "。"),
        Block("paragraph", "甲二" + "内容文字" * 15 + "。"),
        Block("heading", "第二章 方法", level=1),
        Block("paragraph", "乙一" + "方法细节" * 8 + "。"),
        Block("paragraph", "乙二短段落。"),
    ]
    doc = make_doc(blocks)
    chunks, sections = chunk_document(doc, max_chars=90)
    assert len(sections) == 2
    assert len(chunks) >= 3
    assert all(chunk["char_count"] == len(chunk["text"]) for chunk in chunks)
    assert all(chunk["char_count"] <= 90 for chunk in chunks)
    assert all(chunk["id"] == f"chunk-{i + 1:04d}" and chunk["index"] == i for i, chunk in enumerate(chunks))
    assert {chunk["section"] for chunk in chunks if "甲" in chunk["text"]} == {"第一章 总论"}
    assert {chunk["section"] for chunk in chunks if "乙" in chunk["text"]} == {"第二章 方法"}
    assert all(chunk["content_sha256"] == hashlib.sha256(chunk["text"].encode("utf-8")).hexdigest() for chunk in chunks)
    # 同一章节内所有正文都在块里，没有丢内容
    full_text = "\n\n".join(chunk["text"] for chunk in chunks)
    assert "甲一" in full_text and "甲二" in full_text and "乙一" in full_text and "乙二短段落。" in full_text


def test_long_paragraph_is_split_without_losing_text():
    original = "这是用来测试超长段落的一句话，它应该被切分但仍然保留全部文字。" * 9
    doc = make_doc([Block("paragraph", original)])
    chunks, _ = chunk_document(doc, max_chars=80)
    assert len(chunks) > 1
    assert all(chunk["char_count"] <= 80 for chunk in chunks)
    assert "".join(chunk["text"] for chunk in chunks) == original
    assert all(chunk["section"] == "sample" for chunk in chunks)


def test_page_metadata_is_preserved():
    doc = ParsedDocument(
        __import__("pathlib").Path("manual.pdf"),
        "pdf",
        "manual",
        [
            Block("paragraph", "第一页的内容。" * 3, page=1),
            Block("paragraph", "第二页的内容。" * 3, page=2),
        ],
        pages=2,
        warnings=[],
    )
    chunks, sections = chunk_document(doc, max_chars=60)
    assert all(chunk["pages"] for chunk in chunks)
    assert {p for chunk in chunks for p in chunk["pages"]} == {1, 2}
    assert sections[0].title == "manual" and sections[0].level == 0


def test_same_block_fits_without_over_limit():
    doc = make_doc([Block("paragraph", "一二三四五六七八九十" * 5), Block("paragraph", "下一段。")])
    chunks, _ = chunk_document(doc, max_chars=50)
    assert len(chunks) == 2
    assert chunks[0]["text"].startswith("一二三")
    assert chunks[0]["char_count"] == 50
    assert chunks[1]["text"] == "下一段。"


@pytest.mark.parametrize("value", [0, 49, 20001, True, 60.0, "600"])
def test_invalid_max_chars(value):
    doc = make_doc([Block("paragraph", "正文")])
    with pytest.raises(ValueError):
        chunk_document(doc, max_chars=value)


def test_default_limit_constant():
    assert DEFAULT_MAX_CHARS == 600
