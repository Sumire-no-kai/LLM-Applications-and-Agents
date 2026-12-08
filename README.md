# LLM Applications and Agents / 大模型应用与 Agent

This repository collects what I learn about building applications on large language models: the agent harness around a model, and retrieval-augmented generation (RAG). Each note starts from a real question, explains the mechanism behind it, and records what I tested.

这里记录我系统学习大模型应用开发时整理的笔记，分两个主题：让模型变成可工作 agent 的 **Harness**，以及让模型基于外部资料回答的 **RAG**。每篇笔记从一个实际问题出发，讲清背后的原理，并记录动手验证的结果。

## Roadmap / 学习路线

[ROADMAP.md](ROADMAP.md) is the study roadmap for both topics: the order to learn them in, what each knowledge point covers and how deep to go, common questions, and sources.

[ROADMAP.md](ROADMAP.md) 是两个主题的整体学习路线：学习顺序、每个知识点学什么和学到多深、常见问题，以及出处。

## Topics / 主题

- [Harness](Harness/README.md)：agent loop、上下文工程、工具与 MCP、skills、hooks、沙箱、权限、记忆、持久执行、评估与观测。
- [RAG](RAG/README.md)：解析与切块、embedding、向量检索内核（IVF、PQ、HNSW、DiskANN）、混合检索与重排、生成、评估与生产。

笔记按主题放在对应目录下，每个目录的 README 列出这个主题的笔记。

## Harness project / 实践项目

我把 Harness 笔记里学到的组件逐步做进 Wippen，一个用 Python 写的终端 coding agent。入口见 [官网](https://wippen.sumirenokai.com/) 和 [GitHub 仓库](https://github.com/Sumire-no-kai/Wippen)。

截至 2026-12-08，Wippen 已完成第三阶段的安全机制验收，正在做第四阶段的会话状态和可靠性。已发布的 [0.1.0b5](https://pypi.org/project/wippen/0.1.0b5/) 包含跨会话记忆、文件检查点和交互式 `/rewind`、`/branch`。第五阶段已接入 Harbor，正在准备 Terminal-Bench 4.1 的对照评测。详见 [Wippen 开发计划](https://github.com/Sumire-no-kai/Wippen/blob/master/docs/plan.md#stages-and-milestones)。

## Language / 语言

The study notes are written primarily in Chinese.

学习笔记以中文为主。
