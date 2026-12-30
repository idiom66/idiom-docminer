"""按章节和段落边界切分 RAG/大模型可用的文本块。"""

from __future__ import annotations

import hashlib

from .models import Block, ParsedDocument, Section

DEFAULT_MAX_CHARS = 600
MIN_CHARS = 50
MAX_CHARS = 20000
_SENTENCE_END = "。！？；.!?;\n"


def build_sections(blocks: list[Block], document_title: str) -> list[Section]:
    """把标题之间的内容切成章节；没有正文的纯标题章节会被跳过。"""
    sections: list[Section] = []
    current = Section(title="", level=0)
    for block in blocks:
        if block.kind == "heading":
            if current.blocks:
                sections.append(current)
            current = Section(title=block.text.strip(), level=max(1, min(6, block.level or 1)))
        elif block.text.strip():
            current.blocks.append(block)
    if current.blocks:
        sections.append(current)
    for section in sections:
        if not section.title:
            section.title = document_title
    return sections


def split_long_text(text: str, limit: int) -> list[str]:
    """只在必要时切开超长文本，并优先在句末标点/换行处下刀，避免把一句话从中间截断。"""
    rest = text.strip()
    pieces: list[str] = []
    while len(rest) > limit:
        window = rest[:limit]
        cut = limit
        # 先从后往前找句末/换行；找到太靠前的标点时不使用，避免切出很小的碎块。
        for index in range(len(window) - 1, max(limit // 2, 0) - 1, -1):
            if window[index] in _SENTENCE_END:
                cut = index + 1
                break
        else:
            whitespace = max(window.rfind(" "), window.rfind("\t"))
            if whitespace >= limit // 2:
                cut = whitespace + 1
        piece = rest[:cut].strip()
        if piece:
            pieces.append(piece)
        rest = rest[cut:].strip()
    if rest:
        pieces.append(rest)
    return pieces


def chunk_document(document: ParsedDocument, max_chars: int = DEFAULT_MAX_CHARS) -> tuple[list[dict], list[Section]]:
    """返回 chunks 列表和有正文的章节列表。每个 chunk 自带章节、页码与内容哈希。"""
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not MIN_CHARS <= max_chars <= MAX_CHARS:
        raise ValueError(f"max_chars 必须是 {MIN_CHARS} 到 {MAX_CHARS} 之间的整数")
    sections = build_sections(document.blocks, document.title)
    chunks: list[dict] = []
    for section in sections:
        buffer: list[str] = []
        pages: set[int] = set()

        def flush() -> None:
            if not buffer:
                return
            text = "\n\n".join(buffer).strip()
            if text:
                chunks.append(
                    {
                        "id": f"chunk-{len(chunks) + 1:04d}",
                        "index": len(chunks),
                        "section": section.title,
                        "section_level": section.level,
                        "pages": sorted(pages),
                        "text": text,
                        "char_count": len(text),
                        "content_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                    }
                )
            buffer.clear()
            pages.clear()

        for block in section.blocks:
            source_text = block.text.strip()
            if not source_text:
                continue
            pieces = split_long_text(source_text, max_chars) if len(source_text) > max_chars else [source_text]
            for piece in pieces:
                projected = sum(len(item) for item in buffer) + 2 * len(buffer) + len(piece)
                if buffer and projected > max_chars:
                    flush()
                buffer.append(piece)
                if block.page is not None:
                    pages.add(block.page)
        flush()
    return chunks, sections


__all__ = [
    "DEFAULT_MAX_CHARS",
    "MAX_CHARS",
    "MIN_CHARS",
    "build_sections",
    "chunk_document",
    "split_long_text",
]
