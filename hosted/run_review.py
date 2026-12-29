"""Run one imported review through the production queue and engine protocol."""
import asyncio
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parent.parent
PAGE_ORIGIN = "http://127.0.0.1:9"
ASSET = re.compile(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*\.(?:js|html|css|json|txt|png|ico|svg)")
REVIEW_TIMEOUT_SECONDS = 600
START_REVIEW = """([review, profile, workers]) => {
  Object.defineProperty(navigator, 'hardwareConcurrency', {value: profile + 1});
  Object.defineProperty(navigator, 'deviceMemory', {value: 8});
  QuackleWorkerPool.browserSize = () => workers;

  class HostedWorker extends EventTarget {
    async postMessage({id, type, payload}) {
      try {
        const reply = await hostedCompute({type, payload});
        if (!this.closed) this.dispatchEvent(new MessageEvent('message', {data: {id, ...reply}}));
      } catch (error) {
        if (!this.closed) this.dispatchEvent(new MessageEvent('message', {data: {id, error: error.message}}));
      }
    }
    terminate() { this.closed = true; }
  }
  quacklePool = new QuackleWorkerPool({createWorker: () => new HostedWorker(), size: workers});
  const request = api;
  api = (path, options) => {
    if (path === 'games/' + encodeURIComponent(review.id) + '/analysis' && options?.method === 'PUT')
      return hostedSave(JSON.parse(options.body));
    return request(path, options);
  };
  const queue = getReviewQueue();
  queue.contexts.set(review.id, makeReviewContext(review, analysisOwner()));
  queue.select(review.id);
  queue.retry();
}"""
FINISHED = """id => {
  const context = reviewQueue.contexts.get(id);
  const progress = analysisProgress(context);
  const settled = !reviewQueue.running && !context.hindsightRunning && !context.perfectRunning;
  return settled && (progress.refined || progress.failed || context.cache.errors.size);
}"""
FINAL_RESULT = """async ([id, debug]) => {
  const context = reviewQueue.contexts.get(id);
  await flushAnalysisSave(context.review, context.cache);
  const hasError = !analysisProgress(context).refined || analysisFailed(context) || context.cache.errors.size ||
    context.quality?.state !== 'done' || context.trend?.state !== 'done';
  reviewQueue.close();
  if (hasError) return {failure: {
    quality: context.quality?.state, chart: context.trend?.state, opening: context.openingState,
    failedTurns: context.states.filter(state => state === 'error').length,
    workerErrors: context.cache.errors.size, saveFailed: Boolean(context.cache.saveError),
    ...(debug ? {messages: [...context.cache.errors.values()], error: context.error,
      openingError: context.openingError, saveError: context.cache.saveError} : {}),
  }};
  return {analysis_version: ANALYSIS_VERSION, turn_analyses: {},
    move_quality: context.quality, win_trend: context.trend};
}"""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def send(url, token, data, timeout):
    request = Request(url, data=data, method="POST", headers={
        "Authorization": "Bearer " + token, "Content-Type": "application/json",
    })
    with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=timeout) as response:
        body = response.read()
        return json.loads(body) if body else {}


class CallbackUnavailable(Exception):
    pass


class Callbacks:
    def __init__(self, job):
        self.url = job["callbackUrl"]
        self.token = job["callbackToken"]
        self.generation = job["generation"]
        self.sequence = job["sequence"]
        self.failed = False
        self.lock = asyncio.Lock()

    async def save(self, payload):
        async with self.lock:
            if self.failed:
                raise CallbackUnavailable("The previous checkpoint was not acknowledged.")
            sequence = self.sequence + 1
            data = json.dumps({**payload, "generation": self.generation, "sequence": sequence},
                              separators=(",", ":"), allow_nan=False).encode("utf-8")
            for attempt in range(4):
                try:
                    await asyncio.to_thread(send, self.url, self.token, data, 10)
                    self.sequence = sequence
                    return {"saved": True}
                except HTTPError as error:
                    if error.code not in (408, 429) and error.code < 500:
                        break
                except (URLError, TimeoutError, OSError, ValueError):
                    pass
                await asyncio.sleep(0.25 * 2 ** attempt)
            # Retry the exact same sequence and content. After an ambiguous save
            # the API can start another run from its last accepted sequence.
            self.failed = True
            raise CallbackUnavailable("The hosted analysis checkpoint was rejected or unavailable.")


async def run_review(job, callbacks):
    from playwright.async_api import async_playwright

    async def serve(route):
        url = urlsplit(route.request.url)
        if f"{url.scheme}://{url.netloc}" != PAGE_ORIGIN:
            return await route.abort()
        if url.path == "/api/crossplay/status":
            return await route.fulfill(json={"configured": False, "auth_required": False})
        name = url.path.lstrip("/") or "index.html"
        if not ASSET.fullmatch(name) or not (ROOT / name).is_file():
            return await route.fulfill(status=404, body="")
        await route.fulfill(path=ROOT / name)

    async def compute(_source, request):
        data = json.dumps({**request, "profile": job["profile"], "engine": job["engine"]},
                          separators=(",", ":"), allow_nan=False).encode("utf-8")
        try:
            return await asyncio.to_thread(send, job["localEngine"] + "/compute", job["token"], data, 125)
        except HTTPError as error:
            try:
                message = json.load(error)["error"]
            except (KeyError, ValueError):
                message = "Hosted Quackle request failed."
            return {"error": message}

    async def save(_source, body):
        return await callbacks.save(body)

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            context = await browser.new_context(service_workers="block")
            await context.route("**/*", serve)
            page = await context.new_page()
            await page.expose_binding("hostedCompute", compute)
            await page.expose_binding("hostedSave", save)
            await page.goto(PAGE_ORIGIN, wait_until="domcontentloaded")
            await page.wait_for_function("typeof entryStarting !== 'undefined' && !entryStarting", timeout=10_000)
            await page.evaluate(START_REVIEW, [job["review"], job["profile"], job["workers"]])
            await page.wait_for_function(FINISHED, arg=job["review"]["id"], timeout=REVIEW_TIMEOUT_SECONDS * 1000)
            return await page.evaluate(FINAL_RESULT, [
                job["review"]["id"], os.environ.get("CROSSCHECK_ENGINE_DEBUG") == "1",
            ])
        finally:
            await browser.close()


async def main(job):
    callbacks = Callbacks(job)
    started = time.monotonic()
    try:
        result = await asyncio.wait_for(run_review(job, callbacks), timeout=REVIEW_TIMEOUT_SECONDS + 15)
        if not result or "failure" in result:
            print("Hosted review stopped before refinement:",
                  json.dumps((result or {}).get("failure", {})), file=sys.stderr)
            raise RuntimeError("Hosted review did not refine.")
        await callbacks.save({**result, "status": "complete"})
    except Exception as error:
        print(f"Hosted review failed ({type(error).__name__}).", file=sys.stderr)
        if not callbacks.failed:
            try:
                await callbacks.save({
                    "analysis_version": "quackle-crossplay-v2", "turn_analyses": {},
                    "status": "failed", "error": "Hosted analysis could not finish.",
                })
            except CallbackUnavailable:
                pass
        return 1
    print(f"Hosted review complete in {time.monotonic() - started:.2f}s.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(json.load(sys.stdin))))
