from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from idiom_docminer import APP_NAME, OUTPUT_FORMAT, OUTPUT_VERSION
from idiom_docminer.cli import main
from idiom_docminer.converter import convert_file, resolve_formats
from idiom_docminer.models import DocumentError


def test_resolve_formats():
    assert resolve_formats("both") == ("md", "json")
    assert resolve_formats("md") == ("md",)
    assert resolve_formats(("json",)) == ("json",)
    assert resolve_formats(["json", "md"]) == ("md", "json")
    for bad in ("", "pdf", ["md", "exe"], []):
        with pytest.raises(ValueError):
            resolve_formats(bad)


def test_convert_docx_both_outputs_and_schema(tmp_path, docx_sample):
    out = tmp_path / "nested" / "out"
    result = convert_file(docx_sample, out, formats="both", max_chars=120)
    assert set(result.outputs) == {"md", "json"}
    assert result.outputs["md"] == out / "demo.md"
    assert result.outputs["json"] == out / "demo.json"
    assert result.chunks == 3 and result.sections == 2
    assert result.pages is None and result.warnings == []
    markdown = result.outputs["md"].read_text(encoding="utf-8")
    assert markdown.startswith("# 人工智能导论：第一章\n\n## 一、基本概念")
    assert "| 术语 | 含义 |" in markdown and "\n" in markdown
    payload = json.loads(result.outputs["json"].read_text(encoding="utf-8"))
    assert payload["format"] == OUTPUT_FORMAT == "idiom-docminer"
    assert payload["version"] == OUTPUT_VERSION == 1
    assert payload["title"] == "demo"
    assert payload["source"]["filename"] == "demo.docx"
    assert payload["source"]["format"] == "docx"
    raw = docx_sample.read_bytes()
    assert payload["source"]["sha256"] == hashlib.sha256(raw).hexdigest()
    assert payload["source"]["bytes"] == len(raw)
    assert str(tmp_path) not in json.dumps(payload, ensure_ascii=False)  # 不把本机绝对路径写进输出
    stats = payload["stats"]
    assert stats["characters"] == result.characters
    assert stats["blocks"] == 9
    assert stats["headings"] == 3
    assert stats["tables"] == 1
    assert stats["sections"] == 2
    assert stats["chunks"] == len(payload["chunks"]) == result.chunks
    assert stats["source_pages"] is None and stats["max_chars"] == 120
    assert payload["warnings"] == []
    chunk = payload["chunks"][0]
    assert set(chunk) == {"id", "index", "section", "section_level", "pages", "text", "char_count", "content_sha256"}
    assert chunk["id"] == "chunk-0001" and chunk["index"] == 0
    assert chunk["section"] == "一、基本概念"
    assert chunk["char_count"] == len(chunk["text"]) <= 120
    assert chunk["content_sha256"] == hashlib.sha256(chunk["text"].encode("utf-8")).hexdigest()
    assert all(item["pages"] == [] for item in payload["chunks"])
    assert all(item["char_count"] <= 120 for item in payload["chunks"])
    assert len({item["id"] for item in payload["chunks"]}) == len(payload["chunks"])


def test_convert_markdown_json_only(tmp_path, md_sample):
    result = convert_file(md_sample, tmp_path / "out", formats="json", max_chars=120)
    assert list(result.outputs) == ["json"]
    assert not (tmp_path / "out" / "notes.md").exists()
    payload = json.loads(result.outputs["json"].read_text(encoding="utf-8"))
    assert payload["source"]["format"] == "markdown"
    assert payload["stats"]["headings"] == 2
    assert payload["stats"]["tables"] == 1
    sections = {c["section"] for c in payload["chunks"]}
    assert {"大模型应用开发笔记", "第一章 基本流程"} <= sections or any("基本流程" in s for s in sections)


def test_convert_pdf_records_page_numbers(tmp_path, pdf_sample):
    result = convert_file(pdf_sample, tmp_path / "out", formats="json", max_chars=80)
    assert result.pages == 2
    payload = json.loads(result.outputs["json"].read_text(encoding="utf-8"))
    assert payload["stats"]["source_pages"] == 2
    pages = {page for chunk in payload["chunks"] for page in chunk["pages"]}
    assert pages == {1, 2}


def test_markdown_input_never_overwrites_original(tmp_path, md_sample):
    original = md_sample.read_text(encoding="utf-8")
    result = convert_file(md_sample, tmp_path, formats="both")
    assert md_sample.read_text(encoding="utf-8") == original
    assert result.outputs["md"].name == "notes.docminer.md"
    assert result.outputs["json"].name == "notes.json"
    assert result.outputs["md"] != md_sample


def test_convert_errors(tmp_path, md_sample):
    with pytest.raises(DocumentError, match="找不到文件"):
        convert_file(tmp_path / "missing.txt", tmp_path / "out")
    for bad in (0, 49, 20001, True, "600"):
        with pytest.raises(ValueError):
            convert_file(md_sample, tmp_path / "out", max_chars=bad)
    with pytest.raises(ValueError):
        convert_file(md_sample, tmp_path / "out", formats="pdf")


