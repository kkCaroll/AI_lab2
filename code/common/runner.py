"""统一运行器，负责并发、断点续跑、token 累计与失败分类。"""

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from tqdm import tqdm

from .extract import extract_answer


class Runner:
    """solver 接收题面字符串，返回 dict，键为 answer、output、prompt_tokens、
    completion_tokens、calls，可选 trace。"""

    def __init__(self, method: str, solver, out_dir: str = "results/raw", workers: int = 8):
        self.method = method
        self.solver = solver
        # 每个方法写一份独立文件，文件名即方法名
        self.out_path = Path(out_dir) / f"{method}.jsonl"
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        # 并发数决定同时在跑的请求个数，接口限流时调小
        self.workers = workers
        # 多线程同写一个文件，写之前必须先拿锁
        self._lock = threading.Lock()

    def done_ids(self) -> set[str]:
        """已完成的题目编号，断点续跑据此跳过"""
        ids: set[str] = set()
        if self.out_path.exists():
            with self.out_path.open(encoding="utf-8") as f:
                for line in f:
                    # 中断可能留下半行，解析失败的整行直接跳过
                    try:
                        ids.add(json.loads(line)["unique_id"])
                    except (json.JSONDecodeError, KeyError):
                        continue
        return ids

    def _write(self, record: dict) -> None:
        """每题写完立即关闭文件，异常中断最多丢失正在写的一题"""
        # 追加模式加锁，保证一行记录不会被另一线程拆散
        with self._lock, self.out_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def _one(self, item: dict) -> dict:
        start = time.time()
        # 先建好完整骨架，即使调用失败也能写出字段齐全的一行
        record = {
            "unique_id": item["unique_id"],
            "method": self.method,
            "level": str(item["level"]),
            "subject": item.get("subject", ""),
            "answer": "",
            "output": "",
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "calls": 0,
            "failure": "",
        }
        try:
            # solver 返回 None 时按空字典处理，避免后续取值报错
            out = self.solver(item["problem"]) or {}
            output = out.get("output", "") or ""
            # 方法自己给了答案就直接用，没给再从原文抽取
            answer = (out.get("answer") or "").strip() or extract_answer(output)
            # 这些键已单独存放，其余键整体收进 meta，例如难度与 Skill 记录
            consumed = {"answer", "output", "prompt_tokens", "completion_tokens", "calls", "trace"}
            record.update(
                answer=answer,
                output=output,
                prompt_tokens=int(out.get("prompt_tokens", 0)),
                completion_tokens=int(out.get("completion_tokens", 0)),
                calls=int(out.get("calls", 0)),
                trace=out.get("trace", []),
                meta={k: v for k, v in out.items() if k not in consumed},
            )
            # 三类失败单独标记，但都保留在分母中
            if not output.strip() and not answer:
                record["failure"] = "empty_output"
            elif not answer:
                record["failure"] = "extract_failed"
        except Exception as exc:  # 网络或解析异常均单独计数
            # 重试后仍失败，整题记为请求失败，并把异常文本留下便于排查
            record["failure"] = "request_failed"
            record["error"] = repr(exc)
        # 单题耗时，用于评估接口速度与并发设置是否合理
        record["latency"] = round(time.time() - start, 2)
        return record

    def run(self, problems: list[dict], limit: int | None = None) -> list[dict]:
        done = self.done_ids()
        # 已完成的题不再调用接口，这是续跑省钱的关键
        todo = [p for p in problems if p["unique_id"] not in done]
        if limit is not None:
            # 试跑时只取前若干题，不改变题目顺序
            todo = todo[:limit]
        records = []
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            # 全部任务一次性提交，由线程池控制同时在跑的个数
            futures = [pool.submit(self._one, item) for item in todo]
            # 谁先完成先处理，因此写盘顺序与题目顺序无关
            for fut in tqdm(as_completed(futures), total=len(futures), desc=self.method):
                record = fut.result()
                # 完成一题立即落盘，中断时不丢已完成的结果
                self._write(record)
                records.append(record)
        # 只返回本次新完成的题，续跑跳过的部分不在其中
        return records
