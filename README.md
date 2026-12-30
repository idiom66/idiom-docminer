# idiom的文档矿工

> 把杂乱的 PDF、Word、TXT、Markdown 挖成**大模型更容易读的 Markdown** 和**可做 RAG 的分块 JSON**。

一个纯本地运行的 Python 命令行工具：给定文档，提取标题、段落、列表、引用、表格和页码，输出干净的 Markdown，以及带章节、页码、字符数和内容哈希的文本块。运行时不联网、不调用大模型 API、不上传文档。

它适合放在 RAG / 知识库 / AI 应用的数据准备环节：帮你把原始文档变成可以继续切分、嵌入、检索和引用溯源的规范输入。

```
idiom的文档矿工 v0.1.0  ·  本地把文档变成 Markdown + 分块 JSON

[OK]   ai_notes.docx  →  ai_notes.md、ai_notes.json
       430 个字符 · 4 个章节 · 5 个文本块
[OK]   demo_report.pdf  →  demo_report.md、demo_report.json
       309 个字符 · 1 个章节 · 2 个文本块 · 2 页 PDF
[OK]   rag_learning.md  →  rag_learning.md、rag_learning.json
       203 个字符 · 3 个章节 · 3 个文本块
[OK]   reading_notes.txt  →  reading_notes.md、reading_notes.json
       71 个字符 · 1 个章节 · 1 个文本块

完成：成功 4 个，失败 0 个。输出目录：docs\demo-output
```

## 能做什么

### 输入

| 格式 | 保留的结构 |
| --- | --- |
| `.docx` | 标题级别、正文段落、无序/有序列表、引用、表格（转成 Markdown 表格） |
| `.pdf` | 按页提取文字，每个文本块记录所在页码；跳过空白页并给出提示 |
| `.txt` | 空行分段，自动拼接硬换行；支持 UTF-8 / UTF-8 BOM / GB18030 |
| `.md` / `.markdown` | 标题、段落、列表、引用、代码块、表格、分隔线 |

### 输出

- **Markdown（`.md`）**：标题、列表、表格和代码块都会重新输出成干净的结构化 Markdown，适合直接投喂大模型。
- **分块 JSON（`.json`）**：给 RAG / 知识库用的结构化结果，结构如下：

```json
{
  "format": "idiom-docminer",
  "version": 1,
  "title": "ai_notes",
  "source": {
    "filename": "ai_notes.docx",
    "format": "docx",
    "sha256": "<原始文件内容的 SHA-256>",
    "bytes": 37641
  },
  "stats": {"characters": 430, "blocks": 17, "headings": 5, "tables": 1,
            "sections": 4, "chunks": 5, "source_pages": null, "max_chars": 180},
  "warnings": [],
  "chunks": [
    {
      "id": "chunk-0001",
      "index": 0,
      "section": "一、人工智能的基本概念",
      "section_level": 1,
      "pages": [],
      "text": "人工智能研究如何让机器完成通常需要人类智能才能完成的任务……",
      "char_count": 43,
      "content_sha256": "de2fa5b2…"
    }
  ]
}
```

- `section` / `section_level`：这个文本块位于哪个标题章节，方便回答时附带来源标题。
- `pages`：PDF 块所在页码（其他格式为空列表）。
- `char_count` / `content_sha256`：每个块的长度与内容哈希，方便去重、增量更新和检查数据质量。
- 输出里只保存原始文件名，不写入本机绝对路径。

## 快速使用

当前目录已经准备好了 `.venv` 和示例文档。在项目文件夹打开 PowerShell：

```powershell
# 转换单个文档
.\.venv\Scripts\idiom-docminer.exe convert examples\ai_notes.docx -o output

# 转换整个文件夹（包括子文件夹），同时输出 Markdown 和 JSON
.\.venv\Scripts\idiom-docminer.exe convert examples -o output --max-chars 180

# 只输出分块 JSON，或者只输出 Markdown
.\.venv\Scripts\idiom-docminer.exe convert examples\demo_report.pdf -o output --format json
.\.venv\Scripts\idiom-docminer.exe convert examples\reading_notes.txt -o output --format md

# 查看帮助
.\.venv\Scripts\idiom-docminer.exe convert --help
```

不用入口脚本时也可以：

```powershell
.\.venv\Scripts\python.exe -m idiom_docminer convert examples -o output
```

### 参数

| 参数 | 说明 |
| --- | --- |
| `INPUT` | 单个支持的文档，或一个文件夹（递归查找支持的文件） |
| `-o, --output` | 输出文件夹，默认 `docminer-output` |
| `--format {both,md,json}` | 输出格式，默认 `both`（同时写 Markdown 和 JSON） |
| `--max-chars N` | 每个文本块最多字符数，范围 50–20000，默认 600 |
| `-q, --quiet` | 不打印成功明细 |

退出码：`0` 全部成功，`1` 有文件失败或没有可用输入，`2` 参数错误。
批量模式下单个损坏文件不会中断其他文件；隐藏目录、`__pycache__`、`.venv`、Word 临时文件 `~$*.docx` 和被转换的输出目录会自动跳过。

## 分块规则

