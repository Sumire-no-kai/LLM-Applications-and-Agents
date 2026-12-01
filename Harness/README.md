# Harness

Harness 指模型之外、把 LLM 变成可工作 agent 的全部部分：agent loop、上下文管理、工具与 MCP、skills、hooks、沙箱、权限、记忆、持久执行、评估与观测。

学习路线见 [ROADMAP.md](../ROADMAP.md#harness) 的 Harness 部分。

最终目标是做一个自己的 coding agent harness，名字叫 [Wippen](https://github.com/Sumire-no-kai/Wippen)，有自己的仓库，每学完一个组件就加进去，详见[第 0 篇的项目目标](00-what-is-harness/README.md#项目目标)。

## 笔记

- [Harness 导论：它是什么，我要做出什么](00-what-is-harness/README.md)：这组笔记怎么学、项目目标，从调用一次模型 API 讲到为什么需要循环，再到 harness 由哪些部分组成、和现有的 harness 怎么对照。
- [手写一个 agent loop：最少需要哪些东西？](01-agent-loop/README.md)：不用框架写约 200 行的 loop，讲清停止条件、工具错误以 `is_error` 回传、多个工具调用怎么执行。
- [上下文管理：历史太长时，留下什么？](02-context-management/README.md)：从窗口预算和分页开始，讲清旧工具结果、历史压缩、prompt cache 的取舍，并用离线实验检查压缩后的结构。
