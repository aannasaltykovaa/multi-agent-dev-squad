"""Private Compose service, never publish the runner port."""

import subprocess
from threading import Lock
from fastapi import FastAPI
from .schemas import CodeArtifact, Execution
from .sandbox import run

app = FastAPI(docs_url=None, redoc_url=None)
lock = Lock()


@app.post("/check")
def check(code: CodeArtifact) -> Execution:
    with lock:
        try:
            return run(code)
        except subprocess.TimeoutExpired:
            return Execution(
                exit_code=124, stderr="Exceeded 10 second limit.", stdout=""
            )
