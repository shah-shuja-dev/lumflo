# LumFlo — Project Plan

> **Visual vision-AI workflows on a potato.** Drag, connect, run: camera → detect → classify → JSON / CSV / TXT, on a CPU-only laptop.

Status: **plan approved for design, build not started.** Date: 2026-12-03.
Owner: Shuja. Primary goal: **Upwork showpiece** (polish, reproducibility, honest numbers).

---

## 0. How to read this plan

- **Decided** = you told me, or I decided and you didn't object. Listed in §1.
- **Verified** = I ran it and saw it work. **Unverified** = a design or estimate. §13 lists both so nothing is passed off as measured.
- Every speed or RAM figure in this document is an **estimate until the spike runs on your laptop**.

---

## 1. Decisions log

| # | Decision | Source |
|---|---|---|
| 1 | Product name **LumFlo**, own brand. Logo: ring with a flow line ending in a yellow dot (`logo/lumflo-logo.svg`). | You |
| 2 | Goal: **Upwork showpiece first**, product hardening later. | You |
| 3 | Cameras: **browser webcam** (getUserMedia → server) + **IP/RTSP**; **video file/image upload** as a third source. | You (recommended option) |
| 4 | Inference backend is **pluggable**: ONNX Runtime on CPU by default; **Triton as an optional adapter**. | You |
| 5 | Workflow = **typed pipeline graph** (branches and filters, no loops). Segmentation (SAM2) is an optional node. | You |
| 6 | Models are **generic slots**. Classes come from the model; custom class lists must work everywhere. | You (correction) |
| 7 | Default detector family **Apache-licensed** (YOLOX / RTMDet). YOLO (Ultralytics, AGPL) is an optional plug-in, not bundled. | I decided (you delegated) |
| 8 | Demo use cases: **person → hard hat**, **vehicle → type**. | You |
| 9 | Design: **neumorphic + glass**, Inter / Lato / Open Sans, Lucide icons, reference-matched nodes, ports and edges. **Dark and light** themes. | You |
| 10 | Corner stats are **latency-focused** (fps, detect ms, classify ms, dropped, RAM, nodes). | You |
| 11 | Port colours: frame blue, detections yellow, crops violet, labels green, masks pink, records white. | You |
| 12 | v1 has **no cloud sharing, no multiplayer, no in-app training.** | Scope control |

---

## 2. Constraints (binding)

- Hardware: **Intel i7-6500U (2C/4T), 7.9 GB RAM, ~11.5 GB free disk, no NVIDIA GPU, no budget.**
- Docker Desktop + WSL2 (Ubuntu) work. WSL2 cannot easily see USB cameras → webcam goes through the browser.
- Anything that doesn't fit these limits is out of scope for v1, or sits behind an opt-in profile.

---

## 3. Product scope

### 3.1 v1 must do

1. Create a workflow on a canvas by dragging nodes and connecting typed ports.
2. Run it live on a webcam, an RTSP stream, or a video file.
3. See live preview with detection overlays, per-node latency, and a results table.
4. Download results as **JSON, CSV or TXT**.
5. Import and export the workflow as a JSON file.
6. Import **your own ONNX models** with custom class lists, and have every node adapt to the model's classes.
7. Run on the target laptop without freezing it (drop-oldest backpressure, memory ceiling).

### 3.2 Explicitly out of v1

Cloud/team sharing, multiplayer cursors, training or fine-tuning in-app, arbitrary user Python nodes, loops in graphs, GPU tuning, mobile layout, authentication beyond a single-user local login.

### 3.3 Stretch (after v1 is accepted)

SAM2/MobileSAM segment node, Triton adapter validated, sandboxed custom-code node, tracker node (persistent IDs), webhook / MQTT export, Postgres profile.

---

## 4. Architecture

```
Browser (React + React Flow)
   │  REST (workflows, models, runs)      WebSocket (events, preview, webcam frames)
   ▼                                              ▲
Django + DRF + Channels  ───── Redis (queues, channel layer) ─────┐
   │ (API, auth, storage)                                          │
   ▼                                                               ▼
SQLite (default) / Postgres (opt)                     Inference worker (Python)
                                                      ├─ Source adapters (RTSP/PyAV, file, browser frames)
                                                      ├─ Graph executor (topological, per frame)
                                                      └─ InferenceBackend
                                                          ├─ OnnxRuntimeBackend  (default, CPU)
                                                          └─ TritonBackend       (optional profile)
```

### 4.1 Processes and containers

