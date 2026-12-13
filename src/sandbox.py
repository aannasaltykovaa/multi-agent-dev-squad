"""Trusted local fixtures only. Live generated code runs in the Compose worker."""

import ast
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.etree import ElementTree
from .schemas import CodeArtifact, Execution

ALLOWED = {
    "solution",
    "math",
    "collections",
    "typing",
    "dataclasses",
    "functools",
    "itertools",
    "threading",
    "time",
    "decimal",
    "re",
    "statistics",
    "heapq",
    "bisect",
    "string",
    "pytest",
    "__future__",
}
BLOCKED = {
    "exec",
    "eval",
    "compile",
    "open",
    "input",
    "getattr",
    "setattr",
    "delattr",
    "vars",
    "globals",
    "locals",
    "breakpoint",
    "help",
    "exit",
    "quit",
    "__import__",
    "print",
    "main",
    "skip",
    "xfail",
    "importorskip",
}


def audit(source: str) -> None:
    """Restrict submissions to simple algorithm exercises."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(
            a.name not in ALLOWED for a in node.names
        ):
            raise ValueError("Unsupported import")
        if isinstance(node, ast.ImportFrom) and (
            node.level
            or node.module not in ALLOWED
            or any(a.name.startswith("_") or a.name in BLOCKED for a in node.names)
        ):
            raise ValueError("Unsupported import")
        name = (
            node.id
            if isinstance(node, ast.Name)
            else node.attr
            if isinstance(node, ast.Attribute)
            else ""
        )
        if name in BLOCKED or name.startswith("__"):
            raise ValueError("Unsupported operation")


# Apply resource limits inside the child, avoiding preexec_fn in a threaded app.
BOOT = """import sys,resource
resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
resource.setrlimit(resource.RLIMIT_CPU,(11,11))
if sys.platform.startswith('linux'):
    resource.setrlimit(resource.RLIMIT_AS,(512*1024**2,512*1024**2))
sys.path.insert(0,'.')
import pytest
class Gate:
    def pytest_sessionfinish(self, session, exitstatus):
        stats = session.config.pluginmanager.getplugin("terminalreporter").stats
        if exitstatus == 0 and (not stats.get("passed") or stats.get("skipped") or stats.get("xfailed") or stats.get("xpassed")):
            print("QA rejected skipped or incomplete tests.", file=sys.stderr)
            session.exitstatus = 1

sys.exit(pytest.main(['-v','--tb=short','-p','no:cacheprovider','--junitxml=result.xml','test_solution.py'], plugins=[Gate()]))
"""


def run(code: CodeArtifact, timeout: float = 10) -> Execution:
    """One fresh directory per call. TimeoutExpired propagates to QA."""
    if not 0 < timeout <= 10:
        raise ValueError("Timeout outside permitted range")
    try:
        audit(code.implementation_code)
        audit(code.test_code)
        tree = ast.parse(code.implementation_code)
        if not any(
            isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign))
            for n in tree.body
        ):
            raise ValueError("Implementation must define a public object.")
    except (SyntaxError, ValueError, RecursionError) as exc:
        return Execution(exit_code=65, stdout="", stderr=f"Preflight rejected: {exc}")
    with tempfile.TemporaryDirectory(prefix="squad-") as folder:
        root = Path(folder)
        for name, source in [
            ("solution.py", code.implementation_code),
            ("test_solution.py", code.test_code),
        ]:
            (root / name).write_text(source, encoding="utf8")
        lint = subprocess.run(
            [
                sys.executable,
                "-I",
                "-m",
                "ruff",
                "check",
                "--no-cache",
                "--isolated",
                "--select",
                "E9,F63,F7,F82",
                "solution.py",
                "test_solution.py",
            ],
            cwd=root,
            env={"HOME": folder, "TMPDIR": folder},
            shell=False,
            capture_output=True,
            text=True,
            timeout=3,
        )
        if lint.returncode:
            return Execution(
                exit_code=lint.returncode,
                stdout=lint.stdout[-3000:],
                stderr=lint.stderr[-3000:],
            )
        with (root / "out").open("wb") as out, (root / "err").open("wb") as err:
            proc = subprocess.run(
                [sys.executable, "-I", "-B", "-c", BOOT],
                cwd=root,
                env={
                    "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                    "HOME": folder,
                    "TMPDIR": folder,
                },
                shell=False,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
                timeout=timeout,
            )

        def read(name):
            return (root / name).read_bytes()[-12000:].decode(errors="replace")

        total = failed = 0
        try:
            suite = ElementTree.parse(root / "result.xml").find("testsuite")
            total = int(suite.get("tests"))
            failed = int(suite.get("failures")) + int(suite.get("errors"))
        except (OSError, ElementTree.ParseError, AttributeError, ValueError, TypeError):
            pass
        return Execution(
            exit_code=proc.returncode,
            stdout=read("out"),
            stderr=read("err"),
            total_tests=total,
            failed_tests=failed,
        )
