"""Measure one synthetic full review through the detached hosted endpoint."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
from threading import Event, Thread
import time
from urllib.request import Request, urlopen
from uuid import uuid4


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from crossplay_server import CrossplayError, Handler, game_review


def fixture_review():
    fixture = json.loads((ROOT / "tools/fixtures/nyt.json").read_text())
    game = next(game for message in fixture["subscription"]["msgs"]
                for game in message.get("recent-games", {}).get("games", [])
                if game["id"] == "mockgame01")
    return game_review(game, fixture["player"]["player"]["user_id"])


def results_in(snapshot):
    def full_result(key):
        fields = json.loads(key)
        model = fields[0]
        if model == "quackle-review-v1":
            return fields[1] == "review"
        if model == "quackle-rack-draw-v1":
            return fields[1] == "draw"
        if model == "quackle-opening-draw-v1":
            return fields[3] == 277
        if model == "private-best-state-v1":
            return fields[2] > 64 and fields[4] == snapshot["win_trend"]["policyId"]
        if model == "perfect-info-move-v1":
            return fields[3] > 64
        return False

    return {key: result for key, result in snapshot["turn_analyses"].items() if full_result(key)}


def run(workers, profile, timeout):
    token = secrets.token_urlsafe(24)
    generation = str(uuid4())
    finished = Event()
    progress = {}
    raw = {}
    status = {}
    started = 0.0
    path = "/api/crossplay/internal/analysis/" + generation

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):
            if self.path != path or self.headers.get("Authorization") != "Bearer " + token:
                self.send_error(401)
                return
            result = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if result["sequence"] != status.get("sequence", 0) + 1:
                self.send_error(409)
                return
            try:
                Handler.validate_game_analysis(result)
            except CrossplayError as error:
                print("Checkpoint rejected by the app validator:", error, file=sys.stderr)
                self.send_error(error.status)
                return
            raw.update(result.pop("turn_analyses"))
            status.update(result)
            seconds = time.monotonic() - started
            progress.setdefault("first_checkpoint", seconds)
            if result.get("move_quality", {}).get("state") == "done":
                progress.setdefault("grades_checkpoint", seconds)
            if result.get("win_trend", {}).get("state") == "done":
                progress.setdefault("chart_checkpoint", seconds)
            self.send_response(204)
            self.end_headers()
            if result.get("status"):
                progress["completed"] = seconds
                finished.set()

    with ThreadingHTTPServer(("127.0.0.1", 0), Callback) as callback_server:
        callback = "http://127.0.0.1:" + str(callback_server.server_port)
        thread = Thread(target=callback_server.serve_forever, daemon=True)
        thread.start()
        env = {
            **os.environ, "CROSSCHECK_ENGINE_TOKEN": token, "CROSSCHECK_CALLBACK_ORIGIN": callback,
            "CROSSCHECK_ENGINE_WORKERS": str(workers), "CROSSCHECK_ENGINE_PYTHON": sys.executable,
            "CROSSCHECK_ENGINE_HOST": "127.0.0.1", "CROSSCHECK_ENGINE_PORT": "0",
        }
        cold_started = time.monotonic()
        with subprocess.Popen(
            ["node", str(Path(__file__).with_name("service.cjs"))], env=env,
            stdout=subprocess.PIPE, text=True,
        ) as node:
            try:
                for line in node.stdout:
                    match = re.search(r"listening at (127\.0\.0\.1:\d+)", line)
                    if match:
                        origin = "http://" + match[1]
                        break
                else:
                    raise RuntimeError("Hosted engine failed to start.")
                headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
                deadline = time.monotonic() + 20
                while True:
                    with urlopen(Request(origin + "/health", headers=headers), timeout=5) as response:
                        health = json.load(response)
                    if health["readyWorkers"] == workers:
                        break
                    if time.monotonic() > deadline:
                        raise TimeoutError("Hosted engine did not warm all workers.")
                    time.sleep(0.15)
                ready_seconds = time.monotonic() - cold_started
                payload = {
                    "generation": generation, "profile": profile, "review": fixture_review(),
                    "callbackUrl": callback + path, "callbackToken": token,
                }
                started = time.monotonic()
                with urlopen(Request(origin + "/jobs", headers=headers, data=json.dumps(payload).encode()),
                             timeout=5) as response:
                    if response.status != 202:
                        raise RuntimeError("Hosted job submission failed.")
                if not finished.wait(timeout):
                    raise TimeoutError("Hosted review exceeded its benchmark time limit.")
                if status["status"] != "complete":
                    raise RuntimeError("Hosted analysis did not complete.")
            finally:
                node.terminate()
                callback_server.shutdown()
                thread.join()

    signature = runpy.run_path(str(ROOT / "tools/benchmark-analysis.py"))["signatures"]
    results = results_in({**status, "turn_analyses": raw})
    points = status["move_quality"]["points"]
    if len(points) != len(payload["review"]["turns"]) or not results:
        raise RuntimeError("Hosted review has incomplete benchmark data.")
    return {
        "workers": workers, "profile": profile, "engine": health["engine"],
        "turns": len(points), "checkpoints": status["sequence"], "results": len(results),
        "warmup_seconds": ready_seconds, "milestones_seconds": progress,
        **signature(results, points),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=(1, 3, 8, 16), default=8)
    parser.add_argument("--profile", type=int, choices=(1, 2, 3), default=1)
    parser.add_argument("--timeout", type=int, default=240)
    args = parser.parse_args()
    print(json.dumps(run(args.workers, args.profile, args.timeout), indent=2))


if __name__ == "__main__":
    main()
