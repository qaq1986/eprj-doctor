# EPRJ Doctor

![tests](https://github.com/qaq1986/eprj-doctor/actions/workflows/test.yml/badge.svg)

**嘉立创EDA 专业版 `.eprj3` 工程体检与增量审阅工具**

`#嘉立创EDA AI生态热身赛`

> 参赛项目：AI 驱动硬件开发工具生态热身赛 · 工具生态赛道（插件 / CLI / SDK / 脚本）

## 要解决的问题

用 AI 生成或修改嘉立创EDA专业版工程时，最常见的安全感缺口不是“文件能不能打开”，而是：

- 导线是不是悬空了？删除导线时是不是留下了悬空引用？
- 两个元件是不是用了同一个位号（例如两个 R1）？
- 元件的符号、器件引用还在不在？
- 一次自动改版之后，哪些元件被增删或改动，哪些页的导线几何变了？
- 日志里有没有损坏的记录？

这些问题通常在打开 GUI 之后才被发现，或者在导出制造文件之后才暴露。**EPRJ Doctor** 希望在提交给嘉立创EDA 之前，用一条命令完成本地、离线、可重复的工程体检，并把结果变成机器可读的 JSON 和可读的 Markdown 报告。

## 快速开始

只需要 Python 3.10+，核心检查**零第三方依赖**，全程只读，不修改工程。

```bash
python -m eprj_doctor check path/to/MyProject
python -m eprj_doctor check path/to/MyProject --json --out report.json
python -m eprj_doctor check path/to/MyProject --out report.md
```

官方示例工程（随本仓库作为只读 fixture）：

```text
EPRJ Doctor 0.1.0 — eprj3-example
7 files · 69 documents · 21 schematic components · 6 wire groups · 24 wire segments
RESULT 0 error(s), 0 warning(s)
```

退出码：`0` 无 error（默认阈值），`1` 存在 error，`2` 路径/参数错误，`3` 可选的 AI 解释调用失败。CI 里可用 `--fail-on warning` 更严格，或用 `--fail-on never` 只生成报告。

### 可选：联动嘉立创EDA 官方 format.validate

```bash
python -m eprj_doctor check path/to/MyProject --official
python -m eprj_doctor check path/to/MyProject --official --official-lenient
```

本机装有嘉立创EDA专业版 CLI（`lceda-pro`，4.1.70+）时可加 `--official`：它会逐个调用官方
`format validate --file`，把官方的 error / warning / hint 合并进 JSON 与 Markdown 报告，并把
官方 error 计入退出码。`--official-lenient` 会把“旧工程缺新必填字段”降级为 warning。
该开关默认关闭，所以 CI 或没装 EDA 的机器上核心检查不受影响。

**两类检查是分层的**：本工具自有的 10 条规则在官方 eprj3-example 上是 0 error；
而本机 4.1.128 的官方 validator 对同一个旧示例仍报 43 error / 7 warning（多为旧 schema
缺字段、缺 BLOB 图片等）；加 `--official --official-lenient` 后仍有 5 error / 45 warning。
报告会分开呈现这两类结果，不会把“自有规则通过”说成“官方 schema 通过”。

## 演示视频

[![EPRJ Doctor demo cover](docs/demo-cover.png)](docs/demo.mp4)

89 秒演示：[docs/demo.mp4](docs/demo.mp4)（1920×1080，H.264，约 1.7 MB）。
也可以从 [GitHub Release v0.1.0](https://github.com/qaq1986/eprj-doctor/releases/download/v0.1.0/demo.mp4) 直接下载。
视频里的命令与输出来自真实运行；想自己复现，执行 `python examples/demo.py`。

复现视频（需要 Pillow 与本地 ffmpeg；本机使用 imageio-ffmpeg 提供的 ffmpeg）：

```bash
python tools/make_demo_video.py
```

## 检查规则（v0.1）

| 规则 | 级别 | 说明 |
|---|---|---|
| EPRJ001 | error | 损坏的日志行（缺少 `||`、JSON 解析失败等） |
| EPRJ002 | warning | 缺少 `.eprj3` 索引 / format 不是 folder |
| EPRJ003 | error | `LINE.lineGroup` 指向不存在的 `WIRE` |
| EPRJ004 | warning | `WIRE` 没有任何成员 `LINE` |
| EPRJ005 | error | `parentId` 在本文档中不存在（悬空父引用） |
| EPRJ006 | error | 跨图页的重复位号（如两个 `R1`） |
| EPRJ007 | warning | 占位位号（如 `R?`） |
| EPRJ008 | warning | 非电源符号/图框的元件没有 `Designator` 属性 |
| EPRJ009 | error | `COMPONENT.Symbol` 找不到对应 SYMBOL 文档 |
| EPRJ010 | error | `COMPONENT.Device` 找不到对应 DEVICE 文档 |

每条发现都带 `code / severity / message / file / line / object_id / hint`，可直接被脚本或 AI Agent 消费。

## 语义化增量审阅

```bash
python -m eprj_doctor diff old_project new_project
python -m eprj_doctor diff old_project new_project --json
```

比较的是**最终一致的工程状态**，而不是原始日志行：

- 新增 / 删除 / 修改的元件（位号变化会体现为删除 + 新增）；
- 元件属性变化（symbol、device、value、x、y、rotation）；
- 每页导线几何的变化（按归一化线段集合比较，输出新增/删除了多少段）。

## 可选的 AI 解释（--explain）

核心检查永远离线。只有显式加 `--explain` 时才会调用 OpenAI 兼容的 chat completions 接口：

```bash
export EPRJ_DOCTOR_API_KEY=...             # PowerShell: $env:EPRJ_DOCTOR_API_KEY="..."
python -m eprj_doctor check path/to/MyProject --explain --model deepseek-chat
# 或对已有 JSON 报告：
python -m eprj_doctor check path/to/MyProject --json --out report.json
python -m eprj_doctor explain report.json --base-url https://api.deepseek.com --model deepseek-chat
```

`--base-url` 默认 `https://api.deepseek.com`；任何兼容 OpenAI `/chat/completions` 的服务都可以用 `--base-url` 指定。没有 Key 时 `--explain` 会给出明确提示并返回 3，不影响 `check`。

## 可复现测试

```bash
python -m unittest discover -s tests -v
```

测试覆盖 5 个可运行场景 + 1 个本地 mock 的模型接口形状测试；若本机装了 lceda-pro，还会运行 2 个官方 validator 联动测试（CI 中自动跳过）：

1. `test_case1_official_example_is_clean` — 官方 eprj3-example（只读 fixture）→ 无发现。
2. `test_case2_duplicate_designator` — 把 R2 改成 R1 → 报 `EPRJ006`。
3. `test_case3_deleted_wire_group` — 将 WIRE 写为空载荷（删除）→ 报 `EPRJ003`。
4. `test_case4_corrupted_line` — 追加坏行 → 报 `EPRJ001`。
5. `test_case5_semantic_diff` — 位号 R2→R2X + 改一段导线 → diff 报告新增/删除元件与导线变化。
6. `test_openai_compatible_request_shape` — 本地 HTTP mock 验证 `/chat/completions` 请求形状。
7. `test_official_format_validate_bridge` — 用本机官方 CLI 验证示例 7 个源文件，确认问题带 file/line 回填（无 CLI 时 skipped）。
8. `test_cli_official_flag_attaches_report` — 验证 `--official --official-lenient --json` 输出 `official_validation` 且官方 error 计入退出码（无 CLI 时 skipped）。

详见 [tests/fixtures/README.md](tests/fixtures/README.md)、[目标验收表.md](目标验收表.md) 和 [docs/SUBMISSION.md](docs/SUBMISSION.md)。

## 设计要点

- **只读**：从不写入被检查的工程。
- **最终一致性**：`ticket` 更大的记录胜出；同 ticket 时文档头 `client` 更大者胜；空载荷为 tombstone（删除）。
- **多文档日志**：一个 `.esch2` 可以包含 SYMBOL、FOOTPRINT、DEVICE、SCH_PAGE 等多个 DOCHEAD 文档；按文档隔离引用空间。
- **不依赖 GUI / 不上传私有工程**：适合放在 CI 或 AI Agent 的“生成 → 检查 → 修复”回环里。
- **诚实的边界**：这是静态结构规则检查，不是 DRC 的替代品；目前不做完整的引脚级网络提取和电气验证。

## 当前状态

- 2026-12-15：提交报名立项（等待审核）；实现解析器、10 条结构规则、JSON/Markdown 报告、语义 diff、可选 AI 解释层、官方 `format.validate` 联动和可复现测试；录好 89 秒演示视频。本机 10 个测试全部通过（CI 无 lceda-pro，自动跳过 2 个官方联动测试）。
- 待完成：提交作品、根据评审反馈迭代；补充更丰富的样例行与文档。
- 许可证：[MIT](LICENSE)
