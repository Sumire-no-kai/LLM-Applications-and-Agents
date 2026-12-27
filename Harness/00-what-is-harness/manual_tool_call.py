"""第 0 篇练习 C：你亲手当一次 harness。

给模型一个 read_file 工具。模型只会「请求」读文件，真正去读的是你写的代码；
你把读到的内容以 tool_result 发回去，再调用一次，模型才能回答。
手动走完这一圈，就是第 1 篇里 agent loop 每一轮在做的事。

运行：在 PyCharm 里把解释器设成仓库根目录的 .venv，直接运行本文件；
或者在本目录下执行 ../../.venv/bin/python manual_tool_call.py
"""

from pathlib import Path

import anthropic
from dotenv import load_dotenv

MODEL = "claude-haiku-5-5"
HERE = Path(__file__).resolve().parent  # 本文件所在的文件夹，scores.csv 就在这里

# 工具定义：名字、给模型看的说明、参数的 JSON Schema。模型只能看到这些，看不到下面任何 Python 代码。
TOOLS = [
    {
        "name": "read_file",
        "description": "Read a UTF-8 text file. Takes a file name, e.g. scores.csv.",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "File name, e.g. scores.csv"}},
            "required": ["path"],
        },
    }
]

QUESTION = "scores.csv 里平均分是多少？"


def show(response):
    """打印一次响应的概况：停止原因、token 用量，以及 content 里每个块的类型和关键内容。"""
    print(f"stop_reason={response.stop_reason} in={response.usage.input_tokens} out={response.usage.output_tokens}")
    for block in response.content:
        if block.type == "text":
            print(f"  [text] {block.text}")
        elif block.type == "tool_use":
            print(f"  [tool_use] id={block.id} name={block.name} input={block.input}")
        else:
            print(f"  [{block.type}]")


def main():
    load_dotenv(HERE.parents[1] / ".env")
    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": QUESTION}]

    print("===== 第 1 次调用：带上工具定义 =====")
    response = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        tools=TOOLS,
        messages=messages,
    )
    show(response)

    calls = [block for block in response.content if block.type == "tool_use"]
    if response.stop_reason != "tool_use" or len(calls) != 1:
        print("练习 C 只执行一次完整的工具调用，到这里结束。")
        return
    tool_use = calls[0]
    if tool_use.name != "read_file" or tool_use.input != {"path": "scores.csv"}:
        print("练习 C 只允许 read_file 读取 scores.csv。")
        return

    print("===== 你来当 harness：执行模型请求的工具 =====")
    sample = HERE / "scores.csv"
    if sample.is_symlink() or not sample.is_file():
        print("请把原始 scores.csv 样例放在脚本旁边。")
        return
    file_text = sample.read_text(encoding="utf-8")
    print(f"读取 {sample.name} 的内容：\n{file_text}")

    print("===== 第 2 次调用：把工具结果发回去 =====")
    # assistant 消息原样放回 response.content（保留 thinking 和 tool_use 块）
    messages.append({"role": "assistant", "content": response.content})
    messages.append(
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": tool_use.id,
                    "content": file_text,
                }
            ],
        }
    )

    response2 = client.messages.create(
        model=MODEL,
        max_tokens=2000,
        tools=TOOLS,
        messages=messages,
    )
    show(response2)


if __name__ == "__main__":
    main()
