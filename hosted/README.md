# Hosted Crosscheck analysis pilot

The Node process runs the web worker, dictionary, and WASM from the same checkout as the app. It keeps one engine per CPU worker warm. A detached review uses a separate headless browser to run the app's review queue. The browser can read local assets and submit work to that engine. It does not need an NYT session, a Supabase credential, or access to the public app.

## Run locally

Install Node.js 22 or later and Playwright for Python. Install its Chromium browser with `python3 -m playwright install chromium`. Set `CROSSCHECK_ENGINE_PYTHON` if the Python with Playwright differs from the system Python.

Run `node hosted/service.cjs` with these environment variables.

| Variable | Value |
|---|---|
| `CROSSCHECK_ENGINE_TOKEN` | The shared bearer token used by the app backend |
| `CROSSCHECK_CALLBACK_ORIGIN` | The app's trusted HTTPS origin. A loopback HTTP origin works for local tests |
| `CROSSCHECK_ENGINE_WORKERS` | Number of engine workers. Defaults to up to 8 available workers |
| `CROSSCHECK_ENGINE_PORT` | Port. Defaults to 8170 on loopback |
| `CROSSCHECK_ENGINE_HOST` | Bind address. Defaults to 127.0.0.1 |

Each request uses the bearer token. `GET /health` reports the asset fingerprint and warm worker count. `POST /compute` runs a leaf operation using `{type,payload,profile}`. The profile pins the client's sampling profile when a whole review runs. Optional `engine` rejects a mismatched asset fingerprint.

`POST /jobs` accepts a completed review in `{review,generation,sequence,profile,callbackUrl,callbackToken}` and returns 202. The callback URL must be the configured origin plus `/api/crossplay/internal/analysis/{generation}`. The worker sends partial results through that URL with the callback bearer token. It retries an unacknowledged checkpoint with the same sequence and body. A game has one job, which both players follow if both accounts are in the pilot. A one-worker device uses fewer late-game samples, so it does not follow a job started from a device with more workers, or the reverse. The app backend gives each job 90 seconds to send its first checkpoint, then renews that window after each accepted update. If the worker reports failure or stops making progress, the app resumes on the device by default. After a lease expires, an eligible new hosted generation can also start from the persisted results. If a service resumes the same generation, it must use the last accepted sequence. A local service keeps one review active and up to eight queued.

## Measure

```sh
node --test hosted/test_service.cjs
python3 hosted/benchmark.py --workers 8 --profile 1
python3 hosted/benchmark.py --workers 16 --profile 1
```

The benchmark uses the checked-in six-turn synthetic game, validates every callback with the app's server validator, and reports warmup, saved progress, full completion, and result fingerprints. Its checkpoint times include the save path. The browser harness measures visible UI milestones. Use `CROSSCHECK_ENGINE_DEBUG=1` only with synthetic inputs to include worker error messages in local logs.

## Modal pilot

Use the same app and engine revision for the app backend and the hosted worker. With the Modal CLI configured on Python 3.11 or later, create a secret named `crosscheck-analysis-pilot` holding `CROSSCHECK_ENGINE_TOKEN` and `CROSSCHECK_CALLBACK_ORIGIN`. Keep the callback bearer token on the app backend. It is passed only for the review's callback.

```sh
CROSSCHECK_MODAL_WORKERS=8 modal deploy hosted/modal_app.py
```

Apply all migrations before setting `CROSSCHECK_CALLBACK_TOKEN` on the app backend. Set the app backend's `CROSSCHECK_ENGINE_ORIGIN` to the resulting gateway origin, set matching engine and callback settings, and put the participating account IDs in `CROSSCHECK_HOSTED_ANALYSIS_USERS`.

The gateway schedules a Modal function and responds before analysis starts. The function owns the compute until the review finishes and the last checkpoint is acknowledged. It reuses warm engines across calls, runs one review at a time in one container, and scales to zero. Set `CROSSCHECK_MODAL_WORKERS=16` before deployment to test the larger allocation.
