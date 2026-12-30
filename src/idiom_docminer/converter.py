"""单个文档的转换流程：解析 → Markdown → 分块 JSON → 写出文件。"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path

from . import OUTPUT_FORMAT, OUTPUT_VERSION
from .chunker import DEFAULT_MAX_CHARS, chunk_document
from .markdown import render_markdown
from .models import DocumentError
from .parsers import parse_document

FORMAT_CHOICES = ("both", "md", "json")


@dataclass
class ConversionResult:
    source_path: Path
    outputs: dict[str, Path] = field(default_factory=dict)
    characters: int = 0
    blocks: int = 0
    headings: int = 0
    tables: int = 0
    sections: int = 0
    chunks: int = 0
    pages: int | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.outputs)


def resolve_formats(formats: str | tuple[str, ...] | list[str]) -> tuple[str, ...]:
    if isinstance(formats, str):
        formats = (formats,)
    items = {item.lower() for item in formats}
    if "both" in items:
        return ("md", "json")
    allowed = items & {"md", "json"}
    if not allowed or items - {"md", "json"}:
        raise ValueError("格式只能是 both、md 或 json")
    return tuple(item for item in ("md", "json") if item in allowed)


def _json_payload(document, chunks: list[dict], stats: dict, raw: bytes) -> dict:
    return {
        "format": OUTPUT_FORMAT,
        "version": OUTPUT_VERSION,
        "title": document.title,
        "source": {
            "filename": document.source_path.name,
            "format": document.source_format,
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
        },
        "stats": stats,
        "warnings": document.warnings,
        "chunks": chunks,
    }


def convert_file(
    source: str | Path,
    output_dir: str | Path = "docminer-output",
    *,
    formats: str | tuple[str, ...] = "both",
    max_chars: int = DEFAULT_MAX_CHARS,
) -> ConversionResult:
    """转换单个文件。文件读写错误会向上抛出；输入内容问题抛 DocumentError。"""
    source_path = Path(source)
    if not source_path.exists():
        raise DocumentError(f"找不到文件：{source_path}")
    if not source_path.is_file():
        raise DocumentError(f"不是文件：{source_path}")
    wanted = resolve_formats(formats)
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not 50 <= max_chars <= 20000:
        raise ValueError("max_chars 必须是 50 到 20000 之间的整数")

    document = parse_document(source_path)
    raw = source_path.read_bytes()
    chunks, sections = chunk_document(document, max_chars=max_chars)
    if not chunks:
        raise DocumentError("文档只有标题或没有可提取的正文，无法生成分块。")
    markdown_text = render_markdown(document.blocks)
    if not markdown_text.strip():
        raise DocumentError("没有可以写出的 Markdown 内容。")

    stats = {
        "characters": sum(len(block.text) for block in document.blocks),
        "blocks": len(document.blocks),
        "headings": sum(1 for block in document.blocks if block.kind == "heading"),
        "tables": sum(1 for block in document.blocks if block.kind == "table"),
        "sections": len(sections),
        "chunks": len(chunks),
        "source_pages": document.pages,
        "max_chars": max_chars,
    }
    result = ConversionResult(
        source_path=source_path,
        characters=stats["characters"],
        blocks=stats["blocks"],
        headings=stats["headings"],
        tables=stats["tables"],
        sections=stats["sections"],
        chunks=len(chunks),
        pages=document.pages,
        warnings=list(document.warnings),
    )
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for fmt in wanted:
        suffix = ".md" if fmt == "md" else ".json"
        target = out_dir / (source_path.stem + suffix)
        # 输入本身就是 .md 且输出到同一目录时，不能覆盖原始文件。
        if target.resolve() == source_path.resolve():
            target = target.with_name(target.stem + ".docminer" + target.suffix)
        if target.exists() and target.is_dir():
            raise OSError(f"输出路径是一个文件夹，无法写入：{target}")
        if fmt == "md":
            target.write_text(markdown_text, encoding="utf-8", newline="\n")
        else:
            payload = _json_payload(document, chunks, stats, raw)
            target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        result.outputs[fmt] = target
    return result


__all__ = ["ConversionResult", "FORMAT_CHOICES", "convert_file", "resolve_formats"]