| Service | Role | Default |
|---|---|---|
| `web` | Django + DRF + Channels (uvicorn). Serves API, WebSocket, static UI. | on |
| `worker` | Runs pipelines. Separate process so inference never blocks the API. | on |
| `redis` | Channel layer and frame/result queues. | on |
| `postgres` | Optional DB. SQLite is the default for a light self-host. | profile |
| `triton` | Optional CPU Triton server. Multi-GB image, so opt-in only. | profile |

### 4.2 Frame transport

- **Browser webcam:** `getUserMedia` → downscale (≤640 px long side) → JPEG → binary WebSocket at 2–5 fps → Channels consumer → worker queue.
- **RTSP/IP camera:** PyAV (FFmpeg) reader thread in the worker, always keeps **only the latest frame**; the executor samples at the configured rate.
- **File:** decoded at the sample rate; a run ends at EOF.
- **Backpressure:** bounded queue with **drop-oldest**. The UI always shows the freshest result, and `dropped` is counted and displayed.

### 4.3 Graph runtime

1. Validate the graph JSON (§5): schema, ports, types, no cycles, required params.
2. Compile to a topological order; resolve model manifests.
3. Per sampled frame, execute nodes in order, passing typed values between ports.
4. Emit events: `frame` (JPEG preview), `overlay` (detections/labels/masks), `stats` (per-node ms, fps, dropped, RSS), `record` (result rows).
5. Persist records to the run store; export on demand.

### 4.4 Inference backends

```python
class InferenceBackend(Protocol):
    def load(self, manifest: ModelManifest) -> ModelHandle: ...
    def infer(self, handle: ModelHandle, batch: np.ndarray) -> list[np.ndarray]: ...
    def unload(self, handle: ModelHandle) -> None: ...
```

- **OnnxRuntimeBackend:** `intra_op_threads` from settings, **default 1** (spike: on the 2C/4T i7-6500U, 2 and 4 threads were *slower* — contention), sequential execution, graph optimisation on.
- **Model residency:** at most **two models resident** by default; others loaded lazily and evicted (LRU). SAM-class models are evicted immediately after use.
- **TritonBackend:** HTTP/gRPC client against a CPU Triton. Same interface; selected per model. Documented as **supported but only claimed verified once tested** (§13).

---

## 5. Workflow graph format

```json
{
  "schema": 1,
  "name": "hard-hat-check",
  "nodes": [
    {"id": "src",  "type": "source.webcam",  "params": {"fps": 3}, "pos": [46, 372]},
    {"id": "det",  "type": "detect",         "params": {"model": "yolox-tiny", "classes": ["person"], "conf": 0.35}},
    {"id": "crop", "type": "crop",           "params": {"padding": 8}},
    {"id": "cls",  "type": "classify",       "params": {"model": "hard-hat-cls"}},
    {"id": "ser",  "type": "serialize",      "params": {"format": "json", "fields": ["label", "score", "box"]}}
  ],
  "edges": [
    {"from": ["src", "frame"],       "to": ["det", "frame"]},
    {"from": ["src", "frame"],       "to": ["crop", "frame"]},
    {"from": ["det", "detections"],  "to": ["crop", "detections"]},
    {"from": ["crop", "crops"],      "to": ["cls", "crops"]},
    {"from": ["cls", "labels"],      "to": ["ser", "labels"]},
    {"from": ["det", "detections"],  "to": ["ser", "detections"]}
  ]
}
```

### 5.1 Port types

| Type | Colour | Payload |
|---|---|---|
| Frame | blue | image + timestamp + frame id |
| Detections | yellow | `[{id, box, score, class_id, class_name}]` |
| Crops | violet | `[{det_id, box, image}]` |
| Labels | green | `[{target_id, label, score, topk}]` |
| Masks | pink | `[{target_id, rle, score}]` |
| Records | white | `[dict]` rows for export |

Connections are **type-checked at drag time**. An incompatible port refuses to snap and flashes red.

### 5.2 Node catalogue (v1)

