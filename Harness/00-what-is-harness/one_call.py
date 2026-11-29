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
    # TODO 1：调用 client.messages.create，传入 model=MODEL、max_tokens=2000、messages=messages

    # TODO 2：打印 response.stop_reason，以及 response.usage 里的 input_tokens 和 output_tokens

    # TODO 3：response.content 是一个块的列表。只挑出 block.type == "text" 的块，
    #         把它们的 block.text 拼成一个字符串返回（Haiku 5.5 可能先返回一个空的 thinking 块，要跳过）
    ...


def exercise_a():
    print("===== 练习 A：不给工具，问它看不到的东西 =====")
    # TODO 4：构造只有一条 user 消息的 messages，问「scores.csv 里平均分是多少？」，
    #         调用 ask() 并打印回答
    ...


def exercise_b():
    print("===== 练习 B1：告诉它你的名字 =====")
    # TODO 5：问一句类似「你好，我叫小南。」，把回答存到变量里，后面 B3 要用
    ...

    print("===== 练习 B2：新的一次调用，只问名字 =====")
    # TODO 6：messages 里只放一条 user 消息「我叫什么名字？」
    ...

    print("===== 练习 B3：把 B1 的历史一起发过去 =====")
    # TODO 7：messages 依次放三条：B1 你说的话（user）、B1 它的回答（assistant）、「我叫什么名字？」（user）
    ...


if __name__ == "__main__":
    exercise_a()
    exercise_b()
