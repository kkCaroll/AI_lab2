"""难度自适应的多智能体系统，按难度选择角色并按置信度提前终止。"""

from ..common.extract import extract_answer
from . import agents, skills

BUDGET = 6500             # 每题软预算，耗尽后跳过剩余调用
CONFIDENCE_THRESHOLD = 75  # 判定通过且置信度达标才提前终止


def _text(result: dict) -> str:
    return result.get("text") or result.get("content", "")


def solve(problem: str) -> dict:
    prompt_tokens = completion_tokens = calls = 0
    trace: list[dict] = []
    skills_used: list[str] = []

    def log(step: str, result: dict, **extra) -> None:
        """每次调用都记入 trace，现场演示直接按它回放"""
        nonlocal prompt_tokens, completion_tokens, calls
        prompt_tokens += result["prompt_tokens"]
        completion_tokens += result["completion_tokens"]
        calls += 1
        trace.append({"step": step, "output": _text(result), **extra})

    def remaining() -> int:
        """剩余预算，各步调用前据此决定是否继续"""
        return BUDGET - (prompt_tokens + completion_tokens)

    # 第一步由 Planner 判定难度，据此选择后续路径
    route = agents.router(problem)
    difficulty = route["difficulty"]
    log("router", route, difficulty=difficulty, score=route.get("score"))
    plan = route["plan"] if difficulty != "easy" else ""

    # 第二步 Solver 依据方案写出完整解答
    solution = agents.solver(problem, plan)
    log("solver", solution, plan=plan)
    final_text = solution["text"]
    answer = extract_answer(final_text)

    if difficulty == "easy":
        # 简单题到此结束，只有两次调用
        return _result(answer, final_text, prompt_tokens, completion_tokens,
                       calls, trace, difficulty, skills_used, 0, "", 0)

    # 难题先由 Skill 拆出子目标，交给 Verifier 逐条核对
    subgoals = ""
    if difficulty == "hard" and remaining() > 700:
        decomposed = skills.decompose(problem)
        log("skill_decompose", decomposed)
        skills_used.append("decompose")
        subgoals = _text(decomposed)

    # 第三步 Verifier 读解答与子目标，给出判定与置信度
    verdict = agents.verifier(problem, final_text, subgoals)
    log("verifier", verdict, checked=final_text,
        verdict=verdict["verdict"], confidence=verdict["confidence"])
    passed = verdict["verdict"] == "PASS" and verdict["confidence"] >= CONFIDENCE_THRESHOLD
    confidence = verdict["confidence"]
    final_verdict = verdict["verdict"]

    # 难题判定通过后再做代回检验，检验不过同样进入修订
    if difficulty == "hard" and passed and remaining() > 700:
        check = skills.substitute_check(problem, answer)
        log("skill_substitute_check", check, candidate=answer)
        skills_used.append("substitute_check")
        passed = agents.parse_verified(_text(check))

    # 未通过时最多修订一轮，预算允许才复审
    revisions = 0
    if not passed and remaining() > 500:
        revised = agents.reviser(problem, final_text, verdict["text"])
        log("reviser", revised, feedback=verdict["text"])
        revisions = 1
        final_text = revised["text"]
        answer = extract_answer(final_text)

        if remaining() > 900:
            recheck = agents.verifier(problem, final_text, subgoals)
            log("verifier_recheck", recheck,
                verdict=recheck["verdict"], confidence=recheck["confidence"])
            confidence = recheck["confidence"]
            final_verdict = recheck["verdict"]

    return _result(answer, final_text, prompt_tokens, completion_tokens,
                   calls, trace, difficulty, skills_used, revisions,
                   final_verdict, confidence)


def _result(answer, output, prompt_tokens, completion_tokens, calls, trace,
            difficulty, skills_used, revisions, verdict, confidence) -> dict:
    return {
        "answer": answer,
        "output": output,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "calls": calls,
        "trace": trace,
        "difficulty": difficulty,
        "skills_used": skills_used,
        "revisions": revisions,
        "verdict": verdict,
        "confidence": confidence,
    }
