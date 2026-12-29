"""Asynchronous Modal deployment for the hosted analysis pilot."""
import asyncio
from collections import deque
from hmac import compare_digest
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

import modal


APP_ROOT = Path(__file__).resolve().parent.parent
RUN_ROOT = Path("/crosscheck")
PORT = 8170
WORKERS = int(os.environ.get("CROSSCHECK_MODAL_WORKERS", "8"))
if WORKERS not in (8, 16):
    raise ValueError("CROSSCHECK_MODAL_WORKERS must be 8 or 16.")

GENERATION = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
WEB_ASSETS = {
    path.name for path in APP_ROOT.iterdir()
    if path.is_file() and path.suffix in (".js", ".css") and not path.name.startswith("test_")
} | {"index.html", "favicon.ico", "quackle.data", "quackle.wasm", "wordfreq-en-25000-log.json", "LICENSE"}
RUNNER_FILES = {"assets.cjs", "engine-worker.cjs", "jobs.cjs", "service.cjs", "run_review.py"}

app = modal.App("crosscheck-analysis-pilot")
secrets = [modal.Secret.from_name("crosscheck-analysis-pilot",
                                  required_keys=["CROSSCHECK_ENGINE_TOKEN", "CROSSCHECK_CALLBACK_ORIGIN"])]
gateway_image = modal.Image.debian_slim(python_version="3.12").pip_install("fastapi")
engine_image = (
    modal.Image.from_registry("node:22-bookworm", add_python="3.12")
    .pip_install("playwright==1.57.0")
    .run_commands("python -m playwright install --with-deps chromium")
    .add_local_dir(APP_ROOT, str(RUN_ROOT), ignore=lambda path: path.name not in WEB_ASSETS)
    .add_local_dir(APP_ROOT / "hosted", str(RUN_ROOT / "hosted"),
                   ignore=lambda path: path.name not in RUNNER_FILES)
)


def valid_job(value, origin):
    if not isinstance(value, dict):
        return False
    generation = value.get("generation")
    review = value.get("review")
    token = value.get("callbackToken")
    profile = value.get("profile")
    sequence = value.get("sequence", 0)
    try:
        parsed = urlsplit(origin)
        trusted = (parsed.scheme == "https" and parsed.hostname and not parsed.username
                   and not parsed.password and parsed.path in ("", "/")
                   and not parsed.query and not parsed.fragment)
    except ValueError:
        return False
    return (
        trusted
        and isinstance(generation, str) and GENERATION.fullmatch(generation)
        and value.get("callbackUrl") == origin.rstrip("/") + "/api/crossplay/internal/analysis/" + generation
        and isinstance(token, str) and 0 < len(token) <= 1024
        and type(profile) is int and profile in (1, 2, 3)
        and type(sequence) is int and 0 <= sequence < 2 ** 53
        and isinstance(review, dict) and review.get("status") == "completed"
        and isinstance(review.get("id"), str) and isinstance(review.get("turns"), list)
    )


@app.cls(image=engine_image, secrets=secrets, cpu=(WORKERS, WORKERS), memory=4096,
         timeout=675, max_containers=1, scaledown_window=15)
@modal.concurrent(max_inputs=2)
class Engine:
    @modal.enter()
    def start(self):
        self.token = os.environ["CROSSCHECK_ENGINE_TOKEN"]
        self.origin = "http://127.0.0.1:" + str(PORT)
        self.running = set()
        self.completed = deque(maxlen=64)
        self.engine_slot = asyncio.Lock()
        self.node = subprocess.Popen(
            ["node", str(RUN_ROOT / "hosted/service.cjs")],
            env={**os.environ, "CROSSCHECK_ENGINE_WORKERS": str(WORKERS),
                 "CROSSCHECK_ENGINE_HOST": "127.0.0.1", "CROSSCHECK_ENGINE_PORT": str(PORT)},
        )
        request = Request(self.origin + "/health", headers={"Authorization": "Bearer " + self.token})
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline and self.node.poll() is None:
            try:
                with urlopen(request, timeout=2) as response:
                    health = json.load(response)
                if health["readyWorkers"] == WORKERS:
                    self.engine = health["engine"]
                    return
            except OSError:
                pass
            time.sleep(0.2)
        self.stop()
        raise RuntimeError("The hosted engine could not warm its worker pool.")

    @modal.exit()
    def stop(self):
        if self.node.poll() is None:
            self.node.terminate()
            self.node.wait(timeout=5)

    @modal.method()
    async def run(self, job):
        generation = job["generation"]
        if generation in self.running or generation in self.completed:
            return
        self.running.add(generation)
        try:
            async with self.engine_slot:
                payload = {**job, "localEngine": self.origin, "token": self.token,
                           "workers": WORKERS, "engine": self.engine}
                child = await asyncio.create_subprocess_exec(
                    sys.executable, str(RUN_ROOT / "hosted/run_review.py"),
                    stdin=asyncio.subprocess.PIPE,
                )
                try:
                    await child.communicate(json.dumps(payload).encode())
                except asyncio.CancelledError:
                    if child.returncode is None:
                        child.terminate()
                        await child.wait()
                    raise
                if child.returncode == 0:
                    self.completed.append(generation)
        finally:
            self.running.discard(generation)


@app.function(image=gateway_image, secrets=secrets)
@modal.asgi_app()
def gateway():
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse

    api = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    expected = ("Bearer " + os.environ["CROSSCHECK_ENGINE_TOKEN"]).encode()
    origin = os.environ["CROSSCHECK_CALLBACK_ORIGIN"]

    @api.get("/health")
    async def health(request: Request):
        if not compare_digest(request.headers.get("Authorization", "").encode(), expected):
            return JSONResponse({"error": "Unauthorized."}, status_code=401)
        return {"workers": WORKERS}

    @api.post("/jobs")
    async def queue(request: Request):
        if not compare_digest(request.headers.get("Authorization", "").encode(), expected):
            return JSONResponse({"error": "Unauthorized."}, status_code=401)
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > 8 * 1024 * 1024:
                return JSONResponse({"error": "Request is too large."}, status_code=413)
            data.extend(chunk)
        try:
            job = json.loads(data)
        except (ValueError, UnicodeError):
            job = None
        if not valid_job(job, origin):
            return JSONResponse({"error": "Invalid completed review, generation, profile or callback."}, status_code=400)
        await Engine().run.spawn.aio({"sequence": 0, **job})
        return JSONResponse({"generation": job["generation"], "accepted": True}, status_code=202)

    return api
