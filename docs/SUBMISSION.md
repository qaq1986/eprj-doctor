# 提交信息（草稿）

- 项目名称：EPRJ Doctor：嘉立创EDA 工程体检与增量审阅工具
- 赛道：工具生态赛道（插件 / CLI / SDK / 脚本）
- GitHub 仓库：https://github.com/qaq1986/eprj-doctor
- 演示视频：https://github.com/qaq1986/eprj-doctor/releases/download/v0.1.0/demo.mp4
- GitHub Release：https://github.com/qaq1986/eprj-doctor/releases/tag/v0.1.0
- 视频封面：https://github.com/qaq1986/eprj-doctor/raw/main/docs/demo-cover.png
- 参赛话题：`#嘉立创EDA AI生态热身赛`
- 立项状态：2026-12-15 审核通过
- 作品提交：2026-12-15 22:24 已提交（GitHub URL / 视频 URL / 立项目标完成情况简述），页面显示「作品审核中」

## 一句话介绍

EPRJ Doctor 是给 AI 生成/修改的嘉立创EDA `.eprj3` 工程用的一把“体检尺”：离线读取工程，检查结构、引用、位号与导线组问题，给出 JSON + Markdown 报告；并能语义化对比两个版本，告诉你在一次 AI 改版前后到底改了什么。

## 对照立项目标的完成情况

| 立项目标 | 完成情况 | 证据 |
|---|---|---|
| 读取 `.eprj3` | 完成 | `eprj_doctor/parser.py`；官方 eprj3-example 的 69 个文档 / 21 个原理图元件解析成功 |
| 结构体检 | 完成 10 条规则 | `eprj_doctor/rules.py`；`tests/test_eprj_doctor.py` |
| 语义 diff | 完成 | `eprj_doctor/diff.py`；案例 5 |
| JSON + Markdown 报告 | 完成 | `--json`, `--out report.md` |
| ≥3 个可运行测试 | 完成；本机 10 个 unittest 全过（CI 无 lceda-pro 时 8 过、2 个官方联动自动跳过） | `python -m unittest discover -s tests -v` |
| 可选 AI 解释 | 已实现，本地 mock 验证协议；未使用真实 Key 调用 | `eprj_doctor/explain.py`, `test_openai_compatible_request_shape` |
| 演示视频 | 完成（89 秒，1080p） | `docs/demo.mp4` |
| 官方 format.validate 联动（可选） | 完成；`--official` / `--official-lenient` | `eprj_doctor/official.py`；本机 2 个联动测试通过 |

## 复现命令

```bash
python -m unittest discover -s tests -v
python -m eprj_doctor check tests/fixtures/official-example
python examples/demo.py
```

## 现有限制（如实说明）

- 只处理 `.eprj3`，不读取 `.eprj2` / `.epro2` 旧格式。
- 做的是结构/引用/位号/导线组层面的静态规则检查，**不做完整的引脚级电气连接提取**，不能替代嘉立创EDA DRC 与电气验证。
- 可选 `--explain` 的协议已用本地 mock 验证，但还没有在真实模型厂商上跑过计费调用。
- 因此提交表单的「已验证的全球模型厂商」栏留空，不冒充实测厂商。
- 官方示例只作为只读 fixture；所有变异测试都在临时副本上进行。
