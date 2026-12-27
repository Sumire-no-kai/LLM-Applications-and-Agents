"""不调用模型的测试：用假的 client 按剧本返回响应，检查 agent_loop 的停止方式和 transcript。

运行：在本目录下执行 ../../.venv/bin/python test_agent_loop.py
"""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import agent


class Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def to_dict(self):
        return {k: (v.to_dict() if isinstance(v, Obj) else v) for k, v in self.__dict__.items()}


def usage(i, o):
    return Obj(input_tokens=i, output_tokens=o)


def tool_use(id_, name, inp):
    return Obj(type="tool_use", id=id_, name=name, input=inp)


def text(t):
    return Obj(type="text", text=t)


def resp(stop_reason, content, i=100, o=10):
    return Obj(stop_reason=stop_reason, content=content, usage=usage(i, o), stop_details=None)


class FakeClient:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []
        self.messages = self

    def create(self, **kw):
        self.calls.append({k: kw[k] for k in ("system", "tool_choice")}
                          | {"n_messages": len(kw["messages"]), "last_message": dict(kw["messages"][-1])})
        return self.script.pop(0)


def run(script, max_turns, token_budget=10_000):
    fake = FakeClient(script)
    with patch.object(agent.anthropic, "Anthropic", return_value=fake), tempfile.TemporaryDirectory() as d:
        wd = Path(d)
        (wd / "scores.csv").write_text("name,score\na,1\n", encoding="utf-8")
        tpath = wd / "t.json"
        out = agent.agent_loop("task", wd.resolve(), max_turns, token_budget, True, tpath)
        record = json.loads(tpath.read_text(encoding="utf-8"))
    return out, fake.calls, record


