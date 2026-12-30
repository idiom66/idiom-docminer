"""把中间文字块渲染成干净的 Markdown。"""

from __future__ import annotations

from .models import Block


def render_markdown(blocks: list[Block]) -> str:
    """保留标题层级、段落、列表、引用、代码块和表格地输出 Markdown。"""
    parts: list[str] = []
    i = 0
    while i < len(blocks):
        block = blocks[i]
        text = block.text.strip("\n")
        if not text.strip():
            i += 1
            continue

        if block.kind == "heading":
            level = max(1, min(6, block.level or 1))
            parts.append("#" * level + " " + " ".join(text.split()))
            i += 1
        elif block.kind == "list_item":
            ordered = block.ordered
            lines: list[str] = []
            number = 1
            j = i
            while j < len(blocks) and blocks[j].kind == "list_item" and blocks[j].ordered == ordered:
                item_text = blocks[j].text.strip()
                prefix = f"{number}. " if ordered else "- "
                lines.append(prefix + item_text)
                number += 1
                j += 1
            parts.append("\n".join(lines))
            i = j
        elif block.kind == "quote":
            parts.append("\n".join("> " + line.strip() if line.strip() else ">" for line in text.splitlines()))
            i += 1
        elif block.kind == "code":
            parts.append(text)
            i += 1
        else:
            # paragraph 与 table
            parts.append(text)
            i += 1
    return "\n\n".join(parts).rstrip() + "\n"


__all__ = ["render_markdown"]
