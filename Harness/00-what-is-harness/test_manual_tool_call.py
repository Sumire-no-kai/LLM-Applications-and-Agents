"""离线回放练习 C，检查两次请求和拒绝读取的情形。"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import anthropic
import httpx2

import manual_tool_call as demo


def capture(name):
    path = Path(__file__).parent / "captures" / "anthropic-scores" / f"{name}.json"
    return json.loads(path.read_bytes())


def replay(first):
    requests = []

    def respond(request):
        requests.append(json.loads(request.content))
        return httpx2.Response(200, json=first if len(requests) == 1 else capture("response-2"))

    http = httpx2.Client(transport=httpx2.MockTransport(respond), trust_env=False)
    with anthropic.Anthropic(api_key="offline", http_client=http, max_retries=0) as client:
        with patch.object(demo, "load_dotenv"), patch.object(anthropic, "Anthropic", return_value=client):
            with redirect_stdout(io.StringIO()):
                demo.main()
    return requests


class ManualCallTests(unittest.TestCase):
    def test_original_requests(self):
        self.assertEqual(replay(capture("response-1")), [capture("request-1"), capture("request-2")])

    def test_only_one_complete_sample_read_is_allowed(self):
        first = capture("response-1")
        call = next(block for block in first["content"] if block["type"] == "tool_use")
        for change in [
            {"stop_reason": "max_tokens"},
            {"content": []},
            {"content": [call, dict(call, id="other")]},
            {"content": [dict(call, name="unknown")]},
            {"content": [dict(call, input={})]},
            {"content": [dict(call, input={"path": "notes.txt"})]},
        ]:
            with self.subTest(change=change), patch.object(demo, "HERE") as folder:
                self.assertEqual(len(replay(first | change)), 1)
                folder.__truediv__.assert_not_called()

    def test_sample_cannot_be_redirected(self):
        with tempfile.TemporaryDirectory() as d, patch.object(demo, "HERE", Path(d)):
            (demo.HERE / "scores.csv").symlink_to(Path(__file__).resolve())
            self.assertEqual(len(replay(capture("response-1"))), 1)


if __name__ == "__main__":
    unittest.main()
