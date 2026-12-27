"""第 1 篇的两个本地工具。这里处理文件、确认和子进程，agent.py 负责调度。"""

import asyncio
import os
import signal
import stat
import subprocess
import sys
from codecs import getincrementaldecoder
from concurrent.futures import ThreadPoolExecutor
from io import IncrementalNewlineDecoder
from pathlib import Path
from typing import TextIO

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
MAX_OUTPUT_CHARS = 10_000
CHUNK_SIZE = 128 * 1024
SCRIPT_TIMEOUT = 30


class ToolError(Exception):
    """工具执行失败。消息会作为 is_error 的 tool_result 回给模型，所以要写清下一步怎么做。"""


def read_prefix(stream: TextIO) -> tuple[str, int]:
    """只留开头，分块读到末尾以校验 UTF-8 并统计略去的字符。"""
    prefix = stream.read(MAX_OUTPUT_CHARS)
    omitted = 0
    if len(prefix) == MAX_OUTPUT_CHARS:
        while chunk := stream.read(CHUNK_SIZE):
            omitted += len(chunk)
    return prefix, omitted


def truncate(text: str, omitted: int = 0) -> str:
    omitted += max(0, len(text) - MAX_OUTPUT_CHARS)
    if not omitted:
        return text
    return text[:MAX_OUTPUT_CHARS] + f"\n... [truncated, {omitted} more characters]"


def is_env_file(target: Path, info: os.stat_result | None = None) -> bool:
    if target.name.lower() == ".env":
        return True
    try:
        # .env 可能有其他名字的硬链接，也可能本身就是链接。
        return os.path.samestat(info or target.stat(), ENV_FILE.stat())
    except FileNotFoundError:
        # 保存到新路径时，.env 也可能是指向该路径的悬空链接。
        return info is None and target.resolve() == ENV_FILE.resolve()


def read_file(workdir: Path, path: str) -> str:
    try:
        requested = workdir / path
        target = requested.resolve()
        if not target.is_relative_to(workdir):
            raise ToolError(f"Path {path!r} is outside the working directory. Use a relative path inside it.")
        info = target.stat()
        if not stat.S_ISREG(info.st_mode):
            raise ToolError(f"Path {path!r} is not a regular file.")
        if requested.name.lower() == ".env" or is_env_file(target, info):
            raise ToolError("Environment files are private. Choose a sample data file.")
        with target.open(encoding="utf-8") as stream:
            if not os.path.samestat(info, os.fstat(stream.fileno())):
                raise ToolError("The file changed while opening it. Check the path before retrying.")
            return truncate(*read_prefix(stream))
    except FileNotFoundError:
        raise ToolError(f"File {path!r} does not exist. Use run_python to list files, e.g. os.listdir('.').") from None
    except UnicodeDecodeError:
        raise ToolError(f"File {path!r} is not UTF-8 text.") from None
    except (OSError, ValueError) as error:
        raise ToolError(f"Cannot read {path!r} ({type(error).__name__}). Check the path and permissions.") from None


class ScriptOutput(asyncio.SubprocessProtocol):
    """分别接收两个管道的字节。脚本退出和管道关闭可能发生在不同时间。"""

    def __init__(self):
        self.done = asyncio.Event()
        self.text = {1: "", 2: ""}  # stdout, stderr
        utf8 = getincrementaldecoder("utf-8")
        self.decoders = {fd: IncrementalNewlineDecoder(utf8(), translate=True) for fd in self.text}
        self.omitted = 0
        self.error = None

    def pipe_data_received(self, fd, data):
        if self.error:
            return  # 继续排空两个管道，让脚本有机会正常退出。
        try:
            chunk = self.decoders[fd].decode(data, final=not data)
        except UnicodeDecodeError as error:
            self.error = error
            return
        remaining = MAX_OUTPUT_CHARS - len(self.text[fd])
        self.text[fd] += chunk[:remaining]
        self.omitted += max(0, len(chunk) - remaining)

    def pipe_connection_lost(self, fd, exc):
        if exc:
            self.error = exc
        self.pipe_data_received(fd, b"")  # 检查结尾是否有不完整的 UTF-8 字符。

    def connection_lost(self, exc):
        self.error = self.error or exc
        self.done.set()


async def capture_python(workdir: Path, code: str) -> tuple[int, str]:
    # 子进程只继承运行所需的环境。工作目录和精简环境都不能替代沙箱。
    keys = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL")
    env = {key: os.environ[key] for key in keys if key in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    proc, output = await asyncio.get_running_loop().subprocess_exec(
        ScriptOutput, sys.executable, "-c", code, cwd=workdir, env=env,
        stdin=subprocess.DEVNULL, start_new_session=os.name == "posix",
    )
    try:
        await asyncio.wait_for(output.done.wait(), SCRIPT_TIMEOUT)
    finally:
        if not output.done.is_set() and os.name == "posix":
            # 后台任务可能仍持有输出管道。结束同组任务，并主动关闭本端。
            try:
                os.killpg(proc.get_pid(), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass  # 脚本所在的进程组可能已经退出。
        proc.close()
        await output.done.wait()
    if output.error:
        raise output.error
    status = proc.get_returncode()
    text = f"exit code: {status}\nstdout:\n{output.text[1]}\nstderr:\n{output.text[2]}"
    return status, truncate(text, output.omitted)


def run_python(workdir: Path, code: str, auto_approve: bool) -> str:
    # 注意：这里没有沙箱。脚本能读写本机任何当前用户可访问的文件，所以默认每次都让人确认。
    if "\0" in code:
        raise ToolError("Python source cannot contain null bytes.")
    if not auto_approve:
        preview = "".join(c if c.isprintable() or c == "\n" else repr(c)[1:-1] for c in code)
        print(f"\n--- run_python 将在 {str(workdir)!r} 执行 ---\n{preview}\n-----------------------", file=sys.stderr)
        try:
            approved = input("允许执行？[y/N] ").strip().lower() == "y"
        except (EOFError, OSError, UnicodeError):
            raise ToolError("No approval input available. The script was not run.") from None
        if not approved:
            raise ToolError("The user declined to run this code. Ask what they want instead of retrying it.")
    try:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            status, output = asyncio.run(capture_python(workdir, code))
        else:
            # 交互式笔记本可能已有事件循环，不能在同一线程嵌套运行。
            with ThreadPoolExecutor(max_workers=1) as worker:
                status, output = worker.submit(asyncio.run, capture_python(workdir, code)).result()
    except asyncio.TimeoutError:
        raise ToolError(f"Script timed out after {SCRIPT_TIMEOUT} seconds. Check for partial changes.") from None
    except UnicodeDecodeError:
        raise ToolError("Script ran but its output was not UTF-8. Check for changes before retrying.") from None
    except OSError as error:
        raise ToolError(f"Python tool failed ({type(error).__name__}). Check the directory and permissions.") from None
    if status != 0:
        raise ToolError(output)
    return output
