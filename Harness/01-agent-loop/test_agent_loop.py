"""不调用模型的测试：用假的 client 按剧本返回响应，检查 agent_loop 的停止方式和 transcript。

运行：在本目录下执行 ../../.venv/bin/python test_agent_loop.py
"""

import json
import sys
import tempfile
from pathlib import Path

AGENT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(AGENT_DIR))
import agent  # noqa: E402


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
    agent.anthropic.Anthropic = lambda: fake
    with tempfile.TemporaryDirectory() as d:
        wd = Path(d)
        (wd / "scores.csv").write_text("name,score\na,1\n", encoding="utf-8")
        tpath = wd / "t.json"
        out = agent.agent_loop("task", wd.resolve(), max_turns, token_budget, True, tpath)
        record = json.loads(tpath.read_text(encoding="utf-8"))
    return out, fake.calls, record


failures = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        failures.append(name)


# 1. Hitting max_turns: last request disables tools, model answers, stop is max_turns.
(text_out, stop, turns, tokens), calls, rec = run(
    [resp("tool_use", [tool_use("t1", "read_file", {"path": "scores.csv"})]), resp("end_turn", [text("partial")])],
    max_turns=2,
)
check("non-last turn uses tool_choice auto", calls[0]["tool_choice"] == {"type": "auto"})
check("non-last turn has no last-turn note", calls[0]["last_message"]["role"] == "user")
check("last turn uses tool_choice none", calls[1]["tool_choice"] == {"type": "none"})
check("top-level system is the same on every turn", calls[1]["system"] == calls[0]["system"])
check("last turn appends a role: system note at the end",
      calls[1]["last_message"] == {"role": "system", "content": agent.LAST_TURN_NOTE})
check("last turn still sees the tool result (user, assistant, user, system)", calls[1]["n_messages"] == 4)
check("answer is returned", text_out == "partial")
check("stop is max_turns", stop == "max_turns" and rec["stop"] == "max_turns")
check("turns recorded", [t["turn"] for t in rec["turns"]] == [1, 2] and rec["turns"][1]["stop_reason"] == "end_turn")
check("usage recorded", rec["turns"][0]["usage"] == {"input_tokens": 100, "output_tokens": 10} and rec["total_tokens"] == 220)

# 2. Finishing early: end_turn before the limit stays end_turn.
(text_out, stop, _, _), calls, rec = run([resp("end_turn", [text("done")])], max_turns=3)
check("early end_turn stays end_turn", stop == "end_turn" and calls[0]["tool_choice"] == {"type": "auto"})

# 3. Safeguard: a tool_use on the last turn is not executed.
(_, stop, _, _), calls, rec = run(
    [resp("tool_use", [tool_use("t1", "read_file", {"path": "scores.csv"})]),
     resp("tool_use", [tool_use("t2", "read_file", {"path": "scores.csv"})])],
    max_turns=2,
)
check("last-turn tool_use is not executed", stop == "max_turns" and rec["messages"][-1]["role"] == "assistant")

# 4. max_turns=1: the only turn is the last turn.
(_, stop, _, _), calls, _ = run([resp("end_turn", [text("x")])], max_turns=1)
check("max_turns=1 disables tools on its only turn",
      calls[0]["tool_choice"] == {"type": "none"} and calls[0]["last_message"]["role"] == "system" and stop == "max_turns")

# 5. max_turns=0: no request at all.
(_, stop, turns, _), calls, rec = run([], max_turns=0)
check("max_turns=0 makes no request", calls == [] and stop == "max_turns" and turns == 0 and rec["turns"] == [])

# 6. token_budget still stops before running tools.
(_, stop, _, _), calls, rec = run(
    [resp("tool_use", [tool_use("t1", "read_file", {"path": "scores.csv"})], i=900, o=200)], max_turns=5, token_budget=1000
)
check("token_budget stops", stop == "token_budget" and len(calls) == 1)

# 7. Reads on either side of a write see the file at that point in the batch.
write_scores = (
    "from pathlib import Path\n"
    "Path('scores.csv').write_text('name,score\\na,2\\n', encoding='utf-8')"
)
mixed_batch = [
    tool_use("before", "read_file", {"path": "scores.csv"}),
    tool_use("update", "run_python", {"code": write_scores}),
    tool_use("after", "read_file", {"path": "scores.csv"}),
]
_, calls, _ = run([resp("tool_use", mixed_batch), resp("end_turn", [text("done")])], max_turns=3)
results = calls[1]["last_message"]["content"]
check("mixed batch returns results in request order",
      [result["tool_use_id"] for result in results] == ["before", "update", "after"])
check("mixed batch reads before and after the write",
      results[0]["content"] == "name,score\na,1\n"
      and not results[1].get("is_error")
      and results[2]["content"] == "name,score\na,2\n")

sys.exit(1 if failures else 0)
