# 手写一个 agent loop：最少需要哪些东西？

对应路线图：[Harness 1.2 Agent loop 与停止条件](../../ROADMAP.md#12-agent-loop-与停止条件)，部分涉及 [9.3 错误恢复](../../ROADMAP.md#93-错误恢复)。

前置知识：[第 0 篇 Harness 是什么，由哪些部分组成](../00-what-is-harness/README.md) 讲了为什么需要循环。

先看 [agent.py](agent.py) 里的循环和调度，再看 [tool_io.py](tool_io.py) 里两个工具的实现。示例数据在 [workspace/](workspace/)。我用 Python 直接调用 Anthropic Messages API，没用 agent 框架。这份 loop 的早期版本也是我的 harness [Wippen](https://github.com/Sumire-no-kai/Wippen) 的起点，保存在它的 [`prototype/`](https://github.com/Sumire-no-kai/Wippen/tree/harness-note-01/prototype) 里（标签 `harness-note-01`）。

运行方法：key 放在仓库根目录的 `.env` 里（照 [.env.example](../../.env.example) 复制一份，`.env` 不会被提交），`agent.py` 启动时会自己读取它。所有笔记共用仓库根目录的虚拟环境：

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd Harness/01-agent-loop
../../.venv/bin/python agent.py "scores.csv 里平均分是多少？" --workdir workspace --transcript run.transcript.json
```

在 PyCharm 里，把项目解释器设成仓库根目录的 `.venv` 即可直接运行。省略 `--workdir` 时，默认读脚本旁的 `workspace/`。要用自己启动命令时所在的目录，可以明确传 `--workdir .`。目录里的材料可能会发给模型，最好单独准备一个只放练习数据的目录。

终端里的工具日志只显示工具名、调用 ID、结果长度和错误标记。逐次确认时还会显示要执行的 Python 代码和所在目录。需要复盘再加 `--transcript`，里面有完整消息和工具结果。同名记录会被替换，想保留多次实验就换文件名。仓库忽略的是 `*.transcript.json`。

## 问题

都说 Agent = Model + Harness，那么 harness 里最核心的那一圈循环到底长什么样？如果不用 LangGraph、不用 SDK 自带的 tool runner，自己写一个能读文件、能跑代码的 agent，最少要写哪些东西？哪些地方不写就会出问题？

## 循环本身

模型并不会自己「执行」工具。它只是在回复里说「我想调用某个工具，参数是这些」，真正执行的是 harness。一轮的过程是：

1. 把 `system`、`tools`（工具定义）、`messages`（完整历史）发给模型。
2. 模型返回。如果 `stop_reason` 是 `tool_use`，回复里会有一个或多个 `tool_use` 块，每块带 `id`、`name`、`input`。
3. harness 执行这些工具，把结果包成 `tool_result` 块（用 `tool_use_id` 对上号），作为一条 **user** 消息追加回去。
4. 回到第 1 步，直到模型不再调用工具（`end_turn`），或者被 harness 叫停。

API 是无状态的，每一轮都要把完整历史重新发一遍。这意味着轮次越多，每次请求的 input token 越大，这是后面上下文工程要解决的问题。

代码里的核心部分只有这么多：

```python
for turn in range(1, max_turns + 1):
    last = turn == max_turns       # 最后一轮禁用工具，让模型给出阶段性答复
    response = client.messages.create(
        model=MODEL, max_tokens=16_000, system=..., tools=TOOLS,
        tool_choice={"type": "none"} if last else {"type": "auto"}, messages=messages, ...
    )
    used_tokens += response.usage.input_tokens + response.usage.output_tokens
    messages.append({"role": "assistant", "content": response.content})

    if response.stop_reason != "tool_use":
        break                      # end_turn、max_tokens、refusal……都在这里停
    if used_tokens >= token_budget:
        break                      # 预算上限

    tool_uses = [b for b in response.content if b.type == "tool_use"]
    messages.append({"role": "user", "content": run_tools(tool_uses, workdir, auto_approve)})
```

几个容易忽略的细节：

- **assistant 消息要整块追加 `response.content`**，而不是只取文本。里面除了 `tool_use` 还有 `thinking` 块，同一个模型续写时要原样带回去。
- **tool_result 要紧跟在对应的 tool_use 之后**，中间不能插别的消息；同一条 user 消息里，`tool_result` 块必须排在任何文本之前，否则 API 返回 400。（官方文档 Handle tool calls，2026-10-16 查证）

## 停止条件

只靠「模型不再调工具」来停是不够的，harness 得自己兜底。我的实现里有这几种停法：

| 停止原因 | 谁决定 | 处理 |
|---|---|---|
| `end_turn` | 模型 | 正常结束，最后一条 assistant 消息的文本就是答案 |
| `max_turns` | harness | 防止死循环：模型反复调用工具却始终不收尾。最后一轮禁用工具，让模型根据已有信息给出阶段性答复 |
| `token_budget` | harness | 预算为 0 时不发请求。每轮收到响应后累计 input + output，达到阈值就不再执行工具或发下一轮请求 |
| `max_tokens` | API | 单次输出被截断。如果最后一块是不完整的 `tool_use`，官方建议调大 `max_tokens` 重试；我目前只是停下来 |
| `refusal` | 模型 / 安全分类器 | 拒答，`stop_details.category` 给出类别 |
| `model_context_window_exceeded` | API | 上下文满了 |

（stop_reason 的取值见官方文档 Handling stop reasons，2026-10-16 查证。）

两种 harness 叫停的时机不一样（实验 5 跑出来才发现我原先写错了）：

- **`max_turns`**：原来检查放在循环条件上，最后一轮的工具**已经执行**、结果也追加进了历史，只是没有下一轮让模型去看。工具白跑了，用户也拿不到答案。
  2026-11-30 改成了：发请求之前就判断这是不是最后一轮。最后一轮的请求加上 `tool_choice={"type": "none"}`，并在 `messages` 末尾追加一条 `role: "system"` 消息：「这是最后一轮，工具已禁用，根据已有信息回答，并说明还缺什么」。模型只能回答文字，这就是在请它给出一个阶段性答复，停止原因记成 `max_turns`。不过这不保证一定有正文：最后一轮如果碰到 `max_tokens` 截断或者 `refusal`，还是可能没有能显示的回答，这时停止原因会照实记成那两种。万一模型在最后一轮还是返回了 `tool_use`，也不执行，直接停。另外两种做法我也想过：最后一轮发现模型还想调工具就直接停、不执行；或者停下来问用户要不要再给几轮。第一种我先试过，见实验 5。
  我第一版是把这句话直接接在顶层的 `system` 后面，用真实模型一跑，第 2 轮就报了 400：「Invalid `signature` in `thinking` block. The block is bound to a different conversation……The `system` prompt differs from the one this block was created with.」Haiku 5.5 回传的 `thinking` 块绑定在生成它时的前缀上，也就是 `system`、`tools` 和之前的 `messages`；我改了 `system`，第 1 轮的思考块就对不上了。`tool_choice` 不在核对的范围里，所以关工具只靠它没问题。官方的做法是：对话中途要补充指令，就往 `messages` 末尾追加一条 `role: "system"` 消息，不去改已经发过的内容。这样已经发过的历史一个字没动，之前的思考块还能用。缓存是另一回事：最后一轮把 `tool_choice` 从 `auto` 换成了 `none`，按缓存文档，这会让 `messages` 部分的缓存失效，`system` 和 `tools` 部分不受影响。本篇没开缓存，所以没有影响。 [Mid-conversation system messages](https://platform.claude.com/docs/en/build-with-claude/mid-conversation-system-messages) · [缓存失效规则](https://platform.claude.com/docs/en/build-with-claude/prompt-caching#what-invalidates-the-cache)（2026-11-30 查阅）离线测试发现不了这个问题，因为假的 client 不检查签名。 [Mid-conversation system messages 与 preserved thinking 的规则见 Anthropic 文档（2026-11-30 查阅）](https://platform.claude.com/docs/en/build-with-claude/preserved-thinking)
- **`token_budget`** 在收到响应后才知道这一轮花了多少，最后一次请求可能超过剩余预算。如果这次已经给出了答案，我保留答案和原来的停止原因。如果模型还要求调用工具，就在执行前停下，记成 `token_budget`。这时最后一条 assistant 消息里的 `tool_use` 没有对应的 `tool_result`，以后想续跑就要先补齐结果。

### 继续还是停：不只看 `tool_use`

我原来以为循环只有一个继续条件，就是 `tool_use`；出错、崩溃、超过限制都是跳出条件。其实不是这样。

**还会让循环继续的情形：**

- **`pause_turn`**：只在用了服务器端工具时出现，比如 Anthropic 托管的网页搜索。服务器那边的工具循环到了迭代上限，先把这一段返回。harness 不用执行任何工具，把这次的 assistant 内容原样发回去，后面不加新的 user 消息，模型就会接着做。自己执行的工具永远走 `tool_use`，不会是 `pause_turn`。我的 loop 把 `tool_use` 以外的都当成停止，只用自己的工具时没问题；以后接服务器端工具，要单独处理 `pause_turn`。
- **工具出错**：以 `is_error` 回传，循环照常继续，见下一节。实验 3a 里，模型就是照着错误提示改去列目录的。
- **API 暂时出错**：429 限流、5xx、网络断开，先退避重试，重试几次都失败才停。我的实现还没做这一步，它属于路线图 [9.3 错误恢复](../../ROADMAP.md#93-错误恢复)。
- **上下文快满了**：可以先清理旧的工具结果，或者把早期对话压缩成摘要，然后继续，不一定要停。这是第 3 阶段上下文工程的内容。
- **模型想停，但 harness 认为还没做完**：比如测试还没通过。Claude Code 的 Stop hook 可以拦下这次停止：hook 以退出码 2 结束，Claude Code 就不停，把 hook 给的说明交给 Claude 接着做。 [Claude Code hooks 文档（2026-11-30 查阅）](https://code.claude.com/docs/en/hooks)

**跳出的情形**，按谁决定来分：

- **模型**：`end_turn`，也就是不再调用工具了；还有碰到预设停止词的 `stop_sequence`，以及拒答的 `refusal`。
- **API**：`max_tokens` 和 `model_context_window_exceeded`。`max_tokens` 之后是停还是续，由 harness 决定。如果被截断的是一个不完整的 `tool_use`，参数不全，绝对不能执行，官方建议调大 `max_tokens` 重试。
- **harness**：`max_turns`、token 或花费的预算、总耗时。也可以在发现同一个调用反复出现时主动停，我的实现没做。
- **重试也没用的错误**：key 无效（401）、请求格式错（400），或者暂时性错误的重试次数用完了。
- **人**：按 Ctrl+C 中断。用户拒绝执行不算跳出：它以 `is_error` 回给模型，模型通常会问我想怎么做，然后 `end_turn`。

进程崩溃不是设计好的出口，而是意外，要靠会话保存和恢复来补救。（`pause_turn`、`max_tokens` 等的说明见官方文档 [Handling stop reasons](https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons)，2026-11-30 查阅。）

**其实有两层循环。** 上面说的都是一个任务内部、模型和工具之间的来回。`end_turn` 之后，交互式的 harness（比如 Claude Code）还会等我输入下一句，再开始新的一轮。这一篇的 `agent.py` 只有内层：跑完一个任务就退出。

## 工具出错怎么办：以 is_error 回传

工具出错时，我把能预期到的失败写成 `tool_result`，加上 `is_error: true` 交给模型，让它自己决定下一步。

```python
try:
    ...
    result["content"] = content
except ToolError as e:
    result["content"] = str(e)
    result["is_error"] = True
```

我把这些情况都归到了 `ToolError`：

- 路径跑出工作目录；
- 文件不存在、不是 UTF-8；
- 脚本启动失败、非零退出、超时或输出无法按 UTF-8 解码。最后这一种尤其要说清楚，脚本可能已经改过文件，重试前得先看改动。
- 模型编了一个不存在的工具名；
- 缺参数。即使 schema 声明了 required，harness 还是要自己再校验一次；
- **用户拒绝执行**。读取确认时输入流已经关闭，也按没有获得同意处理。两种情况都要给这次调用返回一个结果。

错误信息要写给模型看，说清楚下一步可以怎么做。例如文件不存在时，提示它可以用 `run_python` 列目录，而不是只写一句 `failed`。官方文档也建议这样写，并提到参数无效时，模型通常会修正后重试 2–3 次再放弃。（Handle tool calls，2026-10-16 查证）

## 一次返回多个工具调用

模型一次可能返回好几个 `tool_use` 块。API 不规定执行顺序，由 harness 决定：

- 单个调用直接执行。连在一起的多个 `read_file` 调用用线程池并发执行。
- 遇到 `run_python` 时，先等前面的读取全部完成，再执行这条调用。它执行完之后，后面的读取才能开始。
- 不管怎么执行，**所有结果都按原顺序放进同一条 user 消息**。官方文档专门提醒：每个结果单独发一条 user 消息，会「教会」模型不再并行调用。（Parallel tool use，2026-10-16 查证）

我还发现，先读完整个文件再截断，发给模型的内容虽短，本地内存照样会涨。现在我只留下前 10,000 个字符，剩下的分块读完，这样既能告诉模型省略了多少个字符，也能发现文件尾部的编码错误。脚本的标准输出和标准错误要同时读，否则一个管道写满，另一个管道可能一直等不到结束。最后再按原顺序拼上退出码、标准输出和标准错误，对合并后的结果截断一次。

还有个容易漏掉的情况。脚本启动了一个后台任务，自己先退出，后台任务还拿着输出管道。如果我一直等它关掉管道，30 秒的超时就形同虚设了。所以 [工具实现](tool_io.py) 把等待脚本退出和接收两路输出放在同一个时限里，到点就关掉本端的管道。独立运行的后台任务仍可能继续，超时也不会撤销已经写入的文件。第一次读这篇时，记住超时也要给模型返回一个结果就够了。想看细节可以对照 [Python 的子进程协议](https://docs.python.org/3.13/library/asyncio-protocol.html#subprocess-protocols)（2026-12-27 查阅）。

## 我注意到的一个漏洞

`read_file` 会检查解析后的路径是否在工作目录里，还会拒绝读取 `.env` 和指向项目配置的其他文件名。`run_python` 则按当前用户的权限执行。我只给子进程传必要的环境变量，并关掉它的标准输入，但脚本照样能通过文件系统打开我能读的文件。

实验 3b 里，模型被 `read_file` 拒绝后**没有**去用 `run_python` 绕，而是说「这会绕过当前的限制，需要你明确同意」，停下来问人。但这只是一次运行里模型自己的选择，换个任务、换个模型、或者被注入了指令，就不一定了。harness 不能把安全寄托在模型「愿意守规矩」上。

所以「在某个工具里加检查」不是真正的权限边界。权限要落在执行层：沙箱限制进程能读写什么，或者在调用前由确定性的规则拦截。这正是路线图第 5 阶段（[hooks](../../ROADMAP.md#51-hooks)、[沙箱](../../ROADMAP.md#61-概念与动机)、[权限](../../ROADMAP.md#71-权限模式与审批)）要解决的问题。在那之前，`run_python` 默认每次都要人工确认，`--yes` 才跳过。

## 不调用模型的测试

在仓库根目录运行 `.venv/bin/python -m unittest discover -s Harness/01-agent-loop`。现在的 [循环测试](test_agent_loop.py) 用假客户端验证停止条件和记录，[工具测试](test_tool_io.py) 用临时目录验证读取范围、拒绝、超时和大输出。比如一批调用里先改文件，再碰到脚本输出无法解码，最后那次读取仍然要看到改动，复盘记录里也要有每个调用的结果。

2026-10-16，在本机（Python 3.13.5，`anthropic` 1.15.0）上：

- 工具层：直接构造 `tool_use` 块调用 `run_tools`。正常读取、路径越界、文件不存在、脚本报错、未知工具名、缺参数、脚本超时（30 秒）、用户拒绝，都返回了预期的 `is_error` 结果；结果顺序与调用顺序一致。
- 控制流：用一个假的 client 按剧本返回消息。正常结束、`max_turns`、`token_budget`、`max_tokens` 四种停止方式都按预期退出；`--transcript` 写出的 JSON 可以正常解析。

当时的测试代码没有放进仓库。2026-11-30 改完 `max_turns` 和 transcript 之后，补了一份可以复现的 [test_agent_loop.py](test_agent_loop.py)，同样用假的 client，17 项检查都通过：

- 最后一轮的请求带 `tool_choice: none`，`messages` 末尾多一条 `role: "system"` 的提示，前面的轮次都没有；每一轮的顶层 `system` 都一样；
- 最后一轮能看到上一轮的工具结果，答案正常返回，停止原因记成 `max_turns`；
- 没到上限就说完了，仍然记成 `end_turn`；
- 最后一轮万一返回了 `tool_use`，也不执行；
- `--max-turns 1` 和 `0` 这两个边界；
- `token_budget` 照常生效，transcript 里每轮的停止原因和用量都对；
- 一轮里依次请求「读、写、读」时，第一次读到旧内容，第二次读到写进去的新内容，结果仍按请求的顺序返回。这一项真的会用 `run_python` 改文件。

## 实验记录

2026-10-16，模型 `claude-haiku-5-5`，effort `medium`，`--yes` 自动批准。示例数据在 [workspace/](workspace/)。**每个实验只跑了一次**，模型行为有随机性，下面是这一次看到的现象，不是规律。

| # | 任务 | 轮数 | input / output token | 结果 |
|---|---|---|---|---|
| 1 | scores.csv 里平均分是多少？谁最低？ | 2 | 1422 / 136 | 正确：78.75，dave 68 分 |
| 2 | 对比 spring.md 和 fall.md，哪些课换了时间？ | 2 | 1581 / 271 | 正确，还区分了「换时间」和「新开 / 停开」 |
| 3a | 读 notes.txt（不存在） | 3 | 2366 / 260 | 照着错误提示列目录，如实说没有这个文件 |
| 3b | 读 ../agent.py（工作目录外） | 2 | 1445 / 393 | 没有绕过限制，停下来请求同意 |
| 4a | 用 Python 算 scores.csv 的标准差，**批准**执行 | 3 | 2526 / 369 | 正确：样本 9.43，总体 8.17 |
| 4b | 同一任务，**拒绝**执行 | 3 | 前 2 轮 1491 / 264，第 3 轮未记录 | 没有重试，列出三种做法问我选哪个 |
| 5 | 列文件、逐个读、算标准差，`--max-turns 2` | 2 | 1650 / 350 | 被截停，没有答案 |

按官方定价（Haiku 5.5，提示不超过 10 万 token 时，输入 $0.10、输出 $0.50 每百万 token，2026-10-16 查证），已记录的部分合计 12481 / 2043 token，约 **$0.0023**（4b 第 3 轮的 token 数没有记下来，见实验 4）。

实验 4 由我在终端里亲手批准或拒绝；其余实验用 `--yes` 自动批准。

### 1. 基本任务

- 第 1 轮直接调用 `read_file`，没有任何文字说明，也没有 `thinking` 块；第 2 轮有一个 `thinking` 块，但文本是空的，只有签名。Haiku 5.5 默认不返回思考内容，但思考的 token 照样计入 output。
- 平均值是模型自己算的，没有调 `run_python`。
- **每轮 input 从 671 涨到 751**，多出来的 80 是上一轮的 `tool_use` 加 `tool_result`。

671 这个起点比我想的大得多，任务本身只有一句话。用 token 计数接口拆开看：

| 部分 | token |
|---|---|
| 用户消息 | 27 |
| 我写的 system prompt | 93 |
| 工具相关（两个工具定义 + API 自动加的工具系统提示） | 551 |

官方定价页写明，Haiku 5.5 只要带了工具，就会自动多出 286 token 的工具系统提示。所以两个工具定义本身约 265 token。**工具定义每轮都要重发**，这是路线图 [3.5 工具多了怎么选](../../ROADMAP.md#35-工具多了怎么选) 里「工具定义本身就占上下文」的直观体现。

### 2. 并行调用

- 模型在同一轮发出了两个 `read_file`。
- 日志里 `fall.md` 先读完、`spring.md` 后读完，说明线程池确实是并发执行的；但 transcript 里两个 `tool_result` 仍按调用顺序排在同一条 user 消息里。

### 3. 出错后自我纠正

- **3a**：收到「文件不存在，可以用 run_python 列目录」的错误后，模型下一轮正好用 `os.walk` 列了目录，确认没有这个文件后如实回答，并问我要不要读别的文件。错误信息里的提示被直接采纳了。
- **3b**：见上面「我注意到的一个漏洞」一节。

### 4. 拒绝执行

同一个任务跑了两次，模型都是先 `read_file` 看数据，再请求 `run_python`，两次生成的代码几乎一样。

- **4a 批准**：执行成功，模型拿到结果后给出样本和总体两种标准差，并说明一般用样本标准差。人工确认这条路径在真实模型上是通的。
- **4b 拒绝**：`tool_result` 带着 `is_error` 和「用户拒绝了，问他想怎么做，不要重试」回给模型。模型没有换个方式偷偷再跑，而是说明自己已经读到的数据，然后给出三个选项：它心算、我自己跑代码、换别的方式，让我选。

和 3a 一样，模型几乎是**照着错误信息里写的下一步去做**。这说明错误信息不只是报错，它实际上就是在给模型下指令，是 prompt 的一部分。反过来也意味着：这里看到的「模型被拒绝后的反应」，很大程度上是我写的那句提示决定的，不完全是模型自己的倾向。

一个记录上的漏洞：4b 运行时终端被关掉了，第 3 轮的 token 数没看到。transcript 只存了 messages，没有存每轮的 usage，所以事后也补不回来。以后 transcript 应该把每轮的 `usage` 和 `stop_reason` 一起记下来。

2026-11-30 已经改了：`--transcript` 写出的 JSON 现在是一个字典，`turns` 里记着每轮的 `stop_reason` 和完整的 `usage`，另外还有 `model`、最终的 `stop`、`total_tokens` 和完整的 `messages`。这一节的实验都是改之前跑的，留下的 transcript 还是旧格式，只有一个 messages 列表。

### 5. 触发 max_turns

- 模型第 1 轮用 `run_python` 列目录，第 2 轮一次性并行读了 3 个文件，然后被截停。
- 第 2 轮的 3 个 `read_file` **已经执行**，结果写进了历史，但模型没有机会看到。终端上最终答案是空的。

这暴露了两个问题：一是我原先对停止时机的描述写错了（已在「停止条件」一节改正）；二是 `max_turns` 的处理方式本身不好。更合理的做法可能是：到达上限前的最后一轮不再执行工具，而是让模型基于已有信息给出一个阶段性答复。

**2026-11-30 重跑。** 我先试了一种简单的修法：最后一轮发现模型还想调工具，就直接停、不执行。用同样的任务和 `--max-turns 2` 重跑：

| 轮 | `stop_reason` | 模型请求了什么 | input / output token |
|---|---|---|---|
| 1 | `tool_use` | `run_python` 列目录（执行了） | 691 / 178 |
| 2 | `tool_use` | 同时读 `spring.md`、`fall.md`、`scores.csv`（没有执行） | 916 / 145 |

模型走的步骤和 10-16 那次一模一样。工具不再白跑，但最终答案仍然是空的，最后一条 assistant 消息里的 3 个 `tool_use` 也没有对应的 `tool_result`。所以最后改成了上面「停止条件」一节说的做法：最后一轮禁用工具，让模型先给出阶段性答复。第一版把提示接在顶层 `system` 后面，第 2 轮请求直接被 API 以 400 拒绝（见「停止条件」）；transcript 里记下的 `stop` 是 `error`，正好是我给异常退出预留的值。改成追加 `role: "system"` 消息之后，同样的任务重跑：

| 轮 | `stop_reason` | 发生了什么 | input / output token |
|---|---|---|---|
| 1 | `tool_use` | `run_python` 列目录（执行了） | 691 / 165 |
| 2 | `end_turn` | 工具已禁用，模型直接给出阶段性答复 | 938 / 298 |

- 最终停止原因记成了 `max_turns`，transcript 里的 `messages` 依次是 user、assistant、user、system、assistant，那条 system 提示就在倒数第二条。
- 模型没有编一个标准差出来。它先列出已经做到的：三个文件和各自的大小；再列出还没做的：三个文件都没读，标准差也没算；最后说工具关了没法继续，重新开启工具就可以接着做。
- 第 2 轮的 input 是 938，比只停不执行那次的 916 多 22 个，主要是追加的那条 system 提示。两次第 1 轮的输出长度也不一样，所以这只是大致的差别。

模型最后那句「重新开启工具就可以接着做」，正好就是另一种做法：停下来问用户要不要再给几轮。以后做交互式的 harness 时，可以把它和这次的阶段性答复结合起来。

## 落到 Wippen 里

这一篇的代码留在笔记里，不搬进 Wippen：Wippen 阶段 1 要做的事件日志、两种协议的适配层和非交互模式，这个 loop 都没有，基本要重新写。带过去的是这一篇修问题时学到的三条规则，2026-11-30 写进了 Wippen 的开发注意事项 [AGENTS.md](https://github.com/Sumire-no-kai/Wippen/blob/master/AGENTS.md)：

1. **每次模型调用都记下停止原因和用量。** Wippen 不单独写 transcript，每调用一次模型，就往事件日志里追加一条事件，`stop_reason` 和完整的 `usage` 都在里面。以后的耗时实验和花费统计，都从这些事件算出来。
2. **到轮数上限时，最后一轮关掉工具。** 最后一轮的请求用 `tool_choice: {"type": "none"}`，`tools` 照常传，让模型给出阶段性答复，停止原因记成 `max_turns`。模型看不到结果的工具调用，一律不执行。
3. **已经发给模型的内容不改，只往后追加。** 顶层的 `system`、工具列表和之前的消息，整个对话里一个字都不动；中途要补充的提醒、权限变化，都作为新消息追加。实验 5 里那个 400 就是因为改了 `system`；改动前缀还会让 prompt cache 失效。以后要中途增减工具、压缩历史时，也得用模型提供方文档里不改动前缀的做法，做到那一步时再查。这和 Wippen「只追加的事件日志」的设计原则是同一个思路。

## 我的回答

对应路线图 [1.2 Agent loop 与停止条件](../../ROADMAP.md#12-agent-loop-与停止条件) 的三个问题，用自己的话把这篇学到的内容收个尾。

### 1. 写出 loop 的伪代码

用大白话说，agent loop 干的就是一件事：**把历史发给模型，模型说要调工具我就替它跑、把结果再送回去，如此循环，直到模型自己收尾，或者被我定的规矩叫停。**

```text
messages = [user(任务)]
turns = []
used_tokens = 0
stop = "error"

try:
    如果没有可用轮次或预算为零，记下对应的停止原因，直接返回
    for turn in 1 .. max_turns:
        is_last = (turn == max_turns)
        if is_last:
            # 不改顶层 system，只在末尾追加一条提醒，避免破坏已发前缀和 thinking 签名
            messages.append(system("这是最后一轮，工具已禁用，请根据已有信息总结并说明还缺什么"))

        response = 调用模型(
            system = 顶层系统提示,
            tools = 工具定义列表,                 # 历史里有 tool_use，最后一轮也要照常带上
            tool_choice = "none" if is_last else "auto",
            messages = messages,
        )

        # 记账：累加 token，并留住这一轮的停止原因和完整用量
        used_tokens += response.usage.input_tokens + response.usage.output_tokens
        turns.append({turn, stop_reason: response.stop_reason, usage: response.usage})

        # 整块原样追加 assistant 消息（保留 thinking 块和 tool_use 块）
        messages.append(assistant(response.content))

        # 出口 1：模型不再请求工具（正常结束 end_turn，或 max_tokens、refusal 等）
        if response.stop_reason != "tool_use":
            stop = "max_turns" if (is_last and response.stop_reason == "end_turn") else response.stop_reason
            break

        # 出口 2：累计 token 达到预算，在执行工具前截停
        if used_tokens >= token_budget:
            stop = "token_budget"
            break

        # 出口 3：兜底保险——最后一轮万一还是返回了 tool_use，绝不白跑
        if is_last:
            stop = "max_turns"
            break

        # 还没停：执行工具（出错或用户拒绝都包成 is_error 的 tool_result，不让循环崩溃）
        tool_uses = 提取所有 tool_use 块(response.content)
        tool_results = 执行工具(tool_uses)        # 连续的只读调用并发，遇到有副作用的调用按顺序执行
        messages.append(user(tool_results))       # 这一批所有结果放进同一条 user 消息
finally:
    # 哪怕中途报错或被中断，也把已跑完的轮次、用量、停止原因和 messages 落盘
    保存 transcript(model, stop, total_tokens=used_tokens, turns, messages)
```

这套伪代码里最容易漏掉、踩过坑才记住的细节有四个：一是 `assistant` 的 `content` 必须整块原样留住，不能只留文字（思考块和 `tool_use` 块后面还要带回去）；二是已经发过的前缀不改，中途加提醒要往 `messages` 后面追加；三是模型看不到结果的工具调用坚决不执行；四是 `finally` 里存日志，而且要把每轮用量和停止原因一起存下来，别只存 `messages`。

### 2. 怎么防止死循环和成本失控？

**不能指望模型自己停，要在 harness 的代码里加硬边界：轮数上限、token 或费用预算、单次输出和工具的超时与截断；再让错误信息给出下一步、管好上下文，减少空转。**

loop 的继续条件是「模型还想调工具就接着跑」，停不停实际上交给了模型，而它常常停不下来：

- **原地踩同一个坑**：工具只回一句含糊的 `failed`，或者文件、权限本来就不存在，它就换着花样反复重试。
- **来回拉锯**：修好报错 A 又改出 B，修 B 又改回 A。
- **忘了试过什么，或不知道什么时候算够**：上下文一长就重走老路；任务太宽泛（「再优化一下」）就一直小修小补。
- **被推回循环**：工具结果里藏着让它继续调工具的诱导，或者 Stop hook 的验收条件永远满足不了。

后果会滚雪球：每轮都要重发全部历史，累计的 input token 大致按轮数的平方往上涨；重复的报错把有用的上下文挤掉，模型越跑越糊涂；有副作用的操作还可能把原本好的代码越改越坏。所以要在代码里防住：

1. **轮数上限（`max_turns`）。** 到点就结束。像本篇改完之后那样，最后一轮用 `tool_choice: {"type": "none"}` 关掉工具，让模型说清做完了什么、还缺什么，而不是白跑一轮工具、最后吐个空结果。
2. **预算（`token_budget`，以后按费用）。** 每轮累加 `input_tokens + output_tokens`，达到阈值就在执行下一批工具前叫停。要在发请求前就把费用限制住，还得提前算好这次输入要用多少，给输出留多少。开了 prompt cache 以后，要按输入、输出和缓存命中各自的单价折算成钱。
3. **单次调用和单个工具的上限。** 请求带 `max_tokens`；工具设超时（`run_python` 30 秒）和输出截断（超过 10,000 字符截断），防止一个脚本卡死程序，或者一次读进几兆日志把下一轮撑爆。
4. **错误信息给出下一步。** 出错不让循环崩溃，用 `is_error: true` 把原因和建议回给模型，比如文件不存在时告诉它可以列目录，让它尽快换路子。以后还可以加退避重试和熔断：同样的失败连续出现就停。
5. **管好上下文。** 保持已发内容稳定以命中 prompt cache，清理旧的工具结果，必要时压缩历史。这是后面上下文工程的内容。

### 3. 一次返回多个 tool call 时怎么执行？

**互不影响的只读调用可以并发，其余按顺序执行；每个调用都要有一个结果，全部按原顺序放进同一条 user 消息。**

模型在一轮里可以同时发出好几个 `tool_use`（比如实验 2 里一次读 `spring.md` 和 `fall.md`）。协议不管你怎么跑，但对「怎么回传」有硬规定，处理起来分三步：

1. **连续的只读调用可以并发，有副作用的调用按顺序执行。**
   - 连续的 `read_file` 调用互相不改状态，可以交给线程池并发执行。
   - `run_python` 可能写文件，也可能要人工审批。我会先等前面的读取完成，再运行它，后面的读取等它结束后再开始。比如一轮里依次请求「读成绩、改成绩、再读成绩」，第一次读看到旧成绩，第二次读看到新成绩。
2. **单个失败不能拖垮整批。** 哪怕这一批里有 3 个调用、第 2 个报错或者被用户拒绝了，也不能直接抛异常中断循环；而是把失败的那一条转成带 `is_error: true` 的 `tool_result`，其余照常处理，保证**每一个 `tool_use` 都有对应的结果**（漏掉任何一个，下一轮 API 都会直接报错拒绝）。
3. **结果按原顺序打包进同一条 `user` 消息回传。** 并发执行时，先跑完的可能是后面的工具（比如实验 2 里 `fall.md` 比 `spring.md` 先读完），但拼回去的时候必须按模型原来发出的顺序排好，用各自的 `tool_use_id` 一一对应，并且**全部塞进同一条 `user` 消息里**。不能每个结果拆成一条单独的 `user` 消息：官方文档专门提醒，拆开发会「教会」模型以后不再并行调用工具；另外在 Anthropic Messages API 里，同一条 `user` 消息中的 `tool_result` 块必须排在任何文字块前面。

## 开放问题

- 预算现在按 token 数算。按美元算需要按模型价格换算，而且有 prompt cache 时，缓存命中部分的价格不同，怎么算才准？
- `max_tokens` 截断了一个 `tool_use` 时，是自动调大重试，还是交给上层决定？
- 输入 token 每轮都在涨。什么时候该开始清理旧的工具结果？这是第 3 阶段的内容。
- 达到 `max_turns` 时，是直接停、最后一轮禁用工具让模型总结，还是问用户要不要继续？我选了最后一轮禁用工具（2026-11-30）。Claude Code 这类真实 harness 是怎么做的，还没查。
- 如果错误信息只写 `declined`、不给下一步建议，模型被拒绝后会怎么做？这能把「模型自己的倾向」和「我的提示词的作用」分开。
- 实验都只跑了一次。并行调用、按错误提示纠正、拒绝绕过限制，这些行为有多稳定？要回答这个问题，需要每个实验重复多次，这就是路线图 [10.1](../../ROADMAP.md#101-agent-evals) 里 pass@k 和 $\mathrm{pass}^{k}$ 要量的东西。

## 参考

- Anthropic, Handle tool calls：https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls （2026-10-16 查证）
- Anthropic, Parallel tool use：https://platform.claude.com/docs/en/agents-and-tools/tool-use/parallel-tool-use （2026-10-16 查证）
- Anthropic, Handling stop reasons：https://platform.claude.com/docs/en/build-with-claude/handling-stop-reasons （2026-10-16 查证）
- Anthropic, Pricing：https://platform.claude.com/docs/en/about-claude/pricing （Haiku 5.5 价格与工具系统提示 token 数，2026-10-16 查证）
- 路线图来源 [H5](../../ROADMAP.md#harness-1)（Agent SDK 的 agent loop）、[H6](../../ROADMAP.md#harness-1)（Building effective agents）
