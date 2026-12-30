"""从 TXT、Markdown、DOCX 和 PDF 里提取结构化的文字块。

只做文字/结构提取：不运行 OCR，不调用外部服务，也不读取网络。
"""

from __future__ import annotations

from pathlib import Path
import re

from .models import Block, DocumentError, ParsedDocument

SUPPORTED_EXTENSIONS = {
    ".txt": "txt",
    ".md": "markdown",
    ".markdown": "markdown",
    ".docx": "docx",
    ".pdf": "pdf",
}
SUPPORTED_LABEL = "DOCX、PDF、TXT、Markdown"

_CJK = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)\s*#*\s*$")
_LIST_ITEM = re.compile(r"^[ \t]*([-*+]|\d+[.)])[ \t]+(.+)$")
_FENCE = re.compile(r"^[ \t]*(```|~~~)")
_RULE = re.compile(r"^[ \t]*([-*_])(?:[ \t]*\1){2,}[ \t]*$")


def _looks_cjk(char: str) -> bool:
    return bool(_CJK.match(char))


def smart_join(lines: list[str]) -> str:
    """拼接被 PDF/文本硬换行拆开的行：中文之间不插空格，英文之间插一个。"""
    result = ""
    for raw in lines:
        line = re.sub(r"[ \t]+", " ", raw).strip()
        if not line:
            continue
        if not result:
            result = line
        elif result.endswith("-") and len(result) >= 2 and result[-2].isalpha() and line[:1].islower():
            # 英文跨行连字符：去掉行尾的 “-” 再直接拼接
            result = result[:-1] + line
        elif _looks_cjk(result[-1]) or _looks_cjk(line[0]):
            result += line
        else:
            result += " " + line
    return result