| Node | In → Out | Params | Notes |
|---|---|---|---|
| Source (Webcam / RTSP / File / Image) | – → Frame | device or URL, sample fps, resize | RTSP credentials stored encrypted |
| Detect | Frame → Detections | model, classes (from model), confidence, NMS IoU | Class picker is built from the manifest |
| Crop | Frame + Detections → Crops | padding, min size | Cap on crops per frame (default 4) |
| Classify | Crops (or Frame) → Labels | model, top-k, min score | Labels typed from the manifest |
| Segment *(stretch)* | Frame + Detections → Masks | model, box prompts | SAM2 / MobileSAM, on-demand |
| Filter | Detections / Labels → same | condition (`label == "no hat"`, `score > 0.8`) | Dropdowns offer real class names |
| Serialize | Labels / Detections / Masks → Records | format JSON / CSV / TXT, field map, template | Declarative post-processing, see §5.3 |
| Live preview | Frame (+ overlays) → – | overlays on/off | Glass caption with summary |
| Results | Records → – | – | Table plus download |

### 5.3 Custom post-processing (v1 stance)

"Custom functions that serialise predictions" are delivered **declaratively**:

- field selection and renaming,
- filters and thresholds,
- aggregations (count per label, min/max score),
- a **restricted expression language** (no imports, no attribute access, no I/O) for computed fields and text templates.

**Arbitrary Python nodes are not in v1.** They need a real sandbox and add a security surface; see stretch §3.3.

---

## 6. Models

### 6.1 Manifest (every model has one)

```json
{
  "id": "hard-hat-cls",
  "task": "classification",
  "runtime": "onnx",
  "input": {"size": [224, 224], "mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225], "layout": "NCHW", "color": "RGB"},
  "labels": ["no hat", "hat"],
  "output": {"type": "softmax"},
  "license": "…", "source": "…"
}
```

For detectors, `output.decoder` names how to read the raw output (`yolox`, `yolov8`, `rtmdet_end2end`, `ssd`). Labels come from the manifest, `labels.txt`, or ONNX metadata; the import wizard asks if none exist.

### 6.2 Import flow

1. Upload `.onnx` (+ optional `labels.txt` / manifest).
2. Wizard infers task and shape from the ONNX graph, then asks for decoder, preprocessing and labels where it can't.
3. **"Test this model"** runs a sample image and shows raw output, decoded boxes or top-k, and latency. A bad import fails here with a clear error.
4. The model appears in the library with classes, input size, task and **measured CPU latency on this machine**.

### 6.3 Shipped defaults (to be confirmed by the spike)

| Role | Candidate | Licence | Status |
|---|---|---|---|
| Detect | **YOLOX-nano (416 px) — chosen default** | Apache-2.0 | **Measured i7-6500U: 58 ms detect / 81 ms e2e / ~11 fps / 121 MB @ 1 thread (2026-12-07)** |
| Detect (alt) | RTMDet-tiny via MMDeploy | Apache-2.0 | Unverified |
| Classify (demo A) | Hard-hat / no-hat tiny classifier | depends on dataset | **Does not exist yet** — see §12 risk 1 |
| Classify (demo B) — **chosen for v1** | MobileNetV2 ImageNet (`mobilenet-imagenet`) → type | ONNX Zoo Apache-2.0 / torchvision BSD-3 | **Runs on i7-6500U (spike + engine e2e)** |
| Segment | SAM2 Hiera-Tiny, MobileSAM/EdgeSAM fallback | Apache-2.0 | Unverified ONNX export path |
| YOLO (optional) | Ultralytics export | **AGPL-3.0** | Adapter only, never bundled |

Export recipes (YOLOX, MMDetection/MMDeploy, MMPretrain, Ultralytics, SAM2) live in `docs/models/`.

---

## 7. API surface (DRF + Channels)

| Resource | Endpoints |
|---|---|
| Workflows | `GET/POST /api/workflows`, `GET/PUT/DELETE /api/workflows/{id}`, `POST …/validate`, import/export JSON |
| Models | `GET /api/models`, `POST /api/models` (upload), `POST /api/models/{id}/test`, `DELETE` |
| Runs | `POST /api/workflows/{id}/runs`, `POST /api/runs/{id}/stop`, `GET /api/runs/{id}/results?format=json\|csv\|txt` |
| Sources | `GET /api/sources/probe` (RTSP reachability), source presets |
| WebSocket | `/ws/runs/{id}/` (events), `/ws/webcam/{run}/` (browser frame upload) |

---

## 8. Frontend

- **Stack:** React + TypeScript + Vite, `@xyflow/react` (React Flow) for the canvas, Zustand for state, CSS variables for tokens (no runtime CSS-in-JS cost on a weak GPU).
- **Custom nodes** match the design: title above the card, ports inside an inset panel, controls beneath; states idle / selected / running / error / disabled.
- **Screens:** Editor (main), Models library, Runs history, Sources, Settings. The dock tabs map to these.
- **Canvas:** pan, zoom, fit, minimap, multi-select, copy/paste, undo/redo, keyboard-accessible, auto-save.
- **Live preview:** `<canvas>` overlay drawn from `overlay` events, so the video element isn't re-encoded in the browser.

