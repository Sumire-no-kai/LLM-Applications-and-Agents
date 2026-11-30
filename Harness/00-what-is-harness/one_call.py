"""第 0 篇练习：调用一次模型 API 是什么。

练习 A：不给工具，问模型一个它看不到答案的问题。
练习 B：验证 API 是无状态的。

运行：在 PyCharm 里把解释器设成仓库根目录的 .venv，直接运行本文件；
或者在本目录下执行 ../../.venv/bin/python one_call.py
"""
from pathlib import Path

import anthropic
from dotenv import load_dotenv

# 仓库根目录的 .env 在本文件往上两级；写明路径，从任何工作目录运行都能读到 ANTHROPIC_API_KEY
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

client = anthropic.Anthropic()
MODEL = "claude-haiku-5-5"


def ask(messages: list[dict]) -> str:
    """把 messages 发给模型，打印这次调用的停止原因和 token 用量，返回模型回答的文本。"""
    response = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        messages=messages,
    )
    print(
        f"[stop_reason={response.stop_reason} "
        f"in={response.usage.input_tokens} out={response.usage.output_tokens}]"
    )
    # Haiku 5.5 可能先返回一个空的 thinking 块，这里只提取 text 块并拼接
    return "".join(block.text for block in response.content if block.type == "text")


def exercise_a():
    print("===== 练习 A：不给工具，问它看不到的东西 =====")
    messages = [{"role": "user", "content": "scores.csv 里平均分是多少？"}]
    print(ask(messages))


def exercise_b():
    print("===== 练习 B1：告诉它你的名字 =====")
    greeting = "你好，我叫 Edward。"
    reply = ask([{"role": "user", "content": greeting}])
    print(reply)

    print("===== 练习 B2：新的一次调用，只问名字 =====")
    print(ask([{"role": "user", "content": "我叫什么名字？"}]))

    print("===== 练习 B3：把 B1 的历史一起发过去 =====")
    messages = [
        {"role": "user", "content": greeting},
        {"role": "assistant", "content": reply},
        {"role": "user", "content": "我叫什么名字？"},
    ]
    print(ask(messages))


if __name__ == "__main__":
    exercise_a()
    exercise_b()