def test_cli_single_file_success(tmp_path, docx_sample, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "result"
    code = main(["convert", str(docx_sample), "-o", str(out), "--max-chars", "120"])
    assert code == 0
    capture = capsys.readouterr()
    assert APP_NAME in capture.out and "[OK]" in capture.out
    assert "demo.docx" in capture.out and "demo.md" in capture.out
    assert "成功 1 个，失败 0 个" in capture.out
    assert (out / "demo.md").exists() and (out / "demo.json").exists()
    assert capture.err == ""


def test_cli_format_md_and_default_output(tmp_path, md_sample, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    code = main(["convert", str(md_sample), "--format", "md"])
    assert code == 0
    default_out = tmp_path / "docminer-output"
    assert sorted(p.name for p in default_out.iterdir()) == ["notes.md"]
    assert "成功 1 个" in capsys.readouterr().out


def test_cli_quiet_mode(tmp_path, md_sample, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["convert", str(md_sample), "-o", str(tmp_path / "o"), "--quiet"]) == 0
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""


def test_cli_batch_recursive_continues_after_failure(tmp_path, md_sample, pdf_sample, monkeypatch, capsys):
    input_dir = tmp_path / "docs"
    (input_dir / "nested").mkdir(parents=True)
    (input_dir / ".hidden").mkdir()
    (input_dir / "a.txt").write_text("文本文档\n\n第二段。", encoding="utf-8")
    (input_dir / "nested" / "copy.md").write_text("# 标题\n\n正文内容。\n", encoding="utf-8")
    (input_dir / "report.pdf").write_bytes(pdf_sample.read_bytes())
    (input_dir / "broken.docx").write_bytes(b"not a docx")
    (input_dir / "ignored.csv").write_text("a,b\n", encoding="utf-8")
    (input_dir / ".hidden" / "secret.txt").write_text("隐藏目录不处理", encoding="utf-8")
    (input_dir / "~$temp.docx").write_bytes(b"word lock file")
    out = tmp_path / "converted"
    monkeypatch.chdir(tmp_path)
    code = main(["convert", str(input_dir), "-o", str(out), "--max-chars", "150"])
    captured = capsys.readouterr()
    assert code == 1
    assert captured.out.count("[OK]") == 3
    assert captured.err.count("[FAIL]") == 1
    assert "broken.docx" in captured.err
    assert "成功 3 个，失败 1 个" in captured.out
    assert (out / "a.md").exists() and (out / "a.json").exists()
    assert (out / "nested" / "copy.md").exists() and not (out / "nested" / "copy.docminer.md").exists()
    assert (out / "report.json").exists()
    assert not (out / "ignored.md").exists() and not (out / ".hidden").exists()
    assert not any("temp" in p.name for p in out.rglob("*"))
    # 批量运行时输出目录在输入目录内也必须被跳过，不能把输出再当成输入
    nested_out = input_dir / "output"
    code2 = main(["convert", str(input_dir), "-o", str(nested_out)])
    assert code2 == 1
    code3 = main(["convert", str(input_dir), "-o", str(nested_out)])
    assert code3 == 1
    assert (nested_out / "a.md").exists()


def test_cli_missing_unsupported_and_empty_dir(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert main(["convert", str(tmp_path / "missing.txt")]) == 1
    assert "找不到输入路径" in capsys.readouterr().err
    csv = tmp_path / "data.csv"
    csv.write_text("a,b\n", encoding="utf-8")
    assert main(["convert", str(csv)]) == 1
    assert "不支持" in capsys.readouterr().err
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    assert main(["convert", str(empty_dir)]) == 1
    assert "没有在这个文件夹里找到" in capsys.readouterr().out


def test_cli_invalid_max_chars_exits_with_2(md_sample, capsys):
    with pytest.raises(SystemExit) as info:
        main(["convert", str(md_sample), "--max-chars", "10"])
    assert info.value.code == 2
    assert "--max-chars" in capsys.readouterr().err


def test_module_version_subprocess(tmp_path):
    root = Path(__file__).resolve().parent.parent
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root / "src")
    result = subprocess.run([sys.executable, "-m", "idiom_docminer", "--version"], capture_output=True, text=True, timeout=20, env=env)
    assert result.returncode == 0
    assert "idiom的文档矿工" in result.stdout and "0.1.0" in result.stdout


def test_module_convert_subprocess(tmp_path, md_sample):
    root = Path(__file__).resolve().parent.parent
    env = dict(os.environ)
    env["PYTHONPATH"] = str(root / "src")
    out = tmp_path / "cli-out"
    result = subprocess.run([sys.executable, "-m", "idiom_docminer", "convert", str(md_sample), "-o", str(out)], capture_output=True, text=True, encoding="utf-8", timeout=30, env=env)
    assert result.returncode == 0
    assert "[OK]" in result.stdout
    assert (out / "notes.json").exists()