---

## 9. Design system (from approved screens)

Source of truth: `screens/index.html` (renders both themes). Approved renders: `screens/lumflo-editor-dark.png`, `screens/lumflo-editor-light.png`.

### 9.1 Principles

Neumorphic raised cards and recessed (inset) panels; glass only on three surfaces (dock, tool stack, floating toolbars); thin muted edges; coloured glowing ports; large radii; breathing room.

### 9.2 Tokens

| Token | Dark | Light |
|---|---|---|
| Canvas | `#17171b → #0c0c0e` radial | `#f1f3f7 → #e2e6ee` radial |
| Card | gradient `#323237 → #1f1f23` | gradient `#fbfcfe → #e7eaf0` |
| Inset panel / field | `#1a1a1d` / `#141416` | `#e3e7ee` / `#dce1e9` |
| Text / muted | `#f4f4f6` / `#8e8e98` | `#14171d` / `#586070` |
| Frame (blue) | `#76b6fc` | `#3a8cf0` |
| Detections (yellow) | `#e6f65c` | `#b8c91a` |
| Labels (green) | `#62df80` | `#27b955` |
| Error (red) | `#ff6669` | `#ef4a4f` |
| Masks (pink) / Crops (violet) | `#f08ad0` / `#a78bfa` | `#dc58b4` / `#7656ee` |
| Primary button | white on dark | near-black on light |

Dark values are **measured from your reference**; light values are **derived by me and awaiting your approval at implementation review**. The reference's muted grey measured ~3.4:1 contrast; we use ~5.6:1 (WCAG AA).

### 9.3 Type, icons, motion

- **Inter** for all UI and numbers (`tabular-nums`); **Lato** for marketing/README site headings; **Open Sans** for long-form docs and tooltips. All self-hosted via `@fontsource/*`.
- **Lucide**, 1.5 px stroke.
- Motion: short eased transitions; running state uses a gentle glow pulse; everything respects `prefers-reduced-motion`.

### 9.4 Performance on weak hardware

- Backdrop blur on **max three** surfaces; nodes stay opaque.
- **Low-power visuals** toggle: glass → flat translucent, glows off, shadows simplified.
- Overlays drawn on a single `<canvas>`; the preview updates at the source fps, not 60.
- Every interactive element has a 1 px border so focus and hover stay visible in the low-contrast neumorphic style.

---

## 10. Hardware budget (estimates, unverified)

| Item | Approx RAM |
|---|---|
| Windows + background | ~2.5 GB |
| WSL2 + Docker (capped via `.wslconfig`, e.g. 5 GB) | up to 5 GB |
| ↳ Redis | ~30 MB |
| ↳ Django web (uvicorn) | ~150–250 MB |
| ↳ Worker + one detector + one classifier | ~0.5–1 GB |
| ↳ SAM-class model (loaded on demand) | +1 GB, evicted after use |
| Browser tab with the editor | ~0.5–0.8 GB |

Hard rule: the worker enforces a **memory ceiling** and refuses to load a model that would exceed it, with a clear message. Disk: models directory limited and reported; Triton image (multi-GB) only if the user opts in.

---

## 11. Phases and acceptance criteria

Time figures are rough effort estimates, not commitments.

