"""答案抽取、规范化与等价判定，六种方法共用。"""

import math
import re

from sympy import simplify
from sympy.parsing.latex import parse_latex

_BOXED = re.compile(r"\\boxed\s*\{")
_ANSWER_LINE = re.compile(
    r"(?:final\s+answer|answer)\s*(?:is|:)\s*(.+)", re.IGNORECASE
)


def _matching_brace(text: str, open_pos: int) -> int:
    """按深度找与开括号配对的闭括号，支持嵌套"""
    depth = 0
    for i in range(open_pos, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def _last_boxed(text: str) -> str:
    """取最后一个 boxed，中间出现的多为过程量"""
    matches = list(_BOXED.finditer(text))
    if not matches:
        return ""
    start = matches[-1].end() - 1
    end = _matching_brace(text, start)
    return text[start + 1 : end] if end > start else ""


def extract_answer(text: str) -> str:
    """优先取最后一个 \\boxed，其次 answer is 行，最后取末行公式。"""
    if not text:
        return ""
    boxed = _last_boxed(text)
    if boxed.strip():
        return boxed.strip()

    # 没有 boxed 时退而取 answer is 之后的内容，再退到末行公式
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    hits = _ANSWER_LINE.findall("\n".join(lines))
    if hits:
        return hits[-1].strip().strip(".$")

    for line in reversed(lines):
        if "=" in line or "\\" in line:
            return line.strip(".$ ")
    return lines[-1].strip(".$ ") if lines else ""


_REPLACE = (
    (r"\\left\s*\.", ""),
    (r"\\right\s*\.", ""),
    (r"\\left", ""),
    (r"\\right", ""),
    (r"\\displaystyle", ""),
    (r"\\[dt]frac", r"\\frac"),
    (r"\\cdot", r"\\times"),
    (r"\\!", ""),
    (r"\\,", ""),
    (r"\\;", ""),
    (r"\\quad", ""),
    (r"\\qquad", ""),
    (r"\^\{?\\circ\}?", ""),
    (r"\$", ""),
)


def normalize(answer: str) -> str:
    """只统一写法，不改数值，也不做代数化简"""
    s = answer.strip()
    s = re.sub(r"^\\boxed\s*", "", s)
    for pattern, repl in _REPLACE:
        s = re.sub(pattern, repl, s)
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", s)
    s = s.rstrip(".,;:")
    return s


def _as_float(s: str):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def _sympy_equal(a: str, b: str) -> bool:
    """超长表达式化简可能长时间不返回，直接放弃这一级"""
    if len(a) > 120 or len(b) > 120:
        return False
    try:
        ea, eb = parse_latex(a), parse_latex(b)
        return simplify(ea - eb) == 0
    except Exception:
        return False


def _split_top(s: str):
    """按顶层逗号切分，括号或集合内部不切。"""
    if "(" in s or "[" in s:
        return None
    parts, depth, cur = [], 0, ""
    for ch in s:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return [p for p in parts if p]


def _list_equal(a: str, b: str) -> bool:
    """逗号分隔的答案按无序多元集比较。"""
    pa, pb = _split_top(a), _split_top(b)
    if not pa or not pb or len(pa) < 2 or len(pa) != len(pb):
        return False
    rest = list(pb)
    for x in pa:
        hit = next((y for y in rest if is_equal(x, y)), None)
        if hit is None:
            return False
        rest.remove(hit)
    return True


def is_equal(pred: str, gold: str) -> bool:
    """由便宜到昂贵逐级判定，任一级成立即判对"""
    # 两侧先规范化，后面每一级都基于规范化结果比较
    a, b = normalize(pred), normalize(gold)

    # 抽取失败或输出为空一律判错，不进入后续各级
    if not a:
        return False

    # 第一级 字符串完全相同，绝大多数判对在此结束
    if a == b:
        return True

    # 第二级 两端都能转成浮点时按数值比较，容忍百万分之一的相对误差
    fa, fb = _as_float(a), _as_float(b)
    if fa is not None and fb is not None:
        # 数字不接近就判错，不再尝试符号计算
        return math.isclose(fa, fb, rel_tol=1e-6, abs_tol=1e-9)

    # 第三级 顶层逗号分隔的答案按无序集合比较，元素逐个递归判定
    if _list_equal(a, b):
        return True

    # 第四级 解析为 sympy 表达式后化简差值，解析失败或超长时内部返回 False
    if _sympy_equal(a, b):
        return True

    # 四级全部未通过，判错
    return False
