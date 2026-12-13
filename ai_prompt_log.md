# AI assistance and audit

## Suggested initial prompt from Step 2

```text
You are a Principal AI Agent Architect specializing in autonomous multi-agent software engineering systems.
Build a production-ready, 3-agent software development squad in Python 3.11+ that iteratively writes, tests, and refines code until test suites pass.
Architecture & Requirements:
1. Structured State & Communication Schemas (src/schemas.py):
- `SpecArtifact`: feature_name (str), requirements (list[str]), test_cases (list[str]), interfaces (str).
- `CodeArtifact`: implementation_code (str), test_code (str), iteration: int.
- `QAReport`: tests_passed (bool), total_tests (int), failed_tests (int), execution_output (str), review_feedback (list[str]), status (Literal["PASSED", "NEEDS_REVISION",
"MAX_CYCLES_EXCEEDED"]).
2. The 3 Specialized Agents (src/agents/):
- Spec Agent: Ingests user request, outputs a strongly typed `SpecArtifact`. Focuses strictly on edge cases, assertions, and architecture.
- Coder Agent: Ingests `SpecArtifact` and optional previous `QAReport`. Generates `solution.py` and `test_solution.py` as a `CodeArtifact`.
- Reviewer/QA Agent: Ingests `CodeArtifact`, runs tests via the sandbox runner, inspects syntax, and outputs a `QAReport`.
3. Sandboxed Execution Engine (src/sandbox.py):
- Safely executes the generated code and pytest test file using an isolated Python `subprocess.run()`.
- Enforce security constraints: 10-second execution timeout, isolated temporary working directory (`tempfile.TemporaryDirectory`), and capture of stdout, stderr,
and exit codes.
4. Orchestration Loop (src/orchestrator.py):
- Coordinate the agents: Spec Agent -> Coder Agent -> QA Agent -> [If FAIL -> back to Coder Agent with QA feedback].
- Enforce a strict termination bound: `max_iterations = 4`. If tests do not pass after 4 attempts, terminate with `status="MAX_CYCLES_EXCEEDED"` and log the
failure trace.
- Prevent token bloat: Agents must exchange structured Pydantic summaries, NOT raw cumulative message histories.
Provide clean, modular, typed code split across the designated files.
```

## What the draft produced

The first implementation separated specifications, coding and deterministic QA. An async controller forwarded only the latest artifacts. A temporary directory held the two Python files. The reviewer read pytest's physical return code. The first regression run produced 19 passes and three failures. See [before.txt](audit/before.txt).

## 1. A skipped suite received approval

In test_skip_cannot_approve, a conditional skip prevented the only assertion from running. Pytest still returned zero, which the first reviewer accepted. This meant that an agent could make its own tests disappear and receive approval. The runner now registers a pytest session-finish hook that changes the exit status to failure if no tests pass or if the suite reports skips or expected failures. QA still checks the physical exit code.

## 2. An empty implementation received approval

In test_missing_solution_cannot_approve, the solution contained only a comment. A test with an unrelated true assertion passed. The original syntax check accepted the empty module. The revised AST check requires a top-level definition or assignment before execution. Ruff also checks for common Python errors. This catches the demonstrated empty submission. It cannot prove that a suite exercises every requirement. An independent acceptance suite would provide stronger protection.

## 3. The report contradicted itself

In test_inconsistent_report the schema accepted a successful report with one failed test out of two. The validator checked whether failures exceeded the total but missed the conflict with the success flag. It now rejects any passing report with failures or zero tests.

## Before and after

```diff
--- draft/sandbox.py
+++ src/sandbox.py
@@ -86,5 +86,12 @@
 sys.path.insert(0,'.')
 import pytest
-sys.exit(pytest.main(['-v','--tb=short','-p','no:cacheprovider','--junitxml=result.xml','test_solution.py']))
+class Gate:
+    def pytest_sessionfinish(self, session, exitstatus):
+        stats = session.config.pluginmanager.getplugin("terminalreporter").stats
+        if exitstatus == 0 and (not stats.get("passed") or stats.get("skipped") or stats.get("xfailed") or stats.get("xpassed")):
+            print("QA rejected skipped or incomplete tests.", file=sys.stderr)
+            session.exitstatus = 1
+
+sys.exit(pytest.main(['-v','--tb=short','-p','no:cacheprovider','--junitxml=result.xml','test_solution.py'], plugins=[Gate()]))
 """
 
@@ -97,4 +104,10 @@
         audit(code.implementation_code)
         audit(code.test_code)
+        tree = ast.parse(code.implementation_code)
+        if not any(
+            isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign))
+            for n in tree.body
+        ):
+            raise ValueError("Implementation must define a public object.")
     except (SyntaxError, ValueError, RecursionError) as exc:
         return Execution(exit_code=65, stdout="", stderr=f"Preflight rejected: {exc}")
@@ -106,4 +119,31 @@
         ]:
             (root / name).write_text(source, encoding="utf8")
+        lint = subprocess.run(
+            [
+                sys.executable,
+                "-I",
+                "-m",
+                "ruff",
+                "check",
+                "--no-cache",
+                "--isolated",
+                "--select",
+                "E9,F63,F7,F82",
+                "solution.py",
+                "test_solution.py",
+            ],
+            cwd=root,
+            env={"HOME": folder, "TMPDIR": folder},
+            shell=False,
+            capture_output=True,
+            text=True,
+            timeout=3,
+        )
+        if lint.returncode:
+            return Execution(
+                exit_code=lint.returncode,
+                stdout=lint.stdout[-3000:],
+                stderr=lint.stderr[-3000:],
+            )
         with (root / "out").open("wb") as out, (root / "err").open("wb") as err:
             proc = subprocess.run(
--- draft/schemas.py
+++ src/schemas.py
@@ -52,4 +52,5 @@
             or self.tests_passed != (self.status == "PASSED")
             or self.failed_tests > self.total_tests
+            or (self.tests_passed and (self.failed_tests or self.total_tests == 0))
         ):
             raise ValueError("Inconsistent test results")
--- draft/orchestrator.py
+++ src/orchestrator.py
@@ -26,4 +26,6 @@
     notify: Callable = lambda *args: None,
 ) -> Build:
+    if generate is not None and runner is run:
+        raise ValueError("Generated code needs a separate worker.")
     spec = await asyncio.to_thread(spec_agent.specify, request, generate)
     notify("Spec", spec)
```

## Additional review

- Execution uses argument lists, shell=False, an environment without provider credentials, individual working directories, resource limits and a timeout. The controller now rejects the default host runner when a generator is supplied. OpenAI submissions go to the Compose worker.
- The context regression checks that the first coding turn gets only the specification. Each retry gets that specification, the latest candidate, concise feedback and the last 2,500 characters of output. UI history stays separate.
- A failed process claiming ALL PASSED in stdout still fails. Four consecutive failures close the run with MAX_CYCLES_EXCEEDED.
- The optional Token Bucket comparison fault is deliberate. It is separate from the three audit findings. See the code, unchanged test suite and real pytest reports in [attempt one](audit/attempt_1) and [attempt two](audit/attempt_2).

## Verification

See [final.txt](audit/final.txt) for the passing project suite. Verification covers local Python, Streamlit AppTest and an in-process worker endpoint. It does not establish Docker startup or live model behavior.
