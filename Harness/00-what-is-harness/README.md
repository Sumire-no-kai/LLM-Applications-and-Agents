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

**无状态**：两次调用之间，服务器不替你保存对话。想让模型「记得」上一轮，只能把上一轮的问答放进这次的 `messages` 里重新发过去。

（练习 A、B 的预测和结果待补。）

## 1. 为什么需要循环

练习代码：[manual_tool_call.py](manual_tool_call.py)（练习 C：亲手当一次 harness，结果待补），示例数据 [scores.csv](scores.csv)。

**一次调用能做什么。** 调用一次模型 API，本质上是「给它一段文字，它回一段文字」，然后这次调用就结束了。它有三个限制：

- 只会产出文字。模型自己不能读文件、不能跑代码、不能上网。
- 看不到外界。没写进输入里的东西，它都不知道。
- 没有记忆。API 是无状态的，下一次调用不记得上一次；要让它「记得」，就得把之前的对话再发一遍。

**很多任务一问一答完成不了。** 问它「scores.csv 里平均分是多少」，它根本没见过这个文件，一次调用里只能猜或者编。正确的做法是先看文件、看完再算：下一步做什么，取决于上一步的结果。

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

## 2. 定义与分层

（待写）

## 3. 组成地图

（待写）

## 4. 对照真实的 harness

（待写：Codex、Claude Code、OpenCode、DeepSeek Harness 等，以及我们第一篇的 loop。）

## 5. 我的回答：介绍一下 harness

（待写）
