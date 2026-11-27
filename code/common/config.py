"""全局实验配置，所有方法共用。"""

import os

from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
BASE_URL = os.getenv(
    "DASHSCOPE_BASE_URL",
    "https://ws-v8k13sn68qxgwzps.cn-beijing.maas.aliyuncs.com/compatible-mode/v1",
)
MODEL = "qwen3.7-flash"

# 六种方法统一解码参数；temperature 需大于 0 才能让 Self-Consistency 的多次采样产生差异
DECODE = {
    "temperature": 0.7,          # 决定输出的随机程度，取 0 时多次采样完全相同
    "top_p": 0.8,                # 只在累计概率前 80% 的候选词中采样
    "max_tokens": 8192,          # 单次输出上限，取 2048 时长解在给出答案前被截断
    "enable_thinking": False,    # 关闭思考模式，否则六种方法的 token 不可比
}
