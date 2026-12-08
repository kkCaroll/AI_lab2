"""统计处理，输出置信区间、配对检验与 token 分布。"""

import csv
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from code.common.data import load_problems, load_references
from code.common.extract import is_equal
from code.common.scorer import load_records

ORDER = ["direct", "cot", "self_consistency", "self_refine", "debate", "mas"]
Z = 1.959964
BOOT = 10000


def wilson(k: int, n: int) -> tuple[float, float]:
    """二项比例的 Wilson 置信区间，小样本下比正态近似稳。"""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + Z * Z / n
    center = (p + Z * Z / (2 * n)) / denom
    half = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / denom
    return max(0.0, center - half), min(1.0, center + half)


def mcnemar(b: int, c: int) -> float:
    """配对检验，b 与 c 为两种方法判定不一致的题数，返回双侧精确 p 值。"""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def boot_diff(a: list[int], b: list[int], seed: int = 0) -> tuple[float, float]:
    """按题配对重采样的准确率差的百分位置信区间。"""
    rng = random.Random(seed)
    n = len(a)
    diffs = []
    for _ in range(BOOT):
        idx = [rng.randrange(n) for _ in range(n)]
        diffs.append(sum(a[i] - b[i] for i in idx) / n)
    diffs.sort()
    return diffs[int(0.025 * BOOT)], diffs[int(0.975 * BOOT) - 1]


def quantile(values: list[int], q: float) -> int:
    seq = sorted(values)
    return seq[min(len(seq) - 1, int(q * len(seq)))]


def main() -> None:
    problems = load_problems()
    refs = load_references()
    levels = {p["unique_id"]: str(p["level"]) for p in problems}
    subjects = {p["unique_id"]: p["subject"] for p in problems}
    order = [p["unique_id"] for p in problems]

    data = {}
    for method in ORDER:
        records = {r["unique_id"]: r for r in load_records(f"results/raw/{method}.jsonl")}
        ok, tok, tin, tout, calls = {}, {}, {}, {}, {}
        for uid in order:
            rec = records.get(uid)
            ok[uid] = int(bool(rec) and bool(rec.get("answer"))
                          and is_equal(rec["answer"], refs[uid]))
            tok[uid] = (rec["prompt_tokens"] + rec["completion_tokens"]) if rec else 0
            tin[uid] = rec["prompt_tokens"] if rec else 0
            tout[uid] = rec["completion_tokens"] if rec else 0
            calls[uid] = rec["calls"] if rec else 0
        data[method] = {"ok": ok, "tok": tok, "tin": tin, "tout": tout, "calls": calls}
        print(f"{method} 完成判分", flush=True)

    out = Path("RECORD")

    # 总体与 token 分布
    with (out / "统计_总体.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["method", "n", "correct", "accuracy", "ci_low", "ci_high",
                    "avg_input", "avg_output", "avg_total", "median_total",
                    "p90_total", "max_total", "over_6500", "avg_calls"])
        for m in ORDER:
            ok, tok = data[m]["ok"], data[m]["tok"]
            k, n = sum(ok.values()), len(order)
            lo, hi = wilson(k, n)
            totals = [tok[u] for u in order]
            w.writerow([m, n, k, round(k / n, 4), round(lo, 4), round(hi, 4),
                        round(sum(data[m]["tin"].values()) / n, 1),
                        round(sum(data[m]["tout"].values()) / n, 1),
                        round(sum(totals) / n, 1),
                        quantile(totals, 0.5), quantile(totals, 0.9), max(totals),
                        sum(1 for t in totals if t > 6500),
                        round(sum(data[m]["calls"].values()) / n, 2)])

    # 分难度
    with (out / "统计_分难度.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["method", "level", "n", "correct", "accuracy", "ci_low", "ci_high"])
        for m in ORDER:
            for lv in "12345":
                uids = [u for u in order if levels[u] == lv]
                k = sum(data[m]["ok"][u] for u in uids)
                lo, hi = wilson(k, len(uids))
                w.writerow([m, lv, len(uids), k, round(k / len(uids), 4),
                            round(lo, 4), round(hi, 4)])

    # 分学科
    with (out / "统计_分学科.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["method", "subject", "n", "correct", "accuracy"])
        for m in ORDER:
            for sub in sorted({subjects[u] for u in order}):
                uids = [u for u in order if subjects[u] == sub]
                k = sum(data[m]["ok"][u] for u in uids)
                w.writerow([m, sub, len(uids), k, round(k / len(uids), 4)])

    # 配对检验，六种方法两两之间共十五组
    with (out / "统计_成对检验.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["method_a", "method_b", "acc_a", "acc_b", "diff",
                    "ci_low", "ci_high", "a_only", "b_only", "p_value",
                    "significant"])
        for i, a in enumerate(ORDER):
            for b in ORDER[i + 1:]:
                oa = [data[a]["ok"][u] for u in order]
                ob = [data[b]["ok"][u] for u in order]
                b_only = sum(1 for x, y in zip(oa, ob) if x and not y)
                c_only = sum(1 for x, y in zip(oa, ob) if y and not x)
                p = mcnemar(b_only, c_only)
                lo, hi = boot_diff(oa, ob)
                star = "是" if p < 0.05 / 15 else "否"
                w.writerow([a, b, round(sum(oa) / len(oa), 4), round(sum(ob) / len(ob), 4),
                            round((sum(oa) - sum(ob)) / len(oa), 4),
                            round(lo, 4), round(hi, 4), b_only, c_only,
                            round(p, 4), star])

    print("已写入 RECORD 下四份统计表")


if __name__ == "__main__":
    main()