1. **先按标题章节分**：一个文本块不会跨章节，`section` 记录所属标题。
2. **同一章节内按段落合并**：在不超过 `--max-chars` 的前提下把相邻段落合进同一个块。
3. **超长段落才切分**：优先在 `。！？；.!?;` 或换行处切开，其次找空白处，最后才硬切，尽量不把一句话从中间截断。
4. **块之间不重叠**，但每一块都保留完整的章节、页码和内容哈希，方便下游按章节补充上下文或合并检索结果。

这是为了保证**简单、可预测、方便阅读和调试**的初版策略；没有引入复杂的语义分块模型。

## 为什么是这个项目

创意方向参考了 GitHub 热榜上的 [opendatalab/MinerU](https://github.com/opendatalab/MinerU)：把复杂文档转换成适合大模型使用的 Markdown/JSON。本项目是从零实现的**简化原创 CLI 版本**：

- 面向个人学习与轻量文档，不包含 MinerU 的源码、模型或素材；
- 不依赖 GPU、深度学习模型或视觉语言模型；
- 不做 OCR：扫描版 PDF、图片内的文字暂时无法识别；
- 先聚焦“文字结构提取 + 段落感知分块 + 可追溯元数据”这三个 RAG 预处理核心问题。

和前两个个人项目相比，它既不是桌面图形界面，也不是网页，而是一个在终端/脚本中调用的开发者与效率工具。

## 演示输出

`examples/` 里有四份真实示例输入；`docs/demo-output/` 是对应的实际转换结果：

- [`examples/ai_notes.docx`](examples/ai_notes.docx) → [`docs/demo-output/ai_notes.md`](docs/demo-output/ai_notes.md) / [`ai_notes.json`](docs/demo-output/ai_notes.json)
- [`examples/demo_report.pdf`](examples/demo_report.pdf) → [`docs/demo-output/demo_report.md`](docs/demo-output/demo_report.md) / [`demo_report.json`](docs/demo-output/demo_report.json)
- [`examples/rag_learning.md`](examples/rag_learning.md) → [`docs/demo-output/rag_learning.md`](docs/demo-output/rag_learning.md)
- [`examples/reading_notes.txt`](examples/reading_notes.txt) → [`docs/demo-output/reading_notes.md`](docs/demo-output/reading_notes.md)

示例可以用 `scripts/make_examples.py` 重新生成；转换输出用上面的 `convert examples -o docs/demo-output --max-chars 180` 命令重新生成。

## 项目结构

```text
idiom-docminer/
├─ src/idiom_docminer/
│  ├─ parsers.py      DOCX / PDF / TXT / Markdown 解析为统一的文字块
│  ├─ models.py       Block、Section、ParsedDocument 数据模型与错误类型
│  ├─ markdown.py     文字块渲染为干净的 Markdown
│  ├─ chunker.py      按标题/段落/长度边界切分文本块并计算哈希
│  ├─ converter.py    单文件转换流程、统计信息与 JSON 输出
│  └─ cli.py          命令行参数、批量递归、进度与错误处理
├─ tests/             47 项 pytest 测试
├─ examples/          四份各类输入样例
├─ docs/demo-output/  实际转换输出
├─ scripts/make_examples.py
├─ pyproject.toml / requirements.txt
└─ README.md / LICENSE
```

### 可重新搭建

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PYTHONPATH = "$PWD\src"
.\.venv\Scripts\python.exe -m idiom_docminer --version
```

要注册 `idiom-docminer` 命令入口，可额外执行 `.\.venv\Scripts\python.exe -m pip install -e .`。

## 自动测试

```powershell
.\.venv\Scripts\python.exe -m pytest
```

本次结果：**47 passed**。覆盖：

- TXT（UTF-8 / BOM / GB18030）、Markdown、DOCX、PDF 四种解析器和各自的边界情况；
- 标题/列表/表格/引用/代码块提取，DOCX 图片跳过提示；
- 空白 PDF、加密 PDF、损坏文件、缺失文件、不支持格式的友好报错；
- 分块不跨章节、不超 `max_chars`、超长句按标点切分、页码保留、哈希稳定；
- Markdown 输入不覆盖原文件；
- 单文件 CLI、批量递归、失败不影响其他文件、安静模式、无效参数；
- 真正启动子进程测试 `python -m idiom_docminer` 入口。

## 已知限制

- 不执行 OCR：扫描 PDF 或纯图片 PDF 没有可提取文字时会报错并提示需要 OCR。
- 只支持现代 Word `.docx`，不支持旧版 `.doc`；不保留图片、公式、批注、修订、字体样式。
- PDF 的标题布局无法可靠推断，统一按页面段落输出；`pypdf` 对不同排版 PDF 的提取质量取决于原 PDF 的文字层。
- 没有语义分块、向量化或 LLM 问答；它负责 RAG 之前的**文档清洗与切块**，不替代向量数据库或模型。
- 没有 GUI 或 Web 界面，定位是命令行/脚本工具。

## 许可证

本项目代码采用 MIT 许可证，见 [LICENSE](LICENSE)。主要依赖：`python-docx`（MIT）、`pypdf`（BSD-3-Clause）；测试使用 `pytest`（MIT）与 `reportlab`（BSD）。
