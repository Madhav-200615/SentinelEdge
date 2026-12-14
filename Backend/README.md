# AI Sentinel Backend

FastAPI backend serving the AI Sentinel RE-003 dashboard data and input-specific PPE analysis.

Default canonical inputs:

```text
6_RESULTS/08_RISK_ENGINE/RE-003/risk_events.json
6_RESULTS/08_RISK_ENGINE/RE-003/risk_summary.json
6_RESULTS/07_EVENT_FUSION/EF-004/fused_events.json
```

## Install

Use Python 3.12 on Intel macOS and install with the platform constraints:

```bash
cd 4_CODE/09_BACKEND/09_BACKEND/AI-Sentinel-Backend
python3.12 -m venv ~/.venvs/ai-sentinel
~/.venvs/ai-sentinel/bin/python -m pip install -r requirements.txt -c constraints-macos-x86_64.txt
~/.venvs/ai-sentinel/bin/python -m pip check
```

For tests, also install:

```bash
~/.venvs/ai-sentinel/bin/python -m pip install -r requirements-dev.txt -c constraints-macos-x86_64.txt
```

The detailed Intel macOS setup, including the RAG dependencies, is in `MACOS_INTEL_SETUP.md`.

## Configure

Defaults point at the canonical `RE-003` results directory. Override only when needed:

```bash
export AI_SENTINEL_RESULTS_DIR="/path/to/AI-SENTINEL/6_RESULTS/08_RISK_ENGINE/RE-003"
```

Optional vars: `AI_SENTINEL_PPE_MODEL`, `AI_SENTINEL_CHROMA_DIR`, `AI_SENTINEL_RAG_URL`, `GROQ_API_KEY`,
`AI_SENTINEL_ZONES_DIR`, `AI_SENTINEL_MAX_HAZARD_ZONES`, `AI_SENTINEL_BACKUPS_DIR`,
`AI_SENTINEL_VIDEO_QUEUE_MAX`, `AI_SENTINEL_RATE_LIMIT_DEFAULT`, `AI_SENTINEL_LOG_LEVEL`.

Browser origins are an explicit allowlist. Defaults are localhost/127.0.0.1 on
ports 3000, 4173, 5173, and 8000. For any other frontend origin:

```bash
export AI_SENTINEL_CORS_ORIGINS="https://sentinel.example.com,http://localhost:5173"
```

Wildcards are rejected at startup because CORS credentials are enabled.

## Authentication

Authentication is required by default for every route except `GET /api/health`,
`GET /api/ready`, and `POST /api/auth/login`. Generate the credentials locally:

```bash
~/.venvs/ai-sentinel/bin/python -m app.auth generate-secret
~/.venvs/ai-sentinel/bin/python -m app.auth hash-password
export AI_SENTINEL_AUTH_USERNAME="supervisor"
export AI_SENTINEL_AUTH_PASSWORD_HASH='scrypt$16384$8$1$...'
export AI_SENTINEL_AUTH_SECRET='<generated secret>'
```

The login endpoint returns a Bearer token and also sets an HttpOnly session
cookie. Use `AI_SENTINEL_AUTH_COOKIE_SECURE=1` behind HTTPS. The explicit
`AI_SENTINEL_AUTH_DISABLED=1` switch is for isolated tests/local development only.
See `B9_OPERATIONAL_HARDENING.md`.

## Run

```bash
cd 4_CODE/09_BACKEND/09_BACKEND/AI-Sentinel-Backend
~/.venvs/ai-sentinel/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000
Swagger: http://127.0.0.1:8000/docs (requires authentication)

## API

GET /api/health
GET /api/ready
POST /api/auth/login
POST /api/auth/logout
GET /api/auth/me
GET /api/events
GET /api/events?worker_id=1
GET /api/risks
GET /api/risks?level=HIGH
GET /api/summary
GET /api/workers
GET /api/workers/{worker_id}
GET /api/analysis/status
POST /api/analyze (multipart image frame)
GET /api/video/sources
POST /api/video/jobs (multipart video upload)
POST /api/video/jobs/from-project
GET /api/video/jobs/{job_id}/media (byte-range streaming)
GET /api/video/jobs/{job_id}/result
GET /api/video/zones/{owner_type}/{owner_id}
POST /api/video/zones/{owner_type}/{owner_id}
GET /api/video/zones/{owner_type}/{owner_id}/{zone_id}
PUT /api/video/zones/{owner_type}/{owner_id}/{zone_id}
DELETE /api/video/zones/{owner_type}/{owner_id}/{zone_id}
GET /api/reports
POST /api/reports
GET /api/admin/backups
POST /api/admin/backups
GET /api/admin/backups/{backup_id}

## Tests

```bash
cd 4_CODE/09_BACKEND/09_BACKEND/AI-Sentinel-Backend
~/.venvs/ai-sentinel/bin/python test_backend.py
~/.venvs/ai-sentinel/bin/python -m pytest \
  test_api_contract.py test_rag_gateway.py test_video_workflow.py \
  test_reports.py test_incidents.py test_b7_hardening.py \
  test_b8_hazard_zones.py test_b9_hardening.py -v