class AgentLoopTests(unittest.TestCase):
    def test_last_turn_preserves_history_and_usage(self):
        script = [
            resp("tool_use", [tool_use("t1", "read_file", {"path": "scores.csv"})]),
            resp("end_turn", [text("partial")]),
        ]
        out, calls, rec = run(script, max_turns=2)
        self.assertEqual(calls[0]["tool_choice"], {"type": "auto"})
        self.assertEqual(calls[0]["last_message"]["role"], "user")
        self.assertEqual(calls[1]["tool_choice"], {"type": "none"})
        self.assertEqual(calls[1]["system"], calls[0]["system"])
        self.assertEqual(calls[1]["last_message"], {"role": "system", "content": agent.LAST_TURN_NOTE})
        self.assertEqual(calls[1]["n_messages"], 4)
        self.assertEqual(out, ("partial", "max_turns", 2, 220))
        self.assertEqual(rec["stop"], "max_turns")
        self.assertEqual([t["turn"] for t in rec["turns"]], [1, 2])
        self.assertEqual(rec["turns"][1]["stop_reason"], "end_turn")
        self.assertEqual(rec["turns"][0]["usage"], {"input_tokens": 100, "output_tokens": 10})
        self.assertEqual(rec["total_tokens"], 220)

    def test_early_end_and_single_turn(self):
        out, calls, _ = run([resp("end_turn", [text("done")])], max_turns=3)
        self.assertEqual(out[1], "end_turn")
        self.assertEqual(calls[0]["tool_choice"], {"type": "auto"})
        out, calls, _ = run([resp("end_turn", [text("x")])], max_turns=1)
        self.assertEqual(calls[0]["tool_choice"], {"type": "none"})
        self.assertEqual(calls[0]["last_message"]["role"], "system")
        self.assertEqual(out[1], "max_turns")

    def test_last_turn_never_executes_tools(self):
        script = [resp("tool_use", [tool_use(i, "read_file", {"path": "scores.csv"})]) for i in ("t1", "t2")]
        with patch.object(agent, "run_tools", wraps=agent.run_tools) as tools:
            out, _, rec = run(script, max_turns=2)
        tools.assert_called_once()
        self.assertEqual(out[1], "max_turns")
        self.assertEqual(rec["messages"][-1]["role"], "assistant")

    def test_zero_limits_and_negative_budget(self):
        for turns, budget, stop in [(0, 100, "max_turns"), (3, 0, "token_budget")]:
            out, calls, rec = run([], turns, budget)
            self.assertEqual((out, calls), (("", stop, 0, 0), []))
            self.assertEqual((rec["stop"], rec["turns"]), (stop, []))
        with self.assertRaises(ValueError):
            run([], 3, -1)

    def test_budget_stops_before_tools_but_keeps_final_answer(self):
        tool = tool_use("t1", "read_file", {"path": "scores.csv"})
        with patch.object(agent, "run_tools") as tools:
            for budget in (1000, 1100):
                out, calls, _ = run([resp("tool_use", [tool], i=900, o=200)], 5, budget)
                self.assertEqual((out[1], len(calls)), ("token_budget", 1))
            tools.assert_not_called()
        out, _, _ = run([resp("end_turn", [text("done")])], 5, 1)
        self.assertEqual(out, ("done", "end_turn", 1, 110))

    def test_failed_output_does_not_lose_writes_or_later_reads(self):
        write = "from pathlib import Path\nPath('scores.csv').write_text('name,score\\na,2\\n', encoding='utf-8')"
        binary = "import sys\nsys.stdout.buffer.write(bytes([255]) + b'x' * 200000)"
        batch = [
            tool_use("before", "read_file", {"path": "scores.csv"}),
            tool_use("update", "run_python", {"code": write}),
            tool_use("binary", "run_python", {"code": binary}),
            tool_use("after", "read_file", {"path": "scores.csv"}),
        ]
        out, calls, rec = run([resp("tool_use", batch), resp("end_turn", [text("done")])], 3)
        results = calls[1]["last_message"]["content"]
        self.assertEqual(rec["messages"][2]["content"], results)
        self.assertEqual([r["tool_use_id"] for r in results], ["before", "update", "binary", "after"])
        self.assertEqual(results[0]["content"], "name,score\na,1\n")
        self.assertFalse(results[1].get("is_error"))
        self.assertTrue(results[2]["is_error"])
        self.assertIn("UTF-8", results[2]["content"])
        self.assertEqual(results[3]["content"], "name,score\na,2\n")
        self.assertEqual(out[1], "end_turn")

    def test_default_workspace(self):
        with patch.object(agent, "load_dotenv"), patch.object(agent, "agent_loop") as loop:
            loop.return_value = ("", "token_budget", 0, 0)
            with patch.object(sys, "argv", ["agent.py", "task"]), redirect_stdout(io.StringIO()):
                agent.main()
            self.assertEqual(loop.call_args.args[1], (agent.HERE / "workspace").resolve())

    def test_transcript_cannot_overwrite_the_target_of_a_linked_config(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            config = root / "settings"
            config.write_text("test marker", encoding="utf-8")
            (root / ".env").symlink_to(config)
            alias = root / "alias"
            alias.hardlink_to(config)
            with patch("tool_io.ENV_FILE", root / ".env"):
                for path in (config, alias):
                    with self.subTest(path=path.name), self.assertRaises(ValueError):
                        agent.agent_loop("task", root, 0, 0, False, path)
                # 入口检查通过后，目标也可能变成配置文件。保存时须重新检查。
                with self.assertRaises(ValueError):
                    agent.save_transcript(config, {"stop": "end_turn"})
            self.assertEqual(config.read_text(encoding="utf-8"), "test marker")

    def test_transcript_failure_preserves_previous_file_and_primary_error(self):
        with tempfile.TemporaryDirectory() as d, patch.object(agent.anthropic, "Anthropic") as client:
            root = Path(d)
            path = root / "record.json"
            with self.assertRaises(FileNotFoundError):
                agent.agent_loop("task", root, 2, 1000, False, root / "missing" / "log")
            client.assert_not_called()
            agent.agent_loop("first", root, 0, 1000, False, path)
            if os.name == "posix":
                self.assertEqual(path.stat().st_mode & 0o077, 0)
            previous = path.read_bytes()
            client.return_value.messages.create.side_effect = TimeoutError("model timeout")
            with patch.object(Path, "replace", side_effect=PermissionError("write failed")):
                with redirect_stderr(io.StringIO()) as errors, self.assertRaisesRegex(TimeoutError, "model timeout"):
                    agent.agent_loop("task", root, 2, 1000, False, path)
                self.assertIn("write failed", errors.getvalue())
                with self.assertRaises(PermissionError):
                    agent.agent_loop("task", root, 0, 1000, False, path)
            self.assertEqual(path.read_bytes(), previous)
            self.assertEqual(list(root.iterdir()), [path])


if __name__ == "__main__":
    unittest.main()
