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

# 仓库根目录的 .env 在本文件往上两级；写明路径，从任何工作目录运行都能读到 ANTHROPIC_API_KEY
load_dotenv(Path(__file__).resolve().parents[2] / ".env")

client = anthropic.Anthropic()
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
    messages = [{"role": "user", "content": QUESTION}]

    print("===== 第 1 次调用：带上工具定义 =====")
    # TODO 1：调用 client.messages.create，除了 model、max_tokens=2000、messages，还要传 tools=TOOLS。
    #         把返回值存进 response，然后调用 show(response) 看看模型返回了什么

    # TODO 2：从 response.content 里找出 type == "tool_use" 的那个块，存进变量 tool_use。
    #         （如果模型没有调用工具，就打印一句提示后 return）

    print("===== 你来当 harness：执行模型请求的工具 =====")
    # TODO 3：从 tool_use.input 里取出 "path"，读取 HERE / path 这个文件的内容，存进变量 file_text，并打印出来。
    #         想一想：模型能自己做这一步吗？

    print("===== 第 2 次调用：把工具结果发回去 =====")
    # TODO 4：往 messages 里再追加两条：
    #         1) 角色 assistant，content 就是第 1 次的 response.content（整个列表原样放进去）
    #         2) 角色 user，content 是一个列表，里面放一个 tool_result 块：
    #            {"type": "tool_result", "tool_use_id": tool_use.id, "content": file_text}

    # TODO 5：用同样的参数（别忘了 tools=TOOLS）再调用一次，调用 show() 打印结果


if __name__ == "__main__":
    main()