| Phase | Deliverable | Done when | Est. |
|---|---|---|---|
| **0. Spike** | `vision-spike/bench.py` run on your laptop | You send `spike_results.json`; we pick default models and thread count from real numbers. | 1–2 days (you run it) |
| **1. Engine** ✅ | Graph schema, validator, executor, node registry, exporters, CLI `lumflo run workflow.json` | **Done 2026-12-07: 25 tests pass; `people-count` runs headless on vtest.avi → JSON/CSV/TXT. `vehicle-type` run on a street clip → bicycles/motorcycles classified to ImageNet type synsets (mountain bike, motor scooter, moped, tricycle). Cars still TBD: nano misreads overhead/far cars, needs a street-level car clip.** | 4–6 days |
| **2. API + sources** ✅ | Django, DRF, Channels, worker, Redis; webcam, RTSP, file sources; model registry and import wizard backend | **Done 2026-12-07 (heavy half): Run model + endpoints (queue/stop/results); `run_worker` process; drop-oldest buffer + memory ceiling + 2-model LRU; Channels WS (events out + webcam ingest); file/RTSP via cv2 pump; RTSP url Fernet-encrypted + masked; `make prove` passes 15 checks incl. backpressure/ceiling/class-adaptation/export goldens + benchmark. 42 tests green (31 engine + 11 api, incl. worker e2e on vtest.avi and a WebsocketCommunicator test on the in-memory layer). Not yet booted here: `docker compose up` (image written, not built) and webcam e2e (needs a browser, Phase 3). | 5–7 days |
| **3. Editor UI** | React Flow canvas, custom nodes, model-aware pickers, run controls, live preview + overlays, results table, downloads | A new user builds the demo workflow from scratch in under 5 minutes. | 7–10 days |
| **4. Design pass** | Final dark and light themes, low-power mode, component sheet, accessibility checks | Matches approved screens side by side; WCAG AA on text; keyboard-operable canvas. | 4–5 days |
| **5. Proof + packaging** | `make prove`, README with benchmark table and honest limits, demo video/GIF, case study | A stranger clones, runs two commands, and reproduces the numbers on their machine. | 3–4 days |
| **6. Stretch** | Segment node, Triton adapter validated, tracker, custom-code sandbox | Each shipped behind a flag with its own tests. | later |

### 11.1 `make prove` (proof script, modelled on Moorly's `npm run prove`)

1. Graph validation: invalid graphs rejected (cycles, missing ports, type mismatch).
2. Port type-check refusal.
3. **Backpressure:** a deliberately slow model never grows the queue; `dropped` is reported.
4. **Memory ceiling:** a long run stays under the configured RSS.
5. **Class adaptation:** swapping the classifier changes the available labels, filters and export columns with no code change.
6. Export snapshot tests (JSON / CSV / TXT) against golden files.
7. Benchmark table (fps, p50/p95 per stage, RAM) printed and saved for the README, labelled with the machine it ran on.

---

## 12. Risks and mitigations

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| 1 | **No hard-hat classifier exists in our hands.** A public PPE dataset must be found, licence-checked, and a tiny classifier trained or fine-tuned. | Demo A blocked | Fall back to **demo B (vehicle → type)** with a stock ImageNet MobileNet; train demo A on a free GPU tier (Colab/Kaggle) once a licence-clean dataset is chosen. |
| 2 | CPU too slow for useful fps | Weak demo | Spike picks the model; lower resolution; sample rate 1–3 fps; nano model; honest fps shown in UI. |
| 3 | SAM2 too slow / ONNX export unreliable | Segment node late | It stays stretch, on-demand and keyframe only; MobileSAM/EdgeSAM fallback. |
| 4 | WSL2 can't pass USB cameras | Webcam fails | Already solved by design: browser capture. |
| 5 | Glass/blur janks on integrated GPU | UI feels slow | Max three blur surfaces, low-power toggle, measure on target. |
| 6 | RAM exhaustion from Docker + browser | Freezes | `.wslconfig` cap, memory ceiling in worker, SQLite default, optional profiles. |
| 7 | Licence mix (AGPL YOLO, model weights) | Legal friction | Apache default; YOLO adapter unbundled; every model manifest records its licence. |
| 8 | Biometric/attribute classifiers (e.g. gender) are sensitive | Reputation, regulation | The classifier is generic; demos use neutral classes; docs carry a responsible-use note for personal-attribute models. |
| 9 | RTSP URLs contain credentials | Secret leakage | Encrypt at rest, never log, mask in UI. |
| 10 | Expression language escapes sandbox | Security | Restricted evaluator with an allow-list, fuzz tests, no arbitrary Python in v1. |

---

## 13. Verified vs unverified (honest status)

**Verified on the target i7-6500U (2026-12-07 webcam spike, real MobileNetV2 classifier, 1 person/frame):**
- yolox_nano @ 1 thread: detect p50 58.3 ms, classify p50 23.2 ms, e2e p50 80.7 ms, **11.16 fps**, peak RSS 121 MB.
- Thread count is counterproductive here: nano drops to 9.0 fps (2 thr) and 7.4 fps (4 thr); tiny is slower than nano throughout. Default thread count = 1.
- `spike_results.json` saved in `vision-spike/`. Caveat: only 1.4 GB system RAM was free (heavy apps not closed), so the *system* baseline is skewed; process RSS is clean.
- **Engine (Phase 1) e2e, 2026-12-07:** detect→crop→classify→serialize runs headless on video (OpenCV `vtest.avi`); 28 tests pass (validator, restricted expr, exporter goldens, e2e); CLI writes JSON/CSV/TXT. `lumflo` console script installs via `pip install -e backend`. Verified in the `.venv` on this laptop, not just a container.
- **vehicle→type demo, 2026-12-07:** `vehicle-type` on a street clip detected bicycles/motorcycles (yolox-nano, 0.37–0.76) and classified type (MobileNetV2 → mountain bike / motor scooter / moped), 30 records in JSON+CSV+TXT. Finding: yolox-nano@416 handles close/street-level subjects well but misreads overhead (parking-lot) and far-field cars — a model-capability limit, not a pipeline bug; a street-level car clip or a stronger detector is the fix.