```

The default pytest run skips the opt-in real-model video smoke test. Set
`AI_SENTINEL_RUN_VIDEO_SMOKE=1` to run it.

## Media analysis

The desktop frontend sends an uploaded image, a captured camera frame, or a sampled frame from a selected video to `POST /api/analyze`. The endpoint loads the supplied project checkpoint at `5_TRAINED_MODELS/PPE_DETECTION/01_BASELINE/weights/best.pt` (override with `AI_SENTINEL_PPE_MODEL`) and returns detections, PPE evidence, an input-specific score, and limitations. The single-image endpoint does not run tracking, pose, event fusion, or hazard zones.

## Browser access, media, and API errors (Phase B7)

- `GET /api/video/jobs/{job_id}/media` streams the original uploaded or
  allowlisted project video with `Accept-Ranges: bytes`; normal and `Range`
  requests are supported for seeking. `/stream` is an alias. The source must
  belong to that job directory or match the project-video allowlist exactly.
- Uploads use unpredictable temporary names, reject path-bearing filenames,
  enforce the configured size limit, validate the declared video MIME type, and
  verify that the content is decodable before creating a job. Partial files and
  job directories are cleaned up on failure.
- API responses never include server filesystem paths for video/report sources;
  use `media_url` and the documented endpoints instead.
- Errors keep the existing `detail` field and add an additive machine-readable
  `error: {code, message}` object. Missing canonical data returns `503
  DATA_UNAVAILABLE` instead of an unhandled 500.
- `GET /api/reports` adds `total`, `limit`, `offset`, and `has_more`; `count`
  remains the number of reports in the current page.

## Hazard zones and intrusion signals (Phase B8)

Zone configurations are stored outside the project tree, one atomic JSON file
per project video or video job. `owner_type` is `project` or `job`; zone
polygons use normalized `0..1` coordinates so they remain valid for every
frame size. A job-specific configuration overrides a project configuration.
Uploaded jobs may pass an initial zone list as a `zones` JSON string form field;
project jobs may pass a `zones` array in the request body.

```json
{
  "name": "Forklift aisle",
  "polygon": [[0.12, 0.55], [0.48, 0.55], [0.48, 0.92], [0.12, 0.92]],
  "enabled": true,
  "coordinate_system": "normalized"
}
```

Recorded-video processing checks each actual ByteTrack worker bbox bottom-center
against every enabled zone. Consecutive sampled frames for the same track and
zone are collapsed into one intrusion event; leaving the zone and re-entering
creates a new event. Results add `hazard_zones` and `intrusions` with per-zone
summaries, frame/seconds timing, stable zone IDs, and evidence frame URLs.
Existing PPE results and risk scores are unchanged. Intrusions are a separate
geometric safety signal and are **not** added to the live PPE risk score; the
offline canonical RE-003 hazard penalty is also unchanged.

Configuration: `AI_SENTINEL_ZONES_DIR` (default
`~/.cache/AI-SENTINEL/hazard_zones`) and `AI_SENTINEL_MAX_HAZARD_ZONES` (50).
See `B8_HAZARD_ZONES.md` for validation, API, result-schema, and test details.


## Operational hardening (Phase B9)

- All sensitive routes require the single supervisor session; only health,
  readiness, and login are public.
- JSON logs include request/correlation IDs and redact credentials, cookies, and
  absolute paths. Incoming `X-Request-ID` is validated and echoed.
- Default rate limits protect login, analysis, uploads, reports, incident sync,
  and backup creation; overloaded queues return `503` with `Retry-After`.
- Incident and hazard-zone backups use verified, timestamped manifests outside
  the project tree. Restore is an offline CLI that creates a pre-restore backup.
- The video queue is bounded, rejects overload predictably, cancels safely, and
  reports queued/running jobs as interrupted after restart or shutdown.
- Startup validates authentication configuration, safe numeric limits, and
  runtime paths outside the project/canonical results tree.

See `B9_OPERATIONAL_HARDENING.md` for configuration, deployment, and recovery
details.
