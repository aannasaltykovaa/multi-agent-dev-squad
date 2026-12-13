import os
import subprocess
import time
from pathlib import Path
import pytest
from src.sandbox import run
from src.schemas import CodeArtifact


def sample(test, source="x = 1"):
    return CodeArtifact(implementation_code=source, test_code=test, iteration=1)


def test_pass():
    r = run(sample("from solution import x\ndef test_one(): assert x == 1"))
    assert r.exit_code == 0 and r.tests_passed and r.total_tests == 1


def test_fail():
    r = run(sample("def test_one(): assert 1 == 2"))
    assert not r.tests_passed and r.exit_code != 0
    assert "assert 1 == 2" in r.stdout and r.failed_tests == 1


def test_timeout():
    start = time.monotonic()
    with pytest.raises(subprocess.TimeoutExpired):
        run(sample("def test_loop():\n    while True: pass"), timeout=1)
    assert time.monotonic() - start < 10


def test_cleanup(monkeypatch):
    calls = []
    original = subprocess.run

    def watch(*args, **kwargs):
        calls.append(kwargs)
        return original(*args, **kwargs)

    monkeypatch.setenv("OPENAI_API_KEY", "private-test")
    monkeypatch.setattr(subprocess, "run", watch)
    run(sample("def test_one(): assert True"))
    last = calls[-1]
    assert not last["shell"] and last["timeout"] == 10
    assert "OPENAI_API_KEY" not in last["env"]
    assert not Path(last["cwd"]).exists()


@pytest.mark.parametrize(
    "source",
    ["import os", "open('file')", "import socket", "exec('x=1')", "import subprocess"],
)
def test_policy(source):
    assert run(sample("def test_one(): pass", source)).exit_code == 65


def test_skip_cannot_approve():
    result = run(
        sample(
            "import pytest\n@pytest.mark.skipif(True, reason='later')\ndef test_bad(): assert False"
        )
    )
    assert not result.tests_passed


def test_missing_solution_cannot_approve():
    result = run(sample("def test_one(): assert True", "# empty"))
    assert not result.tests_passed


@pytest.mark.asyncio
async def test_worker_endpoint():
    import httpx
    from src.worker import app

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://runner"
    ) as client:
        response = await client.post(
            "/check",
            json=sample(
                "from solution import x\ndef test_x(): assert x==1"
            ).model_dump(),
        )
    assert response.status_code == 200
    assert response.json()["exit_code"] == 0
