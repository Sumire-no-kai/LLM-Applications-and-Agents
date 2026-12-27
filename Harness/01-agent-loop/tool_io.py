"""第 1 篇的两个本地工具。这里处理文件、确认和子进程，agent.py 负责调度。"""

import os
import signal
import stat
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, wait
from io import TextIOWrapper
from pathlib import Path
from time import monotonic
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


def is_env_file(target: Path, info: os.stat_result) -> bool:
    if target.name.lower() == ".env":
        return True
    try:
        # .env 可能有其他名字的硬链接，也可能本身就是链接。
        return os.path.samestat(info, ENV_FILE.stat())
    except FileNotFoundError:
        return False  # 也可以只通过环境变量配置。


def read_file(workdir: Path, path: str) -> str:
    try:
        target = (workdir / path).resolve()
        if not target.is_relative_to(workdir):
            raise ToolError(f"Path {path!r} is outside the working directory. Use a relative path inside it.")
        info = target.stat()
        if not stat.S_ISREG(info.st_mode):
            raise ToolError(f"Path {path!r} is not a regular file.")
        if is_env_file(target, info):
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


def read_pipe(stream: TextIOWrapper) -> tuple[str, int]:
    try:
        return read_prefix(stream)
    except UnicodeDecodeError:
        # 解码失败也要把管道读完，否则仍在输出的脚本会卡住，最后误报超时。
        while stream.buffer.read(CHUNK_SIZE):
            pass
        raise


def capture_python(workdir: Path, code: str) -> tuple[int, str]:
    # 子进程只继承运行所需的环境。工作目录和精简环境都不能替代沙箱。
    keys = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL")
    env = {key: os.environ[key] for key in keys if key in os.environ}
    env["PYTHONIOENCODING"] = "utf-8"
    with subprocess.Popen(
        [sys.executable, "-c", code], cwd=workdir, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", start_new_session=os.name == "posix",
    ) as proc, ThreadPoolExecutor(max_workers=2) as readers:
        # 两个管道同时读，否则一边写满，另一边可能一直等不到 EOF。
        deadline = monotonic() + SCRIPT_TIMEOUT
        try:
            stdout = readers.submit(read_pipe, proc.stdout)
            stderr = readers.submit(read_pipe, proc.stderr)
            _, pending = wait([stdout, stderr], timeout=SCRIPT_TIMEOUT)
            if pending:
                raise subprocess.TimeoutExpired(proc.args, SCRIPT_TIMEOUT)
            proc.wait(timeout=max(0, deadline - monotonic()))
        finally:
            if proc.returncode is None:
                if os.name == "posix":
                    # 子进程可能把管道传给了后代，只停父进程会让读取线程继续等。
                    os.killpg(proc.pid, signal.SIGKILL)
                else:
                    proc.kill()
        out, out_extra = stdout.result()
        err, err_extra = stderr.result()
    output = f"exit code: {proc.returncode}\nstdout:\n{out}\nstderr:\n{err}"
    return proc.returncode, truncate(output, out_extra + err_extra)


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
        status, output = capture_python(workdir, code)
    except subprocess.TimeoutExpired:
        raise ToolError(f"Script timed out after {SCRIPT_TIMEOUT} seconds. Check for partial changes.") from None
    except UnicodeDecodeError:
        raise ToolError("Script ran but its output was not UTF-8. Check for changes before retrying.") from None
    except OSError as error:
        raise ToolError(f"Python tool failed ({type(error).__name__}). Check the directory and permissions.") from None
    if status != 0:
        raise ToolError(output)
    return output