def _read_text_file(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DocumentError("文本文件编码无法识别（支持 UTF-8 与 GB18030）")


def _parse_txt(path: Path) -> list[Block]:
    text = _read_text_file(path).replace("\r\n", "\n").replace("\r", "\n")
    blocks: list[Block] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            joined = smart_join(buffer)
            if joined:
                blocks.append(Block("paragraph", joined))
            buffer.clear()

    for line in text.split("\n"):
        if not line.strip():
            flush()
        else:
            buffer.append(line)
    flush()
    return blocks


def _parse_markdown(path: Path) -> list[Block]:
    text = _read_text_file(path).replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    blocks: list[Block] = []
    paragraph: list[str] = []
    table_lines: list[str] = []
    quote_lines: list[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            value = "\n".join(line.rstrip() for line in paragraph).strip()
            if value:
                blocks.append(Block("paragraph", value))
            paragraph.clear()

    def flush_table() -> None:
        if table_lines:
            value = "\n".join(line.strip() for line in table_lines).strip()
            if value:
                blocks.append(Block("table", value))
            table_lines.clear()

    def flush_quote() -> None:
        if quote_lines:
            value = "\n".join(quote_lines).strip()
            if value:
                blocks.append(Block("quote", value))
            quote_lines.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        fence_match = _FENCE.match(line)
        if fence_match:
            flush_paragraph(); flush_table(); flush_quote()
            marker = fence_match.group(1)
            code_lines = [line.rstrip()]
            i += 1
            while i < len(lines):
                code_lines.append(lines[i].rstrip())
                if lines[i].strip().startswith(marker):
                    i += 1
                    break
                i += 1
            blocks.append(Block("code", "\n".join(code_lines)))
            continue

        heading_match = _HEADING.match(line)
        if heading_match:
            flush_paragraph(); flush_table(); flush_quote()
            blocks.append(Block("heading", heading_match.group(2).strip(), level=len(heading_match.group(1))))
            i += 1
            continue

        if not stripped:
            flush_paragraph(); flush_table(); flush_quote()
            i += 1
            continue

        if _RULE.match(line):
            flush_paragraph(); flush_table(); flush_quote()
            i += 1
            continue

        if stripped.startswith(">"):
            flush_paragraph(); flush_table()
            quote_lines.append(stripped[1:].lstrip())
            i += 1
            continue

        if stripped.startswith("|") and stripped.endswith("|") and len(stripped) > 1:
            flush_paragraph(); flush_quote()
            table_lines.append(stripped)
            i += 1
            continue

        list_match = _LIST_ITEM.match(line)
        if list_match:
            flush_paragraph(); flush_table(); flush_quote()
            marker = list_match.group(1)
            ordered = marker[0].isdigit()
            blocks.append(Block("list_item", list_match.group(2).strip(), ordered=ordered))
            i += 1
            continue

        flush_table(); flush_quote()
        paragraph.append(line)
        i += 1

    flush_paragraph(); flush_table(); flush_quote()
    return blocks


def _escape_md_cell(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().replace("|", "\\|")


def _table_to_markdown(table) -> str:
    rows: list[list[str]] = []
    for row in table.rows:
        rows.append([_escape_md_cell(cell.text) for cell in row.cells])
    if not rows:
        return ""
    columns = max(len(row) for row in rows)
    if columns == 0:
        return ""
    padded = [row + [""] * (columns - len(row)) for row in rows]
    lines = ["| " + " | ".join(padded[0]) + " |", "| " + " | ".join(["---"] * columns) + " |"]
    for row in padded[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _heading_level(style_name: str) -> int | None:
    low = style_name.strip().lower()
    if low in {"title", "标题"}:
        return 1
    if low.startswith("heading") or low.startswith("标题"):
        match = re.search(r"(\d+)", style_name)
        if match:
            return max(1, min(6, int(match.group(1))))
        return 1
    return None


def _parse_docx(path: Path) -> tuple[list[Block], list[str]]:
    try:
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        document = Document(str(path))
    except Exception as exc:  # python-docx 的异常类型随版本不同，统一转成用户可读的错误
        raise DocumentError(f"DOCX 文件无法打开（可能已损坏或不是有效的 .docx）：{exc}") from exc

    blocks: list[Block] = []
    warnings: list[str] = []
    if len(document.inline_shapes) > 0:
        warnings.append("已跳过图片等非文字内容（只提取标题、段落、列表和表格文字）。")

    for item in document.iter_inner_content():
        if isinstance(item, Paragraph):
            text = re.sub(r"[ \t]+", " ", item.text).strip()
            if not text:
                continue
            style_name = item.style.name if item.style is not None else ""
            level = _heading_level(style_name or "")
            if level is not None:
                blocks.append(Block("heading", text, level=level))
                continue
            low = (style_name or "").lower()
            num_pr = item._p.pPr.numPr if item._p.pPr is not None else None
            if "list bullet" in low or "list number" in low or num_pr is not None:
                ordered = "number" in low or "编号" in (style_name or "")
                blocks.append(Block("list_item", text, ordered=ordered))
            elif "quote" in low or "引用" in (style_name or ""):
                blocks.append(Block("quote", text))
            else:
                blocks.append(Block("paragraph", text))
        elif isinstance(item, Table):
            md_table = _table_to_markdown(item)
            if md_table:
                blocks.append(Block("table", md_table))
    return blocks, warnings


def _pdf_paragraphs(text: str) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    paragraphs: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            joined = smart_join(buffer)
            if joined:
                paragraphs.append(joined)
            buffer.clear()

    for line in text.split("\n"):
        if line.strip():
            buffer.append(line)
        else:
            flush()
    flush()
    return paragraphs


def _parse_pdf(path: Path) -> tuple[list[Block], int, list[str]]:
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
    except Exception as exc:
        raise DocumentError(f"PDF 文件无法打开（可能已损坏或不是有效的 PDF）：{exc}") from exc
    if reader.is_encrypted:
        try:
            result = reader.decrypt("")
        except Exception:
            result = 0
        if result == 0:
            raise DocumentError("这个 PDF 有打开密码，暂不支持加密 PDF。")

    blocks: list[Block] = []
    warnings: list[str] = []
    try:
        page_count = len(reader.pages)
    except Exception as exc:
        raise DocumentError(f"PDF 页面无法读取：{exc}") from exc

    for page_number, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as exc:
            warnings.append(f"第 {page_number} 页提取失败，已跳过：{exc}")
            continue
        paragraphs = _pdf_paragraphs(text)
        if not paragraphs:
            warnings.append(f"第 {page_number} 页没有提取到文字（可能是扫描图片，需要 OCR）。")
            continue
        for paragraph in paragraphs:
            blocks.append(Block("paragraph", paragraph, page=page_number))
    return blocks, page_count, warnings


def parse_document(path: str | Path) -> ParsedDocument:
    """读取一个支持的文件，返回保留标题/段落/列表/表格/页码的中间模型。"""
    path = Path(path)
    if not path.exists():
        raise DocumentError(f"找不到文件：{path}")
    if not path.is_file():
        raise DocumentError(f"不是文件：{path}")
    ext = path.suffix.lower()
    kind = SUPPORTED_EXTENSIONS.get(ext)
    if kind is None:
        shown = ext or "（无扩展名）"
        raise DocumentError(f"暂不支持 {shown} 格式，目前支持：{SUPPORTED_LABEL}")
    if path.stat().st_size == 0:
        raise DocumentError("文件是空的，没有可以转换的内容。")

    warnings: list[str] = []
    pages: int | None = None
    try:
        if kind == "txt":
            blocks = _parse_txt(path)
        elif kind == "markdown":
            blocks = _parse_markdown(path)
        elif kind == "docx":
            blocks, warnings = _parse_docx(path)
        else:
            blocks, pages, warnings = _parse_pdf(path)
    except DocumentError:
        raise
    except Exception as exc:
        raise DocumentError(f"读取文档时出错：{exc}") from exc

    if not blocks:
        if kind == "pdf":
            raise DocumentError("PDF 中没有可提取的文字（可能是扫描件，需要 OCR；本工具暂不支持 OCR）。")
        raise DocumentError("文件里没有可提取的文字内容。")
    return ParsedDocument(
        source_path=path,
        source_format=kind,
        title=path.stem,
        blocks=blocks,
        pages=pages,
        warnings=warnings,
    )


__all__ = [
    "SUPPORTED_EXTENSIONS",
    "SUPPORTED_LABEL",
    "parse_document",
    "smart_join",
]
