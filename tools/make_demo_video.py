#!/usr/bin/env python3
"""Build the EPRJ Doctor demo video from deterministic, reproducible slides.

Usage: python tools/make_demo_video.py [output_dir]

Requires Pillow (used by the project's own tooling only) and a modern
ffmpeg (imageio-ffmpeg is convenient on Windows).  The content is taken
from the real CLI output checked in the test suite.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
BG = (8, 13, 24)
PANEL = (15, 23, 38)
PANEL2 = (18, 30, 48)
BORDER = (40, 59, 82)
FG = (231, 238, 248)
MUTED = (132, 151, 174)
CYAN = (80, 220, 200)
GREEN = (93, 220, 148)
AMBER = (249, 200, 90)
RED = (255, 115, 125)
BLUE = (115, 180, 255)

FONT_DIR = Path("C:/Windows/Fonts")
CJK = str(FONT_DIR / "msyh.ttc")
CJK_B = str(FONT_DIR / "msyhbd.ttc")
MONO = str(FONT_DIR / "consola.ttf")
MONO_B = str(FONT_DIR / "consolab.ttf")

_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def f(size: int, bold: bool = False, mono: bool = False):
    key = (CJK_B if bold else CJK if not mono else MONO_B if bold else MONO, size)
    if key not in _cache:
        _cache[key] = ImageFont.truetype(key[0], size)
    return _cache[key]


def tw(draw: ImageDraw.ImageDraw, text: str, font) -> float:
    return draw.textlength(text, font=font)


def line(draw, x, y, text, font, fill=FG):
    draw.text((x, y), text, font=font, fill=fill, anchor="la")


def wrapped(draw, text: str, font, max_width: int) -> list[str]:
    """Greedy wrap that works for CJK as well as ASCII."""
    out, cur = [], ""
    for ch in text:
        if ch == "\n":
            out.append(cur)
            cur = ""
            continue
        if tw(draw, cur + ch, font) > max_width and cur:
            out.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        out.append(cur)
    return out or [""]


def base(page: int, chapter: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    # subtle grid
    for gx in range(0, W, 80):
        d.line([(gx, 0), (gx, H)], fill=(12, 20, 34), width=1)
    for gy in range(0, H, 80):
        d.line([(0, gy), (W, gy)], fill=(12, 20, 34), width=1)
    d.rectangle([0, 0, W, 8], fill=CYAN)
    line(d, 92, 42, "EPRJ Doctor", f(28, True), CYAN)
    line(d, 330, 44, "—  EasyEDA Pro .eprj3 health check", f(26, mono=True), MUTED)
    right = f"#嘉立创EDA AI生态热身赛 · {chapter}"
    line(d, W - 92 - tw(d, right, f(26)), 44, right, f(26), MUTED)
    d.line([(92, H - 70), (W - 92, H - 70)], fill=BORDER, width=1)
    line(d, 92, H - 52, "github.com/qaq1986/eprj-doctor", f(24, mono=True), MUTED)
    page_s = f"{page:02d}"
    line(d, W - 92 - tw(d, page_s, f(24, mono=True)), H - 52, page_s, f(24, mono=True), MUTED)
    return img, d


def heading(d, text: str, y: int = 128, size: int = 64, color: str = FG) -> None:
    line(d, 92, y, text, f(size, True), color)


def panel(d, x0, y0, x1, y1, fill=PANEL, outline=BORDER, radius=22, width=2):
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill, outline=outline, width=width)


def terminal(d, x0, y0, x1, y1, title: str, rows: list[tuple[str, tuple[int, int, int]]], size: int = 34):
    panel(d, x0, y0, x1, y1, fill=PANEL)
    d.ellipse([x0 + 28, y0 + 26, x0 + 46, y0 + 44], fill=(255, 95, 86))
    d.ellipse([x0 + 60, y0 + 26, x0 + 78, y0 + 44], fill=(255, 189, 46))
    d.ellipse([x0 + 92, y0 + 26, x0 + 110, y0 + 44], fill=(39, 201, 63))
    line(d, x0 + 140, y0 + 16, title, f(28), MUTED)
    d.line([(x0, y0 + 68), (x1, y0 + 68)], fill=BORDER, width=1)
    yy = y0 + 95
    for text, color in rows:
        fs = f(size) if any(ord(c) > 0x2E80 for c in text) else f(size, mono=True)
        # wrap long lines
        for part in wrapped(d, text, fs, x1 - x0 - 70):
            line(d, x0 + 34, yy, part, fs, color)
            yy += size + 20
    return yy


def chip(d, x, y, text, fill=BORDER, fg=FG, size=26):
    w = int(tw(d, text, f(size)) + 38)
    d.rounded_rectangle([x, y, x + w, y + 50], radius=14, fill=fill)
    line(d, x + 19, y + 9, text, f(size), fg)
    return x + w


def slide1():
    img, d = base(1, "工具生态赛道")
    line(d, 92, 300, "EPRJ Doctor", f(160, True), FG)
    line(d, 98, 505, "嘉立创EDA .eprj3 工程体检与增量审阅工具", f(58, True), CYAN)
    line(d, 98, 605, "给 AI 生成的硬件工程，一把 10 秒内能问完的体检尺。", f(36), MUTED)
    y = 720
    chip(d, 98, y, "  #嘉立创EDA AI生态热身赛  ", PANEL2, CYAN, 30)
    chip(d, 98, y + 70, "  纯本地 · 只读 · 零第三方依赖 · Python 3.10+  ", PANEL2, FG, 27)
    line(d, 98, 930, "github.com/qaq1986/eprj-doctor", f(40, mono=True), BLUE)
    return img, 7


def slide2():
    img, d = base(2, "问题")
    heading(d, "能打开，不代表没改坏。")
    line(d, 96, 220, "AI 可以生成整页原理图 —— 但一次小改动，也可能悄悄留下这些坑：", f(34), MUTED)
    items = [
        ("01", "重复位号", "同一张原理图里出现两个 R1，BOM 与装配无法区分。", RED),
        ("02", "悬空引用", "LINE.lineGroup 指向已不存在的 WIRE；ATTR.parentId 指向空。", AMBER),
        ("03", "坏日志 / 引用失效", "日志行 JSON 损坏，或 Symbol / Device 引用找不到对应文档。", CYAN),
        ("04", "改版不透明", "raw log 只追加不删除：究竟哪些元件、导线被改了？", BLUE),
    ]
    y = 292
    for num, title, desc, color in items:
        panel(d, 96, y, 1824, y + 132)
        line(d, 120, y + 28, num, f(46, True, True), color)
        line(d, 250, y + 16, title, f(40, True), FG)
        line(d, 250, y + 74, desc, f(30), MUTED)
        y += 148
    line(d, 98, 920, "EPRJ Doctor：在提交给嘉立创EDA 之前，先把可机械核验的事核验掉。", f(30), CYAN)
    return img, 10


def slide3():
    img, d = base(3, "一条命令")
    heading(d, "一条命令，先做体检")
    rows = [
        ("$ python -m eprj_doctor check tests/fixtures/official-example", CYAN),
        ("", FG),
        ("EPRJ Doctor 0.1.0 — eprj3-example", FG),
        ("7 files · 69 documents · 21 schematic components · 6 wire groups · 24 wire segments", MUTED),
        ("RESULT 0 error(s), 0 warning(s)", GREEN),
        ("", FG),
        ("$ echo $LASTEXITCODE", CYAN),
        ("0", GREEN),
    ]
    terminal(d, 96, 250, 1824, 800, "PowerShell — EPRJ Doctor", rows, 33)
    chip(d, 96, 830, "  官方 eprj3-example  ·  只读检查  ·  退出码 0  ", PANEL2, GREEN, 28)
    chip(d, 840, 830, "  10 条结构规则  ", PANEL2, FG, 28)
    chip(d, 1130, 830, "  JSON + Markdown 报告  ", PANEL2, FG, 28)
    line(d, 96, 920, "> 规则覆盖：日志一致性、引用、位号、导线组；不是 DRC 的替代品。", f(30), MUTED)
    return img, 12


def slide4():
    img, d = base(4, "发现的第一个坏例")
    heading(d, "同一套规则，真的会抓到 AI 改版的错", size=60)
    rows = [
        ("$ python examples/demo.py   # 在临时副本上把 R2 改成 R1", CYAN),
        ("", FG),
        ("EPRJ Doctor 0.1.0 — eprj3-example", FG),
        ("RESULT 1 error(s), 0 warning(s)", RED),
        ("[ERROR] EPRJ006 位号 'R1' 出现 2 次：", RED),
        ("    sch/Schematic1/P1.esch2 (sch/Schematic1/P1.esch2:342)", MUTED),
        ("", FG),
        ("$ echo $LASTEXITCODE", CYAN),
        ("1", RED),
    ]
    terminal(d, 96, 245, 1824, 860, "PowerShell — demo", rows, 33)
    line(d, 96, 900, "非零退出码 → CI / AI Agent 可以在提交前立即停下、回滚或修复。", f(33, True), AMBER)
    line(d, 96, 956, "规则：EPRJ006 重复位号  ·  每个 finding 都带 file / line / object_id / hint。", f(29), MUTED)
    return img, 12


def slide5():
    img, d = base(5, "语义 diff")
    heading(d, "增量审阅：改了什么，一目了然")
    rows = [
        ("$ python -m eprj_doctor diff old/ new/", CYAN),
        ("", FG),
        ("components: +1 -1 ~0; wire pages changed: 0", FG),
        ("+ R2X  (sch/Schematic1/P1.esch2)", GREEN),
        ("- R2   (sch/Schematic1/P1.esch2)", RED),
        ("", FG),
        ("# 测试案例 5 还验证了导线几何变更：", MUTED),
        ("# wire pages changed: 1   added_segments: 1   removed_segments: 1", MUTED),
    ]
    terminal(d, 96, 245, 1824, 810, "PowerShell — semantic diff", rows, 33)
    line(d, 96, 842, "比较最终一致的工程状态，而不是原始追加日志。", f(34, True), CYAN)
    line(d, 96, 900, "+ 新增 / - 删除 / ~ 修改：位号、symbol、device、x / y / rotation；导线按页归一化比较。", f(29), MUTED)
    return img, 12


def slide6():
    img, d = base(6, "规则与接口")
    heading(d, "10 条规则 · 两种报告 · 一个退出码")
    rules = [
        ("EPRJ001", "损坏日志行"), ("EPRJ002", "缺索引"), ("EPRJ003", "悬空 lineGroup"),
        ("EPRJ004", "空导线组"), ("EPRJ005", "悬空 parentId"), ("EPRJ006", "重复位号"),
        ("EPRJ007", "占位位号"), ("EPRJ008", "缺 Designator"), ("EPRJ009", "Symbol 引用失效"),
        ("EPRJ010", "Device 引用失效"),
    ]
    for i, (code, title) in enumerate(rules):
        col, row = i % 2, i // 2
        x = 96 + col * 864
        y = 250 + row * 108
        panel(d, x, y, x + 830, y + 88, fill=PANEL)
        line(d, x + 24, y + 20, code, f(32, True, True), CYAN)
        line(d, x + 210, y + 20, title, f(32), FG)
        sev = "error" if code in ("EPRJ001", "EPRJ003", "EPRJ005", "EPRJ006", "EPRJ009", "EPRJ010") else "warning"
        line(d, x + 690, y + 24, sev, f(26, mono=True), RED if sev == "error" else AMBER)
    y = 845
    line(d, 96, y, "python -m eprj_doctor check <path> --json        # 机器可读", f(31), CYAN)
    line(d, 96, y + 52, "python -m eprj_doctor check <path> --out report.md   # 人可读", f(31), CYAN)
    line(d, 96, y + 104, "退出码 0 / 1 / 2 / 3   ·   --fail-on warning 更严格   ·   --explain 可选 LLM 解释", f(29), MUTED)
    return img, 12


def slide7():
    img, d = base(7, "可复现")
    heading(d, "可复现：5 个场景 + 8 个测试")
    rows = [
        ("$ python -m unittest discover -s tests -v", CYAN),
        ("test_case1_official_example_is_clean ... ok", GREEN),
        ("test_case2_duplicate_designator ... ok", GREEN),
        ("test_case3_deleted_wire_group ... ok", GREEN),
        ("test_case4_corrupted_line ... ok", GREEN),
        ("test_case5_semantic_diff ... ok", GREEN),
        ("...", MUTED),
        ("Ran 8 tests in 1.3s", FG),
        ("OK", GREEN),
    ]
    terminal(d, 96, 240, 1824, 820, "PowerShell — tests", rows, 31)
    chip(d, 96, 850, "  GitHub Actions: success  ", PANEL2, GREEN, 28)
    chip(d, 580, 850, "  官方示例 69 文档 / 21 元件  ", PANEL2, FG, 28)
    line(d, 96, 925, "可选 --explain：OpenAI 兼容 chat/completions（DeepSeek 默认）；无 Key 时核心检查照常工作。", f(29), MUTED)
    return img, 12


def slide8():
    img, d = base(8, "谢谢")
    line(d, 96, 290, "让每一次 AI 改版", f(92, True), FG)
    line(d, 96, 410, "都可被验证。", f(92, True), CYAN)
    line(d, 100, 560, "EPRJ Doctor — 开源、只读、本地优先的 .eprj3 工程体检器", f(42), FG)
    line(d, 100, 650, "github.com/qaq1986/eprj-doctor", f(52, mono=True), BLUE)
    chip(d, 100, 760, "  #嘉立创EDA AI生态热身赛  ", PANEL2, CYAN, 32)
    chip(d, 100, 832, "  工具生态赛道  ", PANEL2, FG, 30)
    line(d, 100, 930, "视频中的命令与输出来自真实运行；代码、测试与验收表均在仓库中。", f(29), MUTED)
    return img, 7


def main(out_dir: str | None = None) -> int:
    out = Path(out_dir or (Path(__file__).resolve().parent.parent / "docs"))
    out.mkdir(parents=True, exist_ok=True)
    slides = [slide1(), slide2(), slide3(), slide4(), slide5(), slide6(), slide7(), slide8()]
    tmp = Path(tempfile.mkdtemp(prefix="eprj-doctor-video-"))
    concat = []
    for i, (img, dur) in enumerate(slides, 1):
        p = tmp / f"slide{i:02d}.png"
        img.save(p, optimize=True)
        concat.append(f"file '{p.as_posix()}'\nduration {dur}\n")
    concat_txt = tmp / "concat.txt"
    concat_txt.write_text("".join(concat), encoding="utf-8")
    # imageio-ffmpeg gives a modern ffmpeg on Windows (the system one may be old).
    try:
        sys.path.insert(0, r"C:\Users\pc\Desktop\文档\output\earning\pytools")
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg not found")
    video = out / "demo.mp4"
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0",
        "-i", str(concat_txt), "-vf", "fps=30,format=yuv420p", "-c:v", "libx264",
        "-crf", "20", "-preset", "medium", "-movflags", "+faststart", str(video),
    ]
    print("running ffmpeg ...")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-2000:])
        raise SystemExit(r.returncode)
    slides[0][0].save(out / "demo-cover.png", optimize=True)
    print("wrote", video, video.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else None))
