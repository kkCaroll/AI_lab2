"""可复用推理 Skill，由不同角色按需调用。"""

from ..common.llm import chat
from . import prompts


def decompose(problem: str) -> dict:
    """把题目拆成 2 到 5 个有序子目标，供 Verifier 核对解答是否覆盖。"""
    # 只产出子目标，不求解，限制输出长度以省预算
    return chat(
        [{"role": "system", "content": prompts.SYSTEM},
         {"role": "user", "content": prompts.decompose_prompt(problem)}],
        max_tokens=300,
    )


def substitute_check(problem: str, answer: str) -> dict:
    """把候选答案代回题目的条件做检验，只在难题且判定通过后调用。"""
    # 只回答是否通过并给出理由，不重写解答
    return chat(
        [{"role": "system", "content": prompts.SYSTEM},
         {"role": "user", "content": prompts.substitute_prompt(problem, answer)}],
        max_tokens=300,
    )
