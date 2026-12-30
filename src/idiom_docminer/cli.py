"""idiom-docminer 命令行入口。"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

from . import APP_NAME, __version__
from .chunker import DEFAULT_MAX_CHARS, MAX_CHARS, MIN_CHARS
from .converter import convert_file
from .models import DocumentError
from .parsers import SUPPORTED_EXTENSIONS, SUPPORTED_LABEL

_SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules", "docminer-output"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="idiom-docminer",
        description="idiom的文档矿工：把 DOCX / PDF / TXT / Markdown 变成大模型更容易读的 Markdown 和分块 JSON。",
    )
    parser.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    convert = sub.add_parser("convert", help="转换单个文件，或整个文件夹里的支持文档")
    convert.add_argument("input", type=Path, help="单个文件，或者一个文件夹（递归查找支持的文档）")
    convert.add_argument("-o", "--output", type=Path, default=Path("docminer-output"), help="输出目录（默认：./docminer-output）")
    convert.add_argument("--format", choices=("both", "md", "json"), default="both", help="输出格式：both=同时写出 Markdown 与 JSON（默认），md，json")
    convert.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS, dest="max_chars", help=f"每个文本块最多字符数（{MIN_CHARS}–{MAX_CHARS}，默认 {DEFAULT_MAX_CHARS}）")
    convert.add_argument("-q", "--quiet", action="store_true", help="安静模式：不打印成功明细，只在失败时输出错误")
    return parser


def _collect_inputs(input_path: Path, output_dir: Path) -> tuple[list[Path], bool]:
    """返回（输入文件列表，是否目录批量模式）。"""
    if input_path.is_file():
        return [input_path], False
    out_resolved = output_dir.resolve()
    found: list[Path] = []
    for path in sorted(input_path.rglob("*")):
        if not path.is_file():
            continue
        relative_parts = path.relative_to(input_path).parts
        if any(part in _SKIP_DIRS or part.startswith(".") for part in relative_parts[:-1]):
            continue
        if path.name.startswith("~$"):
            continue
        try:
            if path.resolve().is_relative_to(out_resolved):
                continue
        except OSError:
            pass
        if path.suffix.lower() in SUPPORTED_EXTENSIONS:
            found.append(path)
    return found, True


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command != "convert":
        parser.print_help()
        return 2
    if not MIN_CHARS <= args.max_chars <= MAX_CHARS:
        parser.error(f"--max-chars 必须在 {MIN_CHARS} 到 {MAX_CHARS} 之间")
    input_path: Path = args.input
    output_dir: Path = args.output
    if not input_path.exists():
        print(f"错误：找不到输入路径：{input_path}", file=sys.stderr)
        return 1
    try:
        files, batch = _collect_inputs(input_path, output_dir)
    except OSError as exc:
        print(f"错误：无法读取输入路径：{exc}", file=sys.stderr)
        return 1
    if not files:
        if batch:
            print(f"没有在这个文件夹里找到支持的文档（{SUPPORTED_LABEL}）。")
        else:
            print(f"错误：不支持的文件格式，目前支持：{SUPPORTED_LABEL}", file=sys.stderr)
        return 1

    if not args.quiet:
        print(f"{APP_NAME} v{__version__}  ·  本地把文档变成 Markdown + 分块 JSON")
        print()
    successes = 0
    failures = 0
    for file in files:
        if batch:
            relative_parent = file.parent.relative_to(input_path)
            target_dir = output_dir / relative_parent
            display = str(file.relative_to(input_path))
        else:
            target_dir = output_dir
            display = file.name
        try:
            result = convert_file(file, target_dir, formats=args.format, max_chars=args.max_chars)
        except (DocumentError, ValueError, OSError) as exc:
            failures += 1
            print(f"[FAIL] {display}：{exc}", file=sys.stderr)
            continue
        successes += 1
        if not args.quiet:
            outputs = "、".join(path.name for path in result.outputs.values())
            print(f"[OK]   {display}  →  {outputs}")
            extra = f"       {result.characters:,} 个字符 · {result.sections} 个章节 · {result.chunks} 个文本块"
            if result.pages is not None:
                extra += f" · {result.pages} 页 PDF"
            print(extra)
            for warning in result.warnings:
                print(f"       提示：{warning}")
    if not args.quiet:
        print()
        print(f"完成：成功 {successes} 个，失败 {failures} 个。输出目录：{output_dir}")
    return 0 if failures == 0 and successes > 0 else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())


__all__ = ["build_parser", "main"]
