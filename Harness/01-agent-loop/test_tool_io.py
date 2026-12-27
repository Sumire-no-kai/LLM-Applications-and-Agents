"""用临时目录和本地脚本验证工具，不调用模型。"""

import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import agent
import tool_io


class ToolTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.wd = self.root / "workspace"
        self.wd.mkdir()

    def test_private_files_and_paths_outside_workspace(self):
        config = self.root / ".env"
        config.write_text("test marker", encoding="utf-8")
        (self.wd / "alias").hardlink_to(config)
        (self.wd / "link").symlink_to(config)
        with patch.object(tool_io, "ENV_FILE", config):
            for wd, name in [(self.wd, "../.env"), (self.root, ".env"), (self.wd, "link"), (self.wd, "alias")]:
                with self.subTest(name=name), self.assertRaises(tool_io.ToolError):
                    tool_io.read_file(wd, name)

    def test_replaced_file_is_rejected_before_reading(self):
        (self.wd / "notes").write_text("original", encoding="utf-8")
        other = self.wd / "other"
        other.write_text("replacement", encoding="utf-8")
        with other.open(encoding="utf-8") as replacement, patch.object(Path, "open", return_value=replacement):
            with patch.object(tool_io, "read_prefix") as read, self.assertRaises(tool_io.ToolError):
                tool_io.read_file(self.wd, "notes")
            read.assert_not_called()

    def test_tool_log_omits_the_result_body(self):
        (self.wd / "notes").write_text("private sample", encoding="utf-8")
        block = SimpleNamespace(id="read", name="read_file", input={"path": "notes"})
        with redirect_stderr(io.StringIO()) as log:
            result = agent.execute(block, self.wd, False)
        self.assertEqual(result["content"], "private sample")
        self.assertNotIn(result["content"], log.getvalue())

    def test_exact_truncation_and_invalid_tail(self):
        path = self.wd / "notes"
        for n in (9999, 10000, 10001, 200000):
            path.write_text("好" * n, encoding="utf-8")
            want = "好" * min(n, 10000)
            if n > 10000:
                want += f"\n... [truncated, {n - 10000} more characters]"
            self.assertEqual(tool_io.read_file(self.wd, path.name), want)
        path.write_bytes(b"x" * 200000 + b"\xff")
        with self.assertRaisesRegex(tool_io.ToolError, "UTF-8"):
            tool_io.read_file(self.wd, path.name)

    def test_reader_never_requests_the_whole_stream(self):
        stream = io.StringIO("a" * 500000)
        with patch.object(stream, "read", wraps=stream.read) as read:
            self.assertEqual(tool_io.read_prefix(stream), ("a" * 10000, 490000))
        for call in read.call_args_list:
            self.assertTrue(0 < call.args[0] <= tool_io.CHUNK_SIZE)

    def test_bad_arguments_and_io_errors_are_tool_results(self):
        def check(name, args):
            block = SimpleNamespace(id="one", name=name, input=args)
            result = agent.execute(block, self.wd, True)
            self.assertTrue(result["is_error"])
            self.assertEqual(result["tool_use_id"], "one")

        check("read_file", [])
        check("read_file", {"path": "a\0b"})
        check("run_python", {"code": "#\0"})
        with patch.object(Path, "resolve", side_effect=PermissionError):
            check("read_file", {"path": "notes"})
        with patch.object(tool_io.subprocess, "Popen", side_effect=OSError):
            check("run_python", {"code": "pass"})

    def test_decline_and_closed_input_do_not_run_code(self):
        with patch.object(tool_io, "capture_python") as execute, redirect_stderr(io.StringIO()) as display:
            for answer in ("n", EOFError):
                with patch("builtins.input", side_effect=[answer]), self.assertRaises(tool_io.ToolError):
                    tool_io.run_python(self.wd, "# sample\r\npass", False)
            execute.assert_not_called()
            self.assertNotIn("\r", display.getvalue())
            self.assertIn(str(self.wd), display.getvalue())

    def test_child_environment_and_dual_stream_output(self):
        code = (
            "import os, sys\n"
            "assert 'SAMPLE_PRIVATE_KEY' not in os.environ\n"
            "sys.stderr.write('e' * 200000)\n"
            "sys.stdout.write('好' * 200000)"
        )
        with patch.dict(os.environ, SAMPLE_PRIVATE_KEY="test marker"):
            output = tool_io.run_python(self.wd, code, True)
        expected = "exit code: 0\nstdout:\n" + "好" * 200000 + "\nstderr:\n" + "e" * 200000
        self.assertEqual(output, expected[:10000] + f"\n... [truncated, {len(expected) - 10000} more characters]")

    def test_script_timeout(self):
        with patch.object(tool_io, "SCRIPT_TIMEOUT", 0.2), self.assertRaisesRegex(tool_io.ToolError, "timed out"):
            tool_io.run_python(self.wd, "import time\ntime.sleep(10)", True)


if __name__ == "__main__":
    unittest.main()
