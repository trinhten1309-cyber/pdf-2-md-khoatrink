"""Bước 3c – Kiểm tra tự động kết quả chuyển đổi.

- HTML: phân tích bằng lxml + kiểm tra cân thẻ, không dòng trống, không <script>.
- Mermaid: `mmdc` (@mermaid-js/mermaid-cli) nếu có; nếu không thì kiểm tra cú pháp cơ bản.
- LaTeX: KaTeX qua Node (`npm i katex`) nếu có; nếu không thì kiểm tra cặp ngoặc, \\begin/\\end.

Mỗi hàm trả `(ok, thông_báo_lỗi, phương_pháp)`.
"""
from __future__ import annotations

import functools
import json
import os
import re
import shutil
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path

VOID_TAGS = {"br", "hr", "img", "col", "wbr", "input", "meta", "link", "source", "area", "base"}
OPTIONAL_CLOSE = {"p", "li", "td", "th", "tr", "thead", "tbody", "tfoot", "option", "dt", "dd"}
FORBIDDEN_TAGS = {"script", "style", "iframe", "object", "embed"}

Result = tuple[bool, str, str]


class _Balance(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.errors: list[str] = []
        self.tags: set[str] = set()

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        if tag in FORBIDDEN_TAGS:
            self.errors.append(f"không được dùng <{tag}>")
        for name, _ in attrs:
            if name.lower().startswith("on"):
                self.errors.append(f"không được dùng thuộc tính {name}")
        if tag not in VOID_TAGS:
            self.stack.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.tags.add(tag)

    def handle_endtag(self, tag):
        if tag in VOID_TAGS:
            return
        if tag not in self.stack:
            self.errors.append(f"thẻ đóng </{tag}> không có thẻ mở")
            return
        while self.stack:
            top = self.stack.pop()
            if top == tag:
                return
            if top not in OPTIONAL_CLOSE:
                self.errors.append(f"thẻ <{top}> chưa đóng trước </{tag}>")


def validate_html(html: str, require: str | None = None) -> Result:
    if not html.strip():
        return False, "HTML rỗng", "lxml"
    if re.search(r"\n[ \t]*\n", html.strip()):
        return False, "HTML có dòng trống (làm hỏng hiển thị trong Obsidian)", "lxml"
    p = _Balance()
    p.feed(html)
    p.close()
    unclosed = [t for t in p.stack if t not in OPTIONAL_CLOSE]
    if unclosed:
        p.errors.append(f"thẻ chưa đóng: {unclosed}")
    if require and require not in p.tags:
        p.errors.append(f"thiếu thẻ <{require}>")
    try:
        import lxml.html
        lxml.html.fragments_fromstring(html)
    except Exception as exc:  # noqa: BLE001
        p.errors.append(f"lxml không đọc được: {exc}")
    if p.errors:
        return False, "; ".join(dict.fromkeys(p.errors)), "lxml"
    return True, "", "lxml"


MERMAID_TYPES = ("flowchart", "graph", "sequenceDiagram", "classDiagram", "stateDiagram",
                 "stateDiagram-v2", "erDiagram", "gantt", "pie", "mindmap", "timeline",
                 "journey", "quadrantChart", "xychart-beta", "block-beta", "sankey-beta")


def _balanced(text: str, pairs: dict[str, str]) -> str | None:
    stack: list[str] = []
    inv = {v: k for k, v in pairs.items()}
    in_quote = False
    for ch in text:
        if ch == '"':
            in_quote = not in_quote
            continue
        if in_quote:
            continue
        if ch in pairs:
            stack.append(ch)
        elif ch in inv:
            if not stack or stack[-1] != inv[ch]:
                return f"dấu {ch} không khớp"
            stack.pop()
    if in_quote:
        return "dấu ngoặc kép chưa đóng"
    return f"dấu {stack[-1]} chưa đóng" if stack else None


_MMDC_BROKEN: list[str] = []  # lý do mmdc không chạy được trong môi trường này (lỗi trình duyệt…)
_ENV_ERRORS = ("Failed to launch the browser", "Could not find Chrome", "Could not find expected browser",
               "error while loading shared libraries", "ENOENT")


def _mmdc() -> str | None:
    if _MMDC_BROKEN or os.environ.get("PDF2MD_MMDC", "").lower() == "none":
        return None
    return os.environ.get("PDF2MD_MMDC") or shutil.which("mmdc")


_mmdc.cache_clear = _MMDC_BROKEN.clear  # type: ignore[attr-defined]  # test đặt lại trạng thái


def validate_mermaid(code: str) -> Result:
    code = code.strip()
    first = code.splitlines()[0].strip() if code else ""
    if not first.startswith(MERMAID_TYPES):
        return False, f"dòng đầu phải là loại sơ đồ Mermaid (vd 'flowchart TD'), nhận được {first!r}", "basic"
    err = _balanced(code, {"[": "]", "(": ")", "{": "}"})
    if err:
        return False, err, "basic"
    exe = _mmdc()
    if not exe:
        return True, "", "basic"
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / "d.mmd", Path(tmp) / "d.svg"
        src.write_text(code, encoding="utf-8")
        cmd = [exe, "-i", str(src), "-o", str(dst), "-q"]
        cfg = os.environ.get("PDF2MD_PUPPETEER_CONFIG")
        if cfg:
            cmd += ["-p", cfg]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired:
            return False, "mmdc quá thời gian", "mmdc"
        if r.returncode != 0 or not dst.exists():
            text = (r.stderr or r.stdout).strip()
            if any(e in text for e in _ENV_ERRORS):
                # Lỗi môi trường, không phải lỗi sơ đồ: bỏ mmdc cho cả lượt chạy, dùng kiểm tra cơ bản.
                _MMDC_BROKEN.append(text[:200])
                print(f"mmdc không chạy được ({text[:120]!r}) → chỉ kiểm tra cú pháp cơ bản", flush=True)
                return True, "", "basic"
            msg = text.splitlines()
            return False, " ".join(msg[:3])[:400] or "mmdc lỗi", "mmdc"
    return True, "", "mmdc"


_KATEX_JS = Path(__file__).with_name("katex_check.js")


def _node_env() -> dict:
    """NODE_PATH trỏ tới node_modules có katex (PDF2MD_NODE_DIR hoặc npm root -g)."""
    env = dict(os.environ)
    paths = []
    if os.environ.get("PDF2MD_NODE_DIR"):
        paths.append(str(Path(os.environ["PDF2MD_NODE_DIR"]) / "node_modules"))
    npm = shutil.which("npm")
    if npm:
        r = subprocess.run([npm, "root", "-g"], capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            paths.append(r.stdout.strip())
    if env.get("NODE_PATH"):
        paths.append(env["NODE_PATH"])
    env["NODE_PATH"] = os.pathsep.join(paths)
    return env


@functools.lru_cache(maxsize=1)
def _katex_available() -> bool:
    node = shutil.which("node")
    if not node:
        return False
    r = subprocess.run([node, "-e", "require('katex')"], capture_output=True, text=True, env=_node_env())
    return r.returncode == 0


def validate_latex(code: str) -> Result:
    code = code.strip().strip("$").strip()
    if not code:
        return False, "LaTeX rỗng", "basic"
    err = _balanced(code.replace("\\{", "").replace("\\}", ""), {"{": "}"})
    if err:
        return False, err, "basic"
    begins = re.findall(r"\\begin\{(\w+\*?)\}", code)
    ends = re.findall(r"\\end\{(\w+\*?)\}", code)
    if begins != list(reversed(ends)) and sorted(begins) != sorted(ends):
        return False, f"\\begin/\\end không khớp: {begins} / {ends}", "basic"
    if not _katex_available():
        return True, "", "basic"
    r = subprocess.run(["node", str(_KATEX_JS)], input=json.dumps({"tex": code}),
                       capture_output=True, text=True, timeout=30, env=_node_env())
    if r.returncode != 0:
        return False, (r.stdout or r.stderr).strip()[:400], "katex"
    return True, "", "katex"


def validate_callout(md: str) -> Result:
    lines = [ln for ln in md.strip().splitlines()]
    if not lines or not re.match(r"^>\s*\[!\w+\]", lines[0]):
        return False, "dòng đầu phải là '> [!note] Tiêu đề'", "basic"
    bad = [i + 1 for i, ln in enumerate(lines) if not ln.startswith(">")]
    if bad:
        return False, f"các dòng {bad[:5]} không bắt đầu bằng '>'", "basic"
    return True, "", "basic"


def validate(fmt: str, content: str, kind: str | None = None) -> Result:
    if fmt == "html":
        return validate_html(content, require="table" if kind in ("table", "chart") else None)
    if fmt == "mermaid":
        return validate_mermaid(content)
    if fmt == "latex":
        return validate_latex(content)
    if fmt == "callout":
        return validate_callout(content)
    return False, f"định dạng không hỗ trợ: {fmt!r}", "basic"