**Verified (in this container, not on your laptop):**
- YOLOX-nano and YOLOX-tiny ONNX download and run; output shape `(1, 3549, 85)` matches the decoder.
- Crop → classify code path runs (synthetic MobileNet-shaped network).
- Benchmark script produces its report and JSON.
- Lucide icons and self-hosted Inter render in the screens.
- Design screens render in dark and light.

**Not verified:**
- ~~Any speed or RAM number on the i7-6500U~~ — **done 2026-12-07** (see the verified block above).
- Detection accuracy of the decoder on real footage (no people in my test frames).
- Any real hard-hat classifier, MMPretrain/MMDeploy export, SAM2 ONNX export, RTSP ingestion, WebSocket webcam streaming, Triton on CPU.
- Light-theme palette approval (derived, not from a reference).

The camera frame in the design screens is a **drawn illustration**; fps and latency figures there are mock values.

---

## 14. Repository layout (planned)

```
lumflo/
├─ plan.md
├─ README.md                 # honest limits, benchmark table, quick start
├─ docker-compose.yml        # web, worker, redis (+ profiles: postgres, triton)
├─ Makefile                  # up, down, test, prove, bench
├─ backend/
│  ├─ lumflo/                # Django project
│  ├─ api/                   # DRF resources
│  ├─ stream/                # Channels consumers
│  └─ engine/                # graph, nodes, backends, decoders, exporters (importable without Django)
├─ frontend/                 # Vite + React + React Flow
├─ models/                   # manifests (weights downloaded, not committed)
├─ docs/                     # export recipes, architecture, design system
├─ design/                   # approved screens + tokens (from screens/)
├─ vision-spike/             # benchmark script (exists)
└─ scripts/                  # prove, export helpers
```

The `engine` package has **no Django dependency**, so the CLI and tests run without the web stack.

---

## 15. Licensing

- LumFlo: **MIT** (proposed; confirm). It is a clean-room build.
- Dependencies: Django (BSD), ONNX Runtime (MIT), React Flow (MIT), Lucide (ISC), Inter (OFL), YOLOX / MMDetection / MMPretrain / SAM2 (Apache-2.0).
- Ultralytics (AGPL-3.0): optional, user-installed, never bundled.
- Each model's weights licence is recorded in its manifest and surfaced in the library.

---

## 16. Upwork packaging

- README opens with the problem, a 30-second GIF, and the benchmark table **labelled with the hardware it ran on** (i7-6500U, 8 GB, no GPU).
- Case study structure: problem → constraints → architecture choices (pluggable backend, drop-oldest, declarative post-processing) → measured results → honest limitations.
- Screenshot set: dark and light editor, model import wizard, results export.
- Claim wording stays factual: "runs on CPU-only laptops"; no "real-time" claim beyond the measured fps.

---

## 17. Open items

1. **Run the spike** on your laptop and send `spike_results.json` (or the printed table). This blocks model selection.
2. **Hard-hat classifier source:** pick a dataset to train on a free GPU tier, or ship vehicle → type first.
3. **Light theme:** approve the derived palette after the first implemented screen.
4. **App licence:** confirm MIT.
5. **Stats panel meanings:** confirmed as latency-focused; per-stage detail to expand on click (decide at Phase 4).
6. **Outside this repo (housekeeping):** add ChroTrack to the Upwork profile; set profile visibility to public; skills swap (drop Database Architecture, Edge AI, AWS Development; add Stripe API, API Development, Software Architecture & Design).

---

## 18. Immediate next steps

1. You run `vision-spike/bench.py` and send results.
2. I choose default models and threads from real numbers, then update §6.3 and §10 with measured values.
3. Phase 1 starts: engine package, graph validator, executor and CLI, with tests first.
