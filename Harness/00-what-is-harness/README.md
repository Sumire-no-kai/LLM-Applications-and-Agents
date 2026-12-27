# Harness 导论：它是什么，我要做出什么

对应路线图：[Harness 1.1 Harness 的定义与分层](../../ROADMAP.md#11-harness-的定义与分层)、[1.3 Workflow 与 agent](../../ROADMAP.md#13-workflow-与-agent)，以及常见问题 Q1「介绍一下 harness」。

这一篇是整个 Harness 主题的开篇：先说清楚这组笔记怎么学、最后要做出什么，再从「调用一次模型 API」讲起，一直讲到 harness 由哪些部分组成。

## 这组笔记怎么学

每一篇都是**理论 + 实验 + 对照**：

1. **理论**：讲清一个机制解决什么问题、为什么这样做。
2. **实验**：代码框架和实验步骤先准备好，我自己补全代码、亲手运行，先写预测再看结果，记录和预期不一样的地方。
3. **对照真实的 harness**：同一个问题，看几家现有产品是怎么实现或设计的，有什么区别。
4. **落到项目里**：把学到的这一块加进自己的 harness（见下面的项目目标）。

用来对照的 harness（2026-10-16 在 GitHub 上核实）：

| 项目 | 是否开源 | 怎么参考 |
|---|---|---|
| Codex CLI（openai/codex） | 开源，Apache-2.0，Rust | 读源码，`codex-rs/` 按组件拆成了很多 crate |
| Claude Code（anthropics/claude-code） | 闭源，许可证为「All rights reserved」，仓库里只有插件、示例和更新日志 | 读官方文档 |
| OpenCode（anomalyco/opencode，原 sst/opencode） | 开源，MIT，TypeScript | 读源码 |
| DeepSeek Harness（deepseek-ai/deepseek-harness） | 开源，MIT，TypeScript，口号是「Everything is a Plugin」 | 读源码 |
| Gemini CLI、Qwen Code、OpenHands、Aider | 均开源 | 遇到相关主题时参考 |

## 项目目标

> **最终目标：用 Python 做一个自己的 coding agent harness，名字叫 [Wippen](https://github.com/Sumire-no-kai/Wippen)，终端命令也是 `wippen`。** 每学完路线图里的一个组件，就把它加进这个 harness；设计上参考 Codex、Claude Code、OpenCode、DeepSeek Harness 等现有产品的长处，并写清楚自己的取舍。

> **挑战：在自己的 harness 上挑一个或几个具体问题做优化，用同一组任务、同一个模型对比，尽量追平甚至超过现有的开源 harness。比的不只是正常情况下的表现，还有遇到故障时的稳健性。**

Wippen 有自己的仓库：[Sumire-no-kai/Wippen](https://github.com/Sumire-no-kai/Wippen)。范围、功能清单、设计原则、路线与里程碑、完成标准、挑战的比法，以及项目的决策记录，都在它的 [docs/plan.md](https://github.com/Sumire-no-kai/Wippen/blob/master/docs/plan.md) 里。这里的笔记只放学习过程：每篇的理论、实验和对照；学完一块，就到 Wippen 里加上对应的功能，并在那边打一个标签（例如 `harness-note-02`），笔记引用那个版本。

名字的来历：wippen 是钢琴击弦机里的联动杠杆，把琴键的动作传给弦槌。harness 也是这样一个中间环节：模型提出想调用什么工具，harness 把它变成受控的执行。读作 WIP-en。

### 这组笔记的决策记录

项目本身的决策记录在 Wippen 的 [docs/plan.md](https://github.com/Sumire-no-kai/Wippen/blob/master/docs/plan.md#决策记录)，这里只记和学习方式有关的决定。

| 日期 | 决定 | 原因 |
|---|---|---|
| 2026-10-16 | 先学 Harness，RAG 暂缓，除非 Harness 学到了 RAG 相关的部分 | 先把一个主题学深 |
| 2026-10-16 | 实验由我自己运行 | 能亲眼看到过程和返回结果，问题能问得更细 |
| 2026-10-16 | 每篇笔记一个文件夹，笔记和代码放在一起；全仓库共用一个虚拟环境 | 文件管理更清楚，方便在 PyCharm 里补代码 |
| 2026-11-29 | Wippen 单独开一个仓库，这个仓库只放笔记；项目的介绍搬到 Wippen 的 `docs/plan.md`，第 1 篇的 loop 复制一份过去作为起点，笔记里那份保留 | 项目有了名字，就该有自己的仓库；笔记自己的实验代码留在笔记旁边，代码片段、实验和链接才不会失效 |

## 问题

都说 Agent = Model + Harness，那 harness 到底是什么？由哪些部分组成？[第一篇](../01-agent-loop/README.md)一上来就讲怎么写一个循环，但为什么需要循环？这一篇先补上这些前置知识。

## 0. 调用一次模型 API 是什么

练习代码：[one_call.py](one_call.py)。

**请求**最少包含三样东西：

```python
client.messages.create(
    model="claude-haiku-5-5",   # 用哪个模型
    max_tokens=2000,            # 这次最多生成多少 token，到了就截断
    messages=[                  # 对话历史，按顺序排
        {"role": "user", "content": "你好"},
    ],
)
```

- `messages` 是一个列表，每条消息有角色：`user` 是人说的话，`assistant` 是模型之前说过的话。第一条必须是 `user`，之后两种角色交替出现。
- 另外还可以带 `system`（系统指令）和 `tools`（工具定义）。**一次调用里，模型能看到的就只有这些。**

**响应**里最重要的三个字段：

- `content`：一个列表，里面是一个个「块」，每块有 `type`。普通回答是 `text` 块；Haiku 5.5 默认会先思考，所以前面可能有一个文本为空的 `thinking` 块；用工具时还会有 `tool_use` 块。
- `stop_reason`：为什么停下来，比如 `end_turn`（说完了）、`max_tokens`（被截断）、`tool_use`（想调用工具）。
- `usage`：这次用了多少 token。`input_tokens` 是这次**发过去的全部内容**，`output_tokens` 是模型这次生成的内容，计费按这两个数算。

**token** 是模型读写文字的基本单位，一个汉字、一个英文单词或者一段标点，都会被切成一个或几个 token。

**无状态**：在这组实验里，每次调用都单独传入 `messages`。想让模型用到上一轮的信息，我要先在程序里留住上一轮的问答，再把它们连同新问题一起发过去。

### `ask()`：发一次请求，拿回回答

```python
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
```

`ask()` 把调用的公共部分放在一起。练习 A 和 B 只管准备 `messages`，`ask()` 负责用这份列表发请求。拿到响应后，它先打印停止原因和输入、输出 token 数，再按顺序把所有 `text` 块拼成一个字符串返回。B1 可以把这个返回值存下来，B3 再拿来用。

### `exercise_a()`：只给文件名会怎样

```python
def exercise_a():
    print("===== 练习 A：不给工具，问它看不到的东西 =====")
    messages = [{"role": "user", "content": "scores.csv 里平均分是多少？"}]
    print(ask(messages))
```

`messages` 里只有一条用户消息。`scores.csv` 就在脚本旁边，这次请求只带上了问题里的文件名，文件内容和读文件的工具都没发过去。模型说明了自己看不到文件，并提供了计算方法。`end_turn` 表示这轮回答结束了。

### `exercise_b()`：下一次请求怎么用到上一轮

```python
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
```

- **B1** 把含有名字的问候发给模型，同时在 Python 里用 `greeting` 和 `reply` 保存这次问答。
- **B2** 用同一个 `client` 发起新请求，`messages` 里只有「我叫什么名字？」。名字还在 Python 变量里，这次请求没有带上它。
- **B3** 把 B1 的问候和回答放回 `messages`，再追加和 B2 一样的问题。这次有三条消息，每一条有自己的 `role` 和 `content`。模型能从第一条里读到 Edward。这次的输入也从 B2 的 16 token 增加到了 95 token。

**存下来和发过去是两步。** 这里「把上下文发给模型」的做法，就是从程序保存的信息里选出需要的两条历史消息，和当前问题一起放进请求。对话历史是上下文的一部分，系统指令、工具定义和后面会发回去的工具结果也可以成为这次调用的上下文。

### A、B 实验输出

下面是我这次实际运行 `one_call.py` 的完整输出。

````text
===== 练习 A：不给工具，问它看不到的东西 =====
[stop_reason=end_turn in=22 out=427]
我无法直接读取你电脑上的 `scores.csv`，对话中也没有附带文件内容。你可以用以下方式之一告诉我结果：

1. **把数据粘贴到对话里**：直接贴出 CSV 的内容（数据量大的话可以贴前几十行，或说明列名和格式），我帮你计算。
2. **自己用代码计算**：

**Python（pandas）：**
```python
import pandas as pd

df = pd.read_csv("scores.csv")
print(df.mean(numeric_only=True))  # 每一列的平均分
```
如果只想要某一列（比如 `score`）：
```python
print(df["score"].mean())
```

**Excel 或 WPS：** 在空白单元格输入 `=AVERAGE(B2:B100)`，把范围换成分数所在的列和行。

如果文件里有多列或多个学生/科目，告诉我列名和你想要的统计方式（总平均、按科目平均、按班级平均等），我可以给出更具体的代码。
===== 练习 B1：告诉它你的名字 =====
[stop_reason=end_turn in=19 out=66]
你好，Edward！很高兴认识你。

有什么我可以帮你的吗？无论是解答问题、讨论某个话题，还是只是随便聊聊，都可以告诉我。
===== 练习 B2：新的一次调用，只问名字 =====
[stop_reason=end_turn in=16 out=95]
抱歉，我无法知道您的名字。我没有访问您个人信息的能力，也无法看到您的账户或设备上的资料。

如果您希望我称呼您，可以直接告诉我您的名字或希望我怎么称呼您，我会在这段对话中使用。
===== 练习 B3：把 B1 的历史一起发过去 =====
[stop_reason=end_turn in=95 out=26]
你叫 Edward，你刚才在打招呼时告诉过我。
````

## 1. 为什么需要循环

练习代码：[manual_tool_call.py](manual_tool_call.py)，示例数据 [scores.csv](scores.csv)。

**一次调用能做什么。** 调用一次模型 API，本质上是「给它一段文字，它回一段文字」，然后这次调用就结束了。它有三个限制：

- 只会产出文字。模型自己不能读文件、不能跑代码、不能上网。
- 看不到外界。没写进输入里的东西，它都不知道。
- 没有记忆。API 是无状态的，下一次调用不记得上一次；要让它「记得」，就得把之前的对话再发一遍。

**很多任务一问一答完成不了。** 练习 A 里，模型只收到「scores.csv 里平均分是多少」，所以回答的是怎么计算。要算这张表的实际平均分，得先拿到文件内容。下一步做什么，取决于上一步的结果。

**工具调用：让模型「请求」程序替它做事。** 和模型约定一种格式，让它能说「我想调用 `read_file`，参数是 `scores.csv`」。它只是**提出请求**，真正去读文件的是我们写的程序；程序把结果发回去，模型再接着做。这一来一回就已经是两次调用。

**为什么是循环，而不是写死两次调用。** 因为事先不知道要几步，而且下一步由模型决定。第一篇的实验里：

| 实验 | 模型实际走的步骤 | 调用次数 |
|---|---|---|
| 1 算平均分 | 读文件 → 回答 | 2 |
| 3a 读一个不存在的文件 | 读文件，报错 → 跑代码列目录 → 回答 | 3 |
| 4a 算标准差 | 读文件 → 跑代码 → 回答 | 3 |

步数不固定，程序就没法预先写成「先 A 再 B」，只能写成：**只要模型还想调用工具，就执行、把结果发回去、再问它一次，直到它说做完了。** 这就是循环。

这也是 [workflow 和 agent 的区别](../../ROADMAP.md#13-workflow-与-agent)：workflow 的步骤由代码预先写死，不需要循环；agent 的步骤由模型在运行中决定，所以需要循环。

**有了循环，就有了新问题**：什么时候停？工具出错怎么办？轮次多了成本怎么控制？这些是第一篇的内容。harness 的其他组件，比如 hooks、权限、上下文管理，也都挂在这个循环的某个节点上。

### 练习 C：亲手执行一次工具调用

**工具定义和实现都是我写的。** 脚本开头的 `TOOLS` 定义了 `read_file` 的名字、用途和参数规则。这里的 `input_schema` 要求提供一个字符串 `path`。这份定义随 `tools=TOOLS` 发给模型。 [工具定义](manual_tool_call.py#L19-L30)

**中间的读文件代码就是这个工具的实现。** 练习 C 只需要脚本旁的那一张成绩表。我先核对模型请求的工具和参数，再用固定的路径打开样例。到了第 1 篇，要读的文件多了，我才把这一步提取成单独的 `read_file()` 函数。 [练习 C 的实现](manual_tool_call.py#L61-L76) · [第 1 篇的实现](../01-agent-loop/tool_io.py#L51)

**前后两段是 harness 的主要执行逻辑。** 前一段把问题和工具定义发给模型，确认它只请求读取一次 `scores.csv`，再交给中间的读文件代码。后一段把读到的内容和这次调用的 ID 包成 `tool_result`，连同原来的工具请求一起加进 `messages`，再调用模型让它继续回答。 [练习 C 的执行流程](manual_tool_call.py#L47-L100)

`show()` 把响应里的不同内容块打印出来。`text` 块显示回答，`tool_use` 块显示工具名、调用 ID 和参数，其他块只打印类型。这样，我能看出第一次响应里模型到底请求了什么，以及第二次响应里它给了什么答案。

```python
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
```

`main()` 把练习 A 的同一个问题再问一遍，这次带上 `read_file` 的工具定义。这里手动走一次从工具请求到工具结果的过程。

```python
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
```

1. **第一次请求**发出问题和工具定义。模型可能直接回答，也可能在生成工具参数时被截断。我只在停止原因为 `tool_use`，且刚好收到一个工具调用时继续。
2. **Python 读文件。** 一开始我直接拿模型给的路径去读，等于让它决定我电脑上的哪些文件可以发出去。现在我只接受 `read_file` 和 `{"path": "scores.csv"}`，再确认脚本旁的样例是普通文件，拒绝符号链接。第 1 篇的 [路径检查](../01-agent-loop/tool_io.py#L51-L64) 则允许在指定目录里选文件。
3. **第二次请求**在原问题后追加两条消息。`assistant` 消息保留第一次响应的完整块列表，`user` 消息里的 `tool_result` 带上文件内容。`tool_use_id` 填第一次响应里的工具调用 ID，让结果和那次调用对应起来。**CSV 内容在这一步才进入模型的输入。**

在仓库根目录运行 `.venv/bin/python Harness/00-what-is-harness/test_manual_tool_call.py`，可以用后面保存的响应离线重放这两步，检查发出的两份 JSON 和原记录是否一致。它还会检查截断、多个调用和样例被换成符号链接时，脚本能不能及时停下来。

### C 实验输出

下面是我这次运行 `manual_tool_call.py` 的输出。

```text
===== 第 1 次调用：带上工具定义 =====
stop_reason=tool_use in=415 out=51
  [tool_use] id=toolu_01FMyXEJoiKF8KkF4TgbV9r6 name=read_file input={'path': 'scores.csv'}
===== 你来当 harness：执行模型请求的工具 =====
读取 scores.csv 的内容：
name,score
alice,90
bob,75
carol,82
dave,68

===== 第 2 次调用：把工具结果发回去 =====
stop_reason=end_turn in=495 out=112
  [thinking]
  [text] scores.csv 中的平均分是 **78.75**。

计算过程：(90 + 75 + 82 + 68) ÷ 4 = 315 ÷ 4 = 78.75，共 4 条记录。
```

和练习 A 相比，这次模型先返回 `tool_use`，要求读 `scores.csv`。终端里的四行分数来自 Python 读文件时的打印。第二次请求把第一轮的工具调用和工具结果一起带回去，输入从 415 增加到 495 token。模型收到四个分数后给出了正确的平均分 `78.75`，随后以 `end_turn` 结束。这里的 `[thinking]` 是 `show()` 打印的块类型。

### 完整返回在哪里，怎么看到工具调用

第一次 `client.messages.create(...)` 返回的 `response` 是 SDK 解析后的整条消息。`show(response)` 只打印其中几个字段。想看 SDK 对象的 JSON，可以在两次调用后分别加上：

```python
print(response.to_json(indent=2))   # 第一次调用后
print(response2.to_json(indent=2))  # 第二次调用后
```

第一次输出里找 `content`，里面 `type` 为 `"tool_use"` 的块就是这次**工具调用**。Anthropic 叫它 tool use，OpenAI 叫它 function calling，说的是同一件事。这一块有三个字段要看。

- `name: "read_file"` 表示调用哪个工具。
- `input: {"path": "scores.csv"}` 是工具的参数。
- `id` 是这一次调用的编号。它在 `tool_use` 块里面，外层响应还有一个 `id`，那是整条消息的编号。

Python 读完文件后，把第一轮的 `content` 原样放进一条 `assistant` 消息，再追加一条带 `tool_result` 的 `user` 消息。这里的 `user` 是 Anthropic 放工具结果所用的消息角色，消息实际由 harness 组装。`tool_result.tool_use_id` 取自上一个 `tool_use.id`。如果模型在一轮请求读两份文件，即使两个工具名都是 `read_file`，各自的 ID 也能把结果和调用配对。 [Anthropic 工具调用文档](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls)

### 一次工具调用需要几次模型请求

对练习 C 这种由本地程序执行的工具，`stop_reason="tool_use"` 结束的是当前这次模型响应。第一次响应给出工具请求，Python 执行后要再发一次请求，模型才能看到结果并继续。只要下一轮就给出最终答案，这就是 **1 批工具请求、2 次模型调用**。

同一次响应可以包含多个 `tool_use`。比如模型一口气请求读 `spring.md` 和 `fall.md`，harness 可以并行读，也可以逐个读。Anthropic 要求每个调用都有对应的 `tool_result`，并把这一批结果一起放到下一条 `user` 消息里。两份结果还是只用一次模型请求发回去。 [Anthropic 并行工具调用文档（2026-11-30 查阅）](https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use)

**正常跑到最终答案时，模型调用次数 = 返回工具请求的轮数 + 1。** 如果两次工具请求在同一轮返回，一共调用模型 2 次。如果模型先列目录，看完目录后才在下一轮决定读哪个文件，工具请求占两轮，一共调用模型 3 次。所以 `n + 1` 里的 `n` 数的是有工具请求的轮数。

练习 C 只演示一次调用。碰到一批请求，我就在读文件之前停下来，免得漏掉其中几个调用的结果。第 1 篇的 agent loop 会收集这一轮的所有 `tool_use`，把结果一起送回去，再按停止条件决定是否继续。 [第 1 篇的 agent loop](../01-agent-loop/README.md#一次返回多个工具调用)

### 文件内容怎么进入下一轮上下文

练习 C 里，`scores.csv` 存在磁盘上，`messages` 是 Python 进程内存里的列表。第一次发请求时，列表里只有问题。Python 收到 `tool_use` 后读取 CSV，把读到的文本放进 `tool_result`，再把工具请求和结果依次追加到列表。第二次发请求时，三条消息一起发出去，模型这时才能看到四行分数。 [第一次请求](captures/anthropic-scores/request-1.json) · [第二次请求](captures/anthropic-scores/request-2.json)

这和我之前从零写 GPT-2 时的续写是一回事：bigram 只根据前一个 token 预测下一个，GPT-2 能用上下文窗口里更早的 token，但模型能用的只有这次输入里的 token。所以到了多轮对话，还要回答一个应用层的问题：**下一次调用时，哪些内容要放进模型的输入？** 这个例子里由 Python 组装历史，再交给 API。脚本退出后，内存里的列表就释放了。要跨进程继续，需要把所需历史保存下来，再在下次运行时加载。

假设下一轮我问「Dave 得了多少分？」只要把包含 `dave,68` 的工具结果继续带上，模型就能从历史里读到 68。这里保存的是读取当时的文本。即使磁盘文件后来改了，旧消息里的分数也不会跟着变。文件很大时，可以只读相关行，也可以保留路径、需要时再读。怎么决定保留、重读或压缩哪些内容，留到上下文工程专门讨论。 [路线图 2.3 管理上下文的手段](../../ROADMAP.md#23-管理上下文的手段)

### 每次都重发历史，缓存命中又是什么

上面说过，第二次请求要把第一次的问题和工具调用原样再发一遍，对话越长，每次重发的内容就越多。这一步省不掉：GPT 是在已有 token 后面续写，模型要往下写，就得处理前面的每一个 token。常说的「缓存命中」省的不是重发，而是服务器的计算。

```text
请求 1：[工具定义][system][问题]
请求 2：[工具定义][system][问题][tool_use][tool_result]
        └── 和请求 1 一字不差的开头 ──┘└──── 新增的 ────┘
               命中：不用重算                要重新算
```

服务器收到请求后，查一下这段开头最近有没有算过。查到了叫**命中**，直接用之前算好的结果；没查到叫**未命中**，从头算，再按设置存起来给后面的请求用。存下来的不是对话文本：Anthropic 的文档说，缓存期间放在内存里的是 KV cache 表示和哈希，过期后就删掉。这和我写 GPT-2 时生成阶段的 KV cache 是同一个思路，只是从一次生成的内部，延长到了下一个请求。

几个容易误会的地方：

- **历史照样要发。** 命中省的是计算，所以更便宜，第一个 token 也来得更快；请求里该带的内容一样不少。
- **看的是开头是否一字不差。** Anthropic 按 `tools`、`system`、`messages` 的顺序拼出前缀，用这段前缀算出的哈希去查缓存，而不是按对话来查。前面改了一个字，比如 system 里带上了当前时间，后面就全部用不上缓存。
- **缓存会过期。** Anthropic 默认保留 5 分钟，每用一次重新计时，也可以设成 1 小时。

**练习 C 为什么没有命中。** 两次响应的 `usage` 里，`cache_creation_input_tokens` 和 `cache_read_input_tokens` 都是 0，说明没有写入也没有读取缓存。Anthropic 要在请求里加 `cache_control` 才会缓存，练习里没有加。就算加了也不够长：Haiku 5.5 至少 512 token 的前缀才能缓存，第一次请求只有 415 个。文档说这种请求会照常处理，不报错，只是不缓存。

三家的做法（2026-11-30 查阅官方文档）：

| API | 要不要自己开启 | 前缀至少多长 | 在哪看命中了多少 |
| --- | --- | --- | --- |
| Anthropic | 要，在请求里加 `cache_control` | 按模型不同，Haiku 5.5 是 512 token | `usage.cache_read_input_tokens`；写入看 `cache_creation_input_tokens` |
| OpenAI | 不用，支持的模型默认开启 | GPT-5.6 及以后是 1,024 token | Responses API 的 `usage.input_tokens_details.cached_tokens` |
| Gemini | 隐式缓存在 Gemini 2.5 及以后的模型上默认开启；另有手动创建缓存对象的显式缓存 | 按模型是 2,048 或 4,096 token | `usage.total_cached_tokens` |

读缓存比普通输入便宜很多，写缓存反而略贵。以 Anthropic 为例，读是普通输入价的 0.1 倍，写入 5 分钟的缓存是 1.25 倍，具体倍数按模型不同。在我自己的任务上能省多少钱、快多少，留到上下文工程那篇实测。 [Anthropic 提示缓存](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) · [OpenAI 提示缓存](https://developers.openai.com/api/docs/guides/prompt-caching) · [Gemini 缓存](https://aistudio.google.com/docs/caching)

### Anthropic 和 OpenAI 的写法

三套 API 的区别只在字段名：工具定义、调用请求和执行结果各放在哪个字段里。工具名、说明、参数规则和读文件的实现，都是我自己写的。不管用哪一套，harness 都是先发工具定义，收到调用请求后在本地执行，再带上调用 ID 交回结果。表中的字段按 2026-11-30 查阅的官方文档整理。

| API | 带上 `read_file` 的参数规则 | 在第一次响应里找调用 | 把文件内容发回去 |
| --- | --- | --- | --- |
| Anthropic Messages | `tools[].input_schema` | `response.content` 中的 `tool_use`，`input` 是对象 | `user` 消息的 `content` 里放 `tool_result`，其 `tool_use_id` 是调用的 `id`。 [工具定义](https://platform.claude.com/docs/en/agents-and-tools/tool-use/define-tools) · [工具结果](https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls) |
| OpenAI Chat Completions | `tools[].function.parameters` | `response.choices[0].message.tool_calls`，`function.arguments` 是 JSON 字符串 | 补一条 `role: "tool"` 消息，`content` 是结果，`tool_call_id` 是调用的 `id`。 [API 文档](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create) |
| OpenAI Responses | `tools[].parameters` | `response.output` 中的 `function_call`，`arguments` 是 JSON 字符串 | 发 `function_call_output`，`output` 是结果，`call_id` 取自工具调用的 `call_id`。注意别填成 `fc_` 开头的 `id`，那是这个调用项自己的编号。 [函数调用文档](https://developers.openai.com/api/docs/guides/function-calling) |

放到 `scores.csv` 这个例子里，Anthropic SDK 给我一个 `{"path": "scores.csv"}` 对象，可以直接取 `input["path"]`。两套 OpenAI API 的参数需要先用 `json.loads(...)` 解成 Python 对象。Wippen 以后可以让适配层处理这些字段差异，内核拿到工具名、参数和调用 ID 后，照同样的步骤执行。

### 两轮 HTTP 往返的完整 JSON 正文

上面第一次运行只在终端留下了 `show()` 的摘要。下面是 **2026-11-30 用同一个脚本和 CSV 重跑**时抓到的四份 HTTP 正文。这次也算出了 `78.75`，消息 ID 和工具调用 ID 是这次重跑生成的。文件保留了 HTTP 客户端发送的请求正文和收到的响应正文，字节未改写。捕获范围是正文，HTTP 请求头里的 API key 不在里面。

- 第 1 轮：[完整请求](captures/anthropic-scores/request-1.json) · [完整响应](captures/anthropic-scores/response-1.json)
- 第 2 轮：[完整请求](captures/anthropic-scores/request-2.json) · [完整响应](captures/anthropic-scores/response-2.json)

1. **第 1 次请求**的 `messages` 只有原问题，`tools` 声明 `read_file` 和 `path` 参数。请求里还没有 CSV 内容。
2. **第 1 次响应**的 `stop_reason` 是 `tool_use`。在 `content[0]` 里可以看到调用 ID `toolu_01MgiMSy4fRe6RzuUxAWpiU1` 和文件名。
3. **第 2 次请求**的 `messages` 依次是原问题、带 `tool_use` 的 `assistant` 消息、带 `tool_result` 的 `user` 消息。文件正文出现在最后一条的 `content[0].content`，同一个调用 ID 填在旁边的 `tool_use_id`。
4. **第 2 次响应**的 `stop_reason` 是 `end_turn`。`content` 里先出现 `thinking` 块，再出现包含 `78.75` 的 `text` 块。这一次 API 返回的 `thinking` 字符串为空，但 `usage.output_tokens_details.thinking_tokens` 是 38：模型确实思考了 38 个 token，只是没有把思考内容返回。这 38 个 token 算在 `output_tokens` 的 112 里，照样计费。原因是 Claude 5 及以后的模型默认 `display: "omitted"`：思考块照样返回，但文本是空的，好处是流式输出时正文来得更快；完整的思考加密在 `signature` 里，多轮对话时原样发回去，服务器自己解密。想看可以设 `display: "summarized"`，拿到的是另一个模型写的摘要。文档说，不管怎么设，原始的思考过程都不会返回，为的是防止滥用。 [Anthropic Thinking 文档（2026-11-30 查阅）](https://platform.claude.com/docs/en/build-with-claude/thinking)

## 2. 定义与分层

我问「`scores.csv` 里平均分是多少？」时，模型先请求读取文件。我的 Python 程序读完后把内容发回去，模型才算出 `78.75`。沿着这两次调用，可以看清每个角色做了哪一步。 [第一次响应](captures/anthropic-scores/response-1.json) · [第二次响应](captures/anthropic-scores/response-2.json)

| 角色 | 在练习 C 里负责什么 |
| --- | --- |
| **模型** | 根据问题和工具说明，决定调用 `read_file`，并给出 `path="scores.csv"`。第二次收到 CSV 内容后，计算平均分并生成回答。 |
| **SDK** | Anthropic 的 Python SDK 提供 `client.messages.create(...)`。我把 `messages` 和 `tools` 交给它，它负责构造并发送 HTTP 请求，再把响应解析成可以用 `response.content` 读取的 Python 对象。 |
| **工具** | `read_file` 提供读文件的能力。`TOOLS` 里的定义告诉模型工具叫什么、参数怎么填。这里真正读成绩表的是 `main()` 中的 `sample.read_text()`。 |
| **框架** | 框架可以提供流程编排和状态管理等可复用组件。用框架搭建这个例子时，我可以把「请求模型」「读文件」「回传结果」配置成几个步骤，让框架负责在步骤间传递状态。练习 C 的这些步骤是我在 `main()` 里直接串起来的。 |
| **Harness** | `main()` 里负责组织执行的代码就是这个练习的 harness。它用 SDK 发出第一次请求，核对工具调用的数量、名称和参数，确认可以读成绩表才执行，再把结果连同调用 ID 加进 `messages`，发出第二次请求。 |

我在这里把 **agent 理解为模型加上 harness 后能够工作的整体**。比如把工具结果从 `messages` 里漏掉，模型就拿不到文件里的分数。决定有哪些工具可用、工具怎么执行、下一轮把哪些内容发回去，都属于 harness 的职责。 [练习 C 的代码](manual_tool_call.py#L47)

## 3. 组成地图

### 练习 C 里已经有的组件

我问「`scores.csv` 里平均分是多少？」时，`main()` 在一个函数里承担了 harness 的五项职责。 [练习 C 的代码](manual_tool_call.py#L47)

| 组件 | 在练习 C 里做什么 |
| --- | --- |
| **任务输入与模型调用** | 把问题 `QUESTION` 放进第一条 `user` 消息，选好 `MODEL`，带上工具定义和单次输出上限 `max_tokens`，通过 SDK 发出请求。 |
| **工具定义与执行** | `TOOLS` 让模型知道 `read_file` 接收 `path`。Python 核对工具名和参数，读取固定的成绩表，再给结果标上调用 ID。 |
| **上下文** | `messages` 初始只有问题。第一次请求结束后，我把模型的工具请求和 Python 读到的 CSV 文本追加进去，让第二次请求同时带上原问题和分数。 |
| **执行流程与结束条件** | 第一次响应只接受一个完整的样例读取请求。读完后再调一次模型，通过 `show()` 打印第二次响应的摘要，然后结束。 |
| **输出与日志** | `show()` 显示模型的文字回答，也打印工具名、参数、停止原因和 token 用量。从终端就能看到模型哪一轮请求读文件、哪一轮给出答案。 |

### 同一个任务变复杂以后

如果我接着问「把这个目录里的几份成绩表都读一遍，对比各班的平均分」，就会遇到更多决定。比如模型一次要读三份文件，或者读完一份之后才知道下一份在哪。harness 需要根据每轮的结果继续执行，也要知道什么时候停。

| 组件 | 要解决的问题 |
| --- | --- |
| **Agent loop 与错误处理** | 每轮根据响应决定继续还是结束。遇到工具请求就执行并回传，文件不存在时把错误交给模型，让它决定是否换个文件名。轮数或 token 达到预算时结束。 [路线图 1.2](../../ROADMAP.md#12-agent-loop-与停止条件) |
| **上下文管理** | 一次读多份长 CSV 时，挑哪些数据发给模型。可以只读取相关的行列、清理旧工具结果，或在需要时按路径重新读。多轮对话变长后，也可以把早期对话压缩成摘要。 [路线图 2.3](../../ROADMAP.md#23-管理上下文的手段) |
| **工具调度与扩展** | 有多个工具时，按名字找到实现、校验参数，再决定怎么执行。几份相互独立的文件可以并行读。需要接入外部工具时，可以用 MCP。 [路线图 M3](../../ROADMAP.md#m3工具与-mcp) |
| **权限与隔离** | 决定工具能读哪些路径、能否修改成绩表。需要批准的操作执行前先询问，沙箱限制工具进程能访问的资源。 [路线图 M7](../../ROADMAP.md#m7安全与访问控制) |
| **会话保存与恢复** | 如果处理到一半退出，把会话和进度存下来，下次能从已完成的步骤继续。恢复时再决定哪些历史要放进当前的 `messages`。 [路线图 9.2](../../ROADMAP.md#92-持久执行与人工介入hitl) |
| **观测与评测** | 分别记录模型和工具的耗时、调用结果和结束原因。在同一批任务上检查结果，比如成绩表的平均分算得对不对、缺文件时能不能合理结束。 [路线图 M10](../../ROADMAP.md#m10评估与可观测性) |

我在第 1 篇把固定的两次请求改成由模型响应驱动的循环，加上了轮数上限和累计 token 停止阈值，也能处理同一轮返回的多个工具请求。 [第 1 篇：手写 agent loop](../01-agent-loop/README.md)

## 4. 对照真实的 harness

我还是用 `scores.csv` 来问平均分，假设文件就在各自的工作目录里。只有第 1 篇那一栏是真跑过的实验，当时还问了谁的分数最低。另外四个项目我没有实际运行，下面的调用是按 2026-11-30 查阅的官方文档和公开源码推出来的。

| Harness | 模型可以发出什么请求 | Harness 怎么执行、回传什么 |
| --- | --- | --- |
| **Codex CLI** | 用 shell 工具 `exec_command`，例如提交 `{"cmd":"cat scores.csv"}`。 | Codex 在工作目录里运行这条命令，运行时受沙箱和审批规则限制。文件内容出现在命令输出里，由 Codex 包装成工具结果。因为跑的是 shell，模型也可以直接用 `awk` 这类命令算平均分，不用把整个文件读回来。 [命令执行源码](https://github.com/openai/codex/blob/main/codex-rs/core/src/tools/handlers/unified_exec/exec_command.rs) · [沙箱与审批文档](https://developers.openai.com/codex/agent-approvals-security) |
| **Claude Code** | 用内置的 `Read` 读取 `scores.csv`。长文件可以用 `offset` 和 `limit` 分段读。 | Claude Code 按文件访问权限处理请求，把读到的内容作为工具结果交回循环。默认权限模式下，读工作目录里的文件不需要我批准。 [Read 工具](https://code.claude.com/docs/en/tools-reference#read-tool-behavior) · [权限规则](https://code.claude.com/docs/en/permissions#permission-system) · [Agent loop](https://code.claude.com/docs/en/how-claude-code-works#the-agentic-loop) |
| **OpenCode** | 用 `read`，例如传 `{"path":"scores.csv"}`。也可以传 `offset` 和 `limit`。 | 工具按读取权限检查路径，返回带行号的内容。读到分页边界时，结果会告诉模型可以从哪个 `offset` 继续读。 [工具文档](https://opencode.ai/docs/tools/#read) · [read 实现](https://github.com/anomalyco/opencode/blob/dev/packages/core/src/tool/plugin/read.ts) |
| **DeepSeek Harness** | 在启用文件工具插件的配置里，用 `read`，例如传 `{"file_path":"scores.csv"}`。也支持 `offset` 和 `limit`。 | DeepSeek Harness 的工具都是插件：文件插件把 `read` 登记到工具表里，loop 按名字查表找到它，读出带行号的文本。调用和结果都记成会话事件，也就是一条条往后追加的日志，下一轮从日志拼出历史。 [read 实现](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/fs/tool-fs/src/read.ts) · [工具调度](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/subsystems/tools.md) · [会话与 loop](https://github.com/deepseek-ai/deepseek-harness/blob/master/docs/subsystems/core.md) |
| **第 1 篇的 agent loop** | 实验里模型调用 `read_file`，传入 `{"path":"scores.csv"}`。 | `execute()` 按名字找到实现，`read_file()` 确认路径在工作目录内后读取 UTF-8 文本，超过字符上限就截断。loop 按调用 ID 把 `tool_result` 放回 `messages`，再请求模型。实验中模型用返回的文本算出了 `78.75`。 [第 1 篇代码](../01-agent-loop/agent.py) · [实验记录](../01-agent-loop/README.md) |

### 和第 1 篇对照

- **读到多少内容，由工具决定。** 这份 CSV 很短，整个文本可以放进结果。文件变大后，第 1 篇的 `read_file` 只返回截断后的开头。Claude Code、OpenCode 和 DeepSeek Harness 的文件工具支持指定读哪一段，模型可以根据已有内容决定接下来要不要读下一段。
- **工具能访问什么，由执行层决定。** 第 1 篇的路径检查写在 `read_file()` 里，`run_python` 不受它限制，默认先问我是否同意，然后以本机进程的权限运行。上面几家把限制放在执行那一层：Codex 用沙箱和审批规则管住命令进程，Claude Code 和 OpenCode 在工具执行前按权限规则检查。 [第 1 篇的路径检查](../01-agent-loop/tool_io.py#L51) · [第 1 篇：我注意到的一个漏洞](../01-agent-loop/README.md#我注意到的一个漏洞)
- **来回两步可以变成循环。** 模型发出工具请求，harness 执行，再把结果发回模型。拿到 CSV 后，模型可以回答，也可以继续请求另一个工具。第 1 篇直接往内存里的 `messages` 追加结果。DeepSeek Harness 把工具调用和结果记为会话事件，后续步骤再从日志组装历史。两种实现都能让下一轮模型用上刚读到的分数。

## 5. 我的回答：介绍一下 harness

**Harness 是模型之外、让模型真正完成任务的那层程序：它决定每次把什么发给模型，执行模型请求的工具，把结果送回去，如此循环，直到任务完成或触发停止条件。** 所以常说 Agent = Model + Harness：模型负责判断下一步做什么，harness 负责真正去做，也决定哪些事能做。

具体来说，harness 管这几件事：

- **循环**：调用模型、执行工具、回传结果，判断什么时候停；
- **上下文**：每次请求带上哪些历史，太长了怎么取舍；
- **工具**：提供哪些工具，怎么执行；
- **安全**：哪些操作要先批准，工具在什么环境里运行；
- **记录**：整个过程怎么留痕，出了问题怎么复盘和恢复。

比如问「`scores.csv` 里平均分是多少？」：harness 把问题和 `read_file` 的说明发给模型；模型请求读这个文件；harness 读出内容发回去；模型算出 78.75。模型自己一个文件都没碰过。
