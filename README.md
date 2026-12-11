<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/cover-dark.png">
  <source media="(prefers-color-scheme: light)" srcset="docs/cover-light.png">
  <img src="docs/cover-dark.png" alt="LumFlo">
</picture>

# LumFlo

A visual builder for computer-vision pipelines. Drop a source, a detector, a
classifier and an exporter onto a canvas, wire them together, press Run, and
watch frames, detections and records stream back into the editor as it runs.
That is the whole product.

It is a Django + Channels backend with a React Flow editor, and inference runs
on ONNX Runtime on the CPU. It runs on your own machine, there is no hosted
plan, and it does not call home. No GPU, no cloud.

I built it because most computer-vision demos need a GPU, a cloud key, or a
notebook you can't hand to a non-engineer, and the camera -> detect -> classify
-> CSV plumbing gets rewritten for every project. LumFlo makes that pipeline
something you draw, run and export.

Inspired by node editors like n8n and ComfyUI; not a fork of either and not
affiliated. The models are nano / mobile class, chosen so the whole thing runs
on a 2-core laptop.

## What it does

- **Node canvas.** Drag sources (file, image, webcam, RTSP), detect, crop,
  classify, filter, serialize, preview and results onto a canvas and connect
  them. Connections are type-checked as you draw them, so an invalid graph
  can't be built.
- **Live run.** Press Run and JPEG frames, per-node timings, detections and
  output records stream into the preview panel, the results table and a stats
  bar over a WebSocket.
- **Backpressure.** When inference is slower than the source, the newest frame
  wins and older frames are dropped instead of queued, so latency stays bounded
  and memory stays flat. Each run reports how many it dropped.
- **Runs with or without a broker.** A single `runserver` executes the graph
  in-process; Docker Compose adds Redis and a separate worker for the
  multi-process path. Same engine either way.
- **Export.** Records to JSON, CSV or TXT, deterministically (sorted JSON keys,
  stable CSV column order).
- **One catalogue.** The node catalogue is one source of truth, served to the
  editor, so the palette and the type checker never drift apart.
- **Light and dark.** Both themes are first class, switched from the top bar.

## Screenshots

Everything below is the app running the bundled `people-count` graph.

| | |
|---|---|
| ![Editor](docs/shots/editor-dark.png) | ![Live run](docs/shots/live-run-dark.png) |
| The graph on the canvas, dark | Live run: streamed frame, results, stats |
| ![Live run, light](docs/shots/live-run-light.png) | ![Node palette](docs/shots/node-palette.png) |
| The same run, light | The node palette / catalogue |

## What is proven, and how to check it

| Claim | Check |
|---|---|
| Graph validation refuses invalid wiring: a type mismatch, a second edge into one input, a missing source | `make test` (`backend/tests/test_validate.py`) |
| Records export to JSON, CSV and TXT deterministically | `backend/tests/test_export.py`; sample output in `out/` |
| Drop-oldest backpressure keeps the newest frame and keeps memory flat when inference is slower than the source | `backend/tests/test_framebuf.py`, `backend/tests/test_e2e.py` |
| The pipeline runs end to end on a CPU and the numbers are reproducible | `make prove` writes [docs/benchmark.md](docs/benchmark.md) |
| The editor's graph <-> flow conversion and connection type checker | `cd frontend && npm test` |
| The node catalogue feeds the editor's palette and type checker from one source | `cd backend && python manage.py test api` |

Measured on an i7-6500U (2 cores) via `make prove`: detect p50 71 ms, classify
p50 107 ms, end-to-end p50 177 ms, about 5 fps engine throughput, peak RSS
119 MB. The live end-to-end FPS inside the browser is lower, because it also
JPEG-encodes each frame and ships it over the WebSocket under drop-oldest. The
figures and their limits are in [docs/benchmark.md](docs/benchmark.md), labelled
with the machine that produced them and never passed off as other hardware.

## Run it

Needs Python 3.10+ and Node 20+. Model weights are gitignored; fetch them once.

```bash
git clone https://github.com/shah-shuja-dev/lumflo.git && cd lumflo
python scripts/fetch_models.py        # yolox-nano + mobilenet-imagenet into models/
python scripts/fetch_sample_clip.py   # optional: the OpenCV demo clip
```

**Dev (verified path, no broker).** A single `runserver` runs workflows
in-process, so there is nothing else to stand up:

```bash
pip install -r backend/requirements.txt
python backend/manage.py migrate
python backend/manage.py runserver 8000     # API + WebSocket on :8000

cd frontend && npm ci && npm run dev         # editor on http://localhost:5173
```

Open <http://localhost:5173> and press **Run** on the bundled `people-count`
graph: the preview fills, the results table populates and the stats update.

**Full stack (web + worker + redis).** The multi-process path, inference off the
web process:

```bash
make up                 # or: docker compose up --build  (daphne API on :8000)
```

**Tests and proof.**

```bash
make test               # engine unit tests + the Django/API suite
make prove              # engine-only reproducibility proof, rewrites docs/benchmark.md
```

## How it works

- **Engine / transport split.** The `engine` package (graph, validate, a tiny
  expression language, export, the frame buffer, nodes, executor) has no Django
  imports. The same engine runs under `runserver`, under the Docker worker, and
  under `make prove`, which is why the proof can be engine-only.
- **Ports and types.** Edges carry one of `frame`, `detections`, `crops`,
  `labels`, `masks`, `records`. The validator refuses a type mismatch or a
  second edge into one input; the polymorphic `filter` node passes its input
  type straight through. The editor mirrors the same rules from the catalogue,
  so a bad connection is rejected as you draw it, not at run time.
- **Live run.** A run streams `frame` (JPEG), `stats` (per-node ms, fps,
  dropped, rss), `record` and `done` events over `/ws/runs/<id>/`. With no Redis
  the run executes in a daemon thread inside the web process
  (`LUMFLO_INPROCESS_RUNS`, on by default); with Redis a separate worker picks
  it up.
- **Backpressure.** The source fills a one-slot buffer that keeps only the
  newest frame; the executor consumes as fast as the CPU allows and the rest are
  dropped. A fast file replayed into a slow pipeline therefore shows many
  dropped frames and flat memory, by design.
- **Inference.** YOLOX-nano (detect) and MobileNet-ImageNet (classify) run on
  ONNX Runtime on the CPU. Weights live in `models/` (gitignored), fetched by
  `scripts/fetch_models.py`; a soft memory ceiling is set by
  `LUMFLO_MEM_CEILING_MB`.

## API (JSON)

`GET /api/nodes/` (the catalogue the editor is built from) · `GET /api/models/` ·
`GET|POST /api/workflows/` · `GET|PUT|DELETE /api/workflows/:id/` ·
`POST /api/workflows/:id/runs/` (start a run) · `GET /api/runs/:id/` ·
`POST /api/runs/:id/stop/` · and the live stream on `WS /ws/runs/:id/`.

## Known limits

- The run preview shows the raw frame; detection boxes are streamed but not yet
  drawn on it. A browser webcam capture path, model-aware parameter pickers, a
  delete-node/edge affordance and a dedicated Sources screen are scoped but not
  built yet (the file source defaults to the bundled clip).
- It is a desktop canvas tool. There is no phone layout.
- Docker Compose stands up the API, worker and Redis; the editor is the Vite dev
  server above. Serving the built editor from the same container is not wired
  yet.
- Postgres and CPU Triton are opt-in compose profiles (`--profile postgres`,
  `--profile triton`); SQLite is the default and the app DB is not wired to
  Postgres yet.
- The models are nano / mobile class, chosen to run on a CPU, not for maximum
  accuracy.
