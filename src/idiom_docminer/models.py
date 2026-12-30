"""文档中间模型与错误类型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

BlockKind = Literal["heading", "paragraph", "list_item", "table", "code", "quote"]


class DocumentError(Exception):
    """给用户看的文档读取/转换错误。"""


@dataclass
class Block:
    kind: BlockKind
    text: str
    level: int = 0
    ordered: bool = False
    page: int | None = None


@dataclass
class ParsedDocument:
    source_path: Path
    source_format: str
    title: str
    blocks: list[Block]
    pages: int | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass
class Section:
    title: str
    level: int
    blocks: list[Block] = field(default_factory=list)


__all__ = ["Block", "BlockKind", "DocumentError", "ParsedDocument", "Section"]
