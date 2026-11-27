"""提示词模板，六种方法共用同一答案格式约束。"""

# 共用前缀，只规定作答风格与答案格式，不涉及具体方法
SYSTEM = (
    "You are a careful mathematical problem solver. "
    "Reason rigorously and keep the final answer as a single expression. "
    "The final answer must be enclosed in \\boxed{}."
)


def direct_prompt(problem: str) -> str:
    """明确禁止推理，保证下界方法确实不走思维链"""
    return (
        f"{problem}\n\n"
        "Give only the final answer, enclosed in \\boxed{}. Do not show reasoning."
    )


def cot_prompt(problem: str) -> str:
    return (
        f"{problem}\n\n"
        "Solve the problem step by step. "
        "Put the final answer in \\boxed{} on the last line."
    )


def critique_prompt(problem: str, solution: str) -> str:
    """自评结果以首行是否为 CORRECT 判定，据此决定是否提前停止"""
    return (
        f"Problem:\n{problem}\n\n"
        f"Proposed solution:\n{solution}\n\n"
        "Check the solution step by step. "
        "If the reasoning and the final answer are both correct, "
        "reply with CORRECT as the first line and nothing else. "
        "Otherwise state the error and the corrected final answer in \\boxed{}."
    )


def revise_prompt(problem: str, solution: str, critique: str) -> str:
    """给出修改后的完整答案"""
    return (
        f"Problem:\n{problem}\n\n"
        f"Proposed solution:\n{solution}\n\n"
        f"Review feedback:\n{critique}\n\n"
        "Write a corrected complete solution. "
        "Put the final answer in \\boxed{} on the last line."
    )


def debate_round_prompt(problem: str, responses: list[tuple[str, str]]) -> str:
    """上一轮三份完整解答全部传给每个智能体，输入 token 由此线性增长"""
    shown = "\n\n".join(f"Agent {name}:\n{text}" for name, text in responses)
    return (
        f"Problem:\n{problem}\n\n"
        f"Solutions from the previous round:\n{shown}\n\n"
        "Compare the solutions above with your own. "
        "If another agent found an error in your reasoning, correct it. "
        "Write your complete revised solution and put the final answer in \\boxed{}."
    )
