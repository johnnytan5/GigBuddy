# GigBuddy Technician Co-Pilot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a voice co-pilot on ESP-Mosaico. It walks a technician through the SOP, turns the job into a signed digital agreement, and alerts a supervisor on a fall, using Agora ConvoAI for voice and a FastAPI MCP backend.

**Architecture:** Two tracks run in parallel. Track S is the server: `server/` holds FastAPI + FastMCP + SQLite on 47.84.193.233:8100 behind the existing Cloudflare tunnel. It starts ConvoAI agents with our MCP server, holds job state, and publishes one "screen view" per device. Track F is the firmware: `firmware/` is a fork of the MyBot firmware. It swaps the Bot Station calls in `session.c` for our server, polls the screen view, and renders the avatar and views in LVGL. It also runs a BMI270 fall detector. The tracks meet only at the Device API and screen-view JSON in the spec.

**Tech Stack:** Python ≥3.12, FastAPI, fastmcp ≥2.10, httpx, fpdf2, agora-token-builder, pytest + pytest-asyncio; C11, ESP-IDF 6.2 (pinned by MyBot `bootstrap.py`), LVGL (BSP), cJSON, `espressif/bmi270`.

**Spec:** `docs/superpowers/specs/2026-11-28-technician-copilot-prd.md` (interfaces, view JSON, tool list, system prompt, env vars are defined there; this plan does not repeat them).

## Global Constraints

- Server listens on `127.0.0.1:8100` (port 8000 is taken by `brain.service`); public URL = `PUBLIC_BASE_URL` from a Cloudflare dashboard hostname → `http://localhost:8100`.
- Every `/device/*` request requires `X-Device-Key == DEVICE_KEY`; every `/mcp` request requires `Authorization: Bearer <MCP_TOKEN>`; otherwise 401.
- LLM default `https://api.openai.com/v1/chat/completions` + `gpt-4o-mini`; fully overridable by `LLM_URL`, `LLM_API_KEY`, `LLM_MODEL` (OpenAI-compatible).
- Device string limits: title 64, detail 256, item 96, line 64, max 8 lines, url 192 bytes. Server truncates; firmware parser rejects nothing over limit, it truncates too.
- Fall alert delay 15 s; one alert per fall.
- No transcript stored unless consent granted for that job.
- Commit messages must not contain any AI/Claude attribution or `Co-Authored-By` line (user's CLAUDE.md).
- Secrets live only in `server/.env` (gitignored) and `firmware/sdkconfig.local` (gitignored). Never commit them.
- Priority order when time is short: S1–S6 + F1–F5 (P0) → S7 + F6 (fall, P1) → S8 + S9 (P2). Video recorded by 15:00.

## Review Focus

1. **Tool called before a job exists** (agent jumps ahead): returns the spec's "No open job…" text, never a 500. Test in S3.
2. **Wi-Fi drop mid-job, session restarted**: the same open job continues (steps, findings kept); screen version never goes backwards. Test in S5.
3. **Fall false alarm / repeated triggers**: a cancel (tap or voice) inside 15 s sends nothing; a second `/fall` while one is pending does not double-alert. Test in S7; detector re-arm tested in F6.
4. **Signing edge cases**: empty strokes → 400; signing an already signed agreement → 409 with the same URL. Test in S4.
5. **Non-Latin customer names in the PDF** (e.g. "Tan 陈", "Muthu முத்து"): PDF still renders, unsupported glyphs replaced. Test in S4.

---

## File structure

```
server/
  requirements.txt  .env.example  .gitignore
  app/config.py        Settings dataclass from env
  app/db.py            sqlite3 connection + schema
  app/jobs.py          jobs, events, SOP pointer, job log
  app/sops/aircond_service.json
  app/screen.py        per-device view + version (in memory)
  app/agreement.py     create, sign, render PDF
  app/convoai.py       RTC token, join body, join/leave/speak/history
  app/fall.py          pending alerts, 15 s timer, Telegram
  app/vision.py        P2 photo check
  app/tools.py         FastMCP server wrapping jobs/agreement/fall/vision
  app/device_api.py    /device/{id}/* router
  app/public_api.py    /a/{token}.pdf, /jobs/{id}
  app/main.py          FastAPI app, mounts /mcp
  tests/conftest.py    tmp DB + TestClient fixtures
  tests/test_*.py
  deploy/gigbuddy.service
firmware/              fork of qiuyanli1990/mosaico-BotStation @ 2da83b2
  main/gigbuddy_client.{c,h}   HTTP to server
  main/screen_protocol.{c,h}   pure JSON → screen_view_t
  main/screen_poll.{c,h}       poll task
  main/avatar.{c,h}            LVGL face
  main/views.{c,h}             step/approval/agreement/qr/alert views + signature pad
  main/fall_detect.{c,h}       pure state machine
  main/imu.{c,h}               BMI270 sampling, vibration, button
  main/session.c, main/app_main.c, main/Kconfig.projbuild, main/idf_component.yml (modified)
  tests/host/test_screen_protocol.c, tests/host/test_fall_detect.c, tests/host/run_gigbuddy_tests.sh
```

---

## Track S: server

### Task S1: Scaffold, config, DB, auth

**Files:**
- Create: `server/requirements.txt`, `server/.env.example`, `server/.gitignore`, `server/app/__init__.py`, `server/app/config.py`, `server/app/db.py`, `server/app/main.py`, `server/tests/conftest.py`, `server/tests/test_auth.py`

**Interfaces:**
- Produces: `Settings` (frozen dataclass, every env var in the spec as a lowercase field, defaults per spec), `get_settings() -> Settings` (lru_cache), `db.connect(path:str) -> sqlite3.Connection` (row_factory=Row, creates schema), `db.get_db() -> sqlite3.Connection` (module-level singleton from settings), `main.app: FastAPI`, `main.require_device_key` (FastAPI dependency).
- Schema:
  - `jobs(id INTEGER PK, device_id TEXT, customer_name TEXT, units INT, address TEXT, quote_rm REAL, status TEXT CHECK(status IN('open','closed')), step_index INT DEFAULT 0, consent INT NULL, created_at TEXT)`
  - `events(id INTEGER PK, job_id INT, ts TEXT, kind TEXT, text TEXT, ref TEXT NULL)`, where kind ∈ consent|step|finding|approval_req|approval|agreement|signed|photo|fall|note
  - `agreements(id INTEGER PK, job_id INT, items_json TEXT, notes TEXT, total_rm REAL, token TEXT UNIQUE, strokes_json TEXT NULL, signed_at TEXT NULL)`
  - `transcripts(id INTEGER PK, job_id INT, role TEXT, content TEXT)`
- conftest fixtures: `settings` (monkeypatched env, tmp `DB_PATH`, `DEVICE_KEY=test-key`, `MCP_TOKEN=test-mcp`), `client` (TestClient), `dev_headers = {"X-Device-Key":"test-key"}`.

- [ ] **Step 1: Write failing tests** `test_device_route_requires_key`: GET `/device/mosaico-01/screen` without header → 401, with header → 200 or 204. `test_health`: GET `/health` → 200 `{"ok":true}`.
- [ ] **Step 2:** `cd server && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && pytest -q` → FAIL (app missing).
- [ ] **Step 3: Implement** config, db, `main.py` with `/health` and a placeholder device router (`GET /device/{id}/screen` returns 204), all mounted with `Depends(require_device_key)`. requirements: `fastapi uvicorn[standard] fastmcp>=2.10 httpx fpdf2 agora-token-builder python-dotenv pytest pytest-asyncio`. `.gitignore`: `.env .venv *.db pdf/ photos/`.
- [ ] **Step 4:** `pytest -q` → PASS.
- [ ] **Step 5: Commit** `git add server && git commit -m "server: scaffold FastAPI app, config, sqlite schema, device auth"`

### Task S2: SOP + screen state

**Files:**
- Create: `server/app/sops/aircond_service.json`, `server/app/screen.py`, `server/tests/test_screen.py`
- Modify: `server/app/device_api.py` (real `GET /screen`)

**Interfaces:**
- SOP JSON: `{"id":"aircond_service","title":"Aircond chemical wash","steps":[{"title":str,"detail":str,"checkpoint":str|null}]}`. 8 steps: switch off isolator and confirm no power; cover area and fit wash bag; remove front cover and filters; spray coil with chemical, wait 5 min; rinse coil and blower; check drain pipe flow; refit filters and cover; power on, check cold air and no leaks. `checkpoint` is set on steps 3, 6 and 8 (e.g. "front cover removed, coil visible").
- `screen.set_view(device_id:str, view:str, data:dict) -> int` (returns new version; truncates strings to spec limits), `screen.get(device_id:str) -> dict` (`{"version","view","data"}`, default `{"version":0,"view":"idle","data":{}}`).
- `GET /device/{id}/screen?since=N` → 204 if `version <= N`, else 200 JSON.

- [ ] **Step 1: Write failing tests**
```python
def test_set_view_bumps_version_and_truncates():
    v1 = screen.set_view("d", "step", {"n":1,"total":8,"title":"x"*100,"detail":"y"})
    v2 = screen.set_view("d", "idle", {})
    assert v2 == v1 + 1
def test_title_truncated():
    screen.set_view("d", "step", {"n":1,"total":8,"title":"x"*100,"detail":""})
    assert len(screen.get("d")["data"]["title"]) == 64
def test_poll_since(client, dev_headers):
    assert client.get("/device/d/screen?since=0", headers=dev_headers).status_code == 204
    screen.set_view("d", "qr", {"url":"https://a","caption":"c"})
    r = client.get("/device/d/screen?since=0", headers=dev_headers)
    assert r.status_code == 200 and r.json()["view"] == "qr"
    assert client.get(f"/device/d/screen?since={r.json()['version']}", headers=dev_headers).status_code == 204
```
- [ ] **Step 2:** `pytest tests/test_screen.py -q` → FAIL.
- [ ] **Step 3: Implement** using a dict + `threading.Lock`. `# ponytail: in-memory, lost on restart; device re-polls from 0 and gets idle` (acceptable: jobs persist in SQLite).
- [ ] **Step 4:** PASS.
- [ ] **Step 5: Commit** `"server: SOP data and per-device screen state"`

### Task S3: Job logic

**Files:**
- Create: `server/app/jobs.py`, `server/tests/test_jobs.py`

**Interfaces:**
- `NO_JOB = "No open job. Ask for the customer's name and number of units first."`
- `class NoOpenJob(Exception)`
- `start_job(device_id, customer_name:str, units:int=1, address:str="", quote_rm:float=0) -> int`: closes the device's other open jobs, sets screen `idle`.
- `open_job(device_id) -> sqlite3.Row` (raises NoOpenJob)
- `record_consent(device_id, granted:bool) -> None`
- `next_step(device_id) -> dict | None`: increments `step_index`, logs `step`, sets screen `step` view `{"n","total","title","detail"}`, returns the step or None when done.
- `add_event(job_id, kind, text, ref=None) -> int`
- `add_finding(device_id, text) -> None`
- `job_log(device_id) -> list[str]`: `"HH:MM kind: text"`, ordered by id.
- `request_approval(device_id, item, price_rm) -> str`: returns `"ap_<event_id>"`, logs `approval_req`, sets `approval` view.
- `resolve_approval(device_id, ref:str, approved:bool) -> bool`: logs `approval` "approved|rejected: <item>"; returns False (no-op) if ref already resolved; sets screen back to `idle`.
- `close_job(job_id) -> None`

- [ ] **Step 1: Write failing tests:**
  - `test_tools_without_job_raise`: `next_step`, `add_finding`, `job_log` raise NoOpenJob.
  - `test_step_flow`: start, then `next_step` ×8 return steps 1..8 with `n`, the 9th returns None, screen view == `step` with n=8.
  - `test_start_closes_previous`: two `start_job` calls leave 1 open job.
  - `test_approval_first_tap_wins`: `resolve_approval(ref, True)` → True; then `(ref, False)` → False; `job_log` contains "approved" once and no "rejected".
  - `test_log_format`: regex `^\d\d:\d\d finding: coil dirty$`.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Implement.** SOP loaded once from JSON. Timestamps are local time (`Asia/Kuala_Lumpur`, via `zoneinfo`).
- [ ] **Step 4:** PASS.
- [ ] **Step 5: Commit** `"server: job, SOP progress, findings, approvals"`

### Task S4: Agreement + PDF + public routes

**Files:**
- Create: `server/app/agreement.py`, `server/app/public_api.py`, `server/app/fonts/DejaVuSans.ttf` (copy from `fpdf2`'s bundled test fonts or download from dejavu-fonts GitHub release), `server/tests/test_agreement.py`
- Modify: `server/app/device_api.py` (sign + action routes), `server/app/main.py` (include public router)

**Interfaces:**
- Consumes: `jobs.open_job`, `jobs.add_event`, `jobs.resolve_approval`, `jobs.close_job`, `screen.set_view`.
- `create_agreement(device_id, items:list[dict], notes:str="") -> dict` returns `{"id":"ag_<n>","total_rm":float}`. It validates 1–20 items, each with `desc` (non-empty) and `0 <= price_rm <= 100000`, and raises `ValueError` on bad input. The total is computed by the server and rounded to 2 dp. Sets the `agreement` view: lines `"<desc> RM<price:.2f>"` (max 8; when there are more than 8, the 8th becomes `"+N more"`) and `total_rm`.
- `sign(agreement_id:str, strokes:list) -> str` (public URL `PUBLIC_BASE_URL/a/<token>.pdf`). Raises `EmptySignature` when there are no points and `AlreadySigned(url)` on a second sign. Writes the PDF to `pdf/<token>.pdf`, logs `signed`, closes the job, and sets the `qr` view `{"url", "caption":"Scan for your service agreement"}`.
- `render_pdf(job, events, agreement, strokes) -> bytes`: title, date, customer and address, units, a consent line ("Recording consent: given at HH:MM" / "not given"), an item table with total, approval events, and the signature drawn as lines scaled from 480×480 into a 60×60 mm box. Use the DejaVuSans font. Every string passes through `safe(text) -> str`, which maps any codepoint above U+024F to `?`. DejaVu has no CJK or Tamil glyphs. `# ponytail: CJK/Tamil shown as ?, bundle Noto Sans CJK/Tamil if customers need it`.
- Routes:
  - `POST /device/{id}/agreement/{agreement_id}/sign`: 200 `{"url"}`, 400 for empty strokes, 409 `{"url"}` if already signed.
  - `POST /device/{id}/action`: `approve`/`reject` → `resolve_approval`; `fall_ok` → handled in S7, return 204 for now.
  - `GET /a/{token}.pdf`: `application/pdf`, or 404.
  - `GET /jobs/{job_id}`: minimal HTML (log, transcript, PDF link), protected by `?key=DEVICE_KEY`.

- [ ] **Step 1: Write failing tests:**
  - `test_total_computed_server_side`: items `[{"desc":"Chemical wash","price_rm":150},{"desc":"Gas top-up","price_rm":120.5}]` → `total_rm == 270.5`; screen lines == `["Chemical wash RM150.00","Gas top-up RM120.50"]`.
  - `test_rejects_bad_items`: `[]`, a negative price, and an empty desc each raise ValueError.
  - `test_sign_produces_pdf_and_qr`: the sign route returns a url ending `.pdf`; GET of that path returns `content-type: application/pdf` and a body starting `b"%PDF"`; the screen view is `qr`; the job status is `closed`.
  - `test_sign_empty_400` and `test_sign_twice_409_same_url`.
  - `test_pdf_non_latin_name`: job customer `"Tan 陈 / Muthu முத்து"`; signing returns 200 and the PDF starts with `%PDF`.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4:** PASS.
- [ ] **Step 5: Commit** `"server: digital agreement, signature PDF, public link, job page"`

### Task S5: ConvoAI session start/stop + transcripts

**Files:**
- Create: `server/app/convoai.py`, `server/tests/test_convoai.py`
- Modify: `server/app/device_api.py` (session routes)

**Interfaces:**
- `BASE = "https://api.agora.io/api/conversational-ai-agent/v2/projects/{app_id}"`. Auth is Basic `AGORA_CUSTOMER_ID:AGORA_CUSTOMER_SECRET`.
- `SYSTEM_PROMPT`, `GREETING`: copied verbatim from the spec.
- `build_join_body(s:Settings, device_id:str, channel:str, agent_uid:str, device_uid:str, token:str) -> dict`, with the exact shape:
```json
{"name": "<channel>",
 "properties": {
   "channel": "<channel>", "token": "<token>", "agent_rtc_uid": "1000", "remote_rtc_uids": ["1001"],
   "idle_timeout": 120,
   "advanced_features": {"enable_tools": true},
   "parameters": {"data_channel": "datastream"},
   "asr": {"vendor": "ares", "language": "<ASR_LANGUAGE>"},
   "tts": {"vendor": "<TTS_VENDOR>", "params": <TTS_PARAMS parsed>},
   "llm": {"url": "<LLM_URL>", "api_key": "<LLM_API_KEY>", "params": {"model": "<LLM_MODEL>"},
           "system_messages": [{"role": "system", "content": "<SYSTEM_PROMPT>"}],
           "greeting_message": "<GREETING>", "max_history": 32,
           "mcp_servers": [{"name": "gigbuddy", "endpoint": "<PUBLIC_BASE_URL>/mcp/", "transport": "streamable_http",
                            "headers": {"Authorization": "Bearer <MCP_TOKEN>", "X-Device-Id": "<device_id>"},
                            "allowed_tools": ["*"], "timeout_ms": 10000}]}}}
```
- `rtc_token(s, channel, uid:int) -> str`: `RtcTokenBuilder.buildTokenWithUid(app_id, cert, channel, uid, 1, now+3600)`.
- `async join(s, device_id) -> dict` returns `{"app_id","channel","uid":"1001","agent_uid":"1000","agent_id"}`. The channel is `f"gb_{device_id}_{int(time.time())}"`. Raises `ConvoAIError(status, detail)` on non-2xx.
- `async leave(s, agent_id)`, `async speak(s, agent_id, text)` (`{"text", "priority":"INTERRUPT", "interruptable":false}`), `async history(s, agent_id) -> list[dict]` (`contents`).
- Session registry in `device_api`: `ACTIVE: dict[device_id, agent_id]`. `POST /session/start` leaves any previous agent for the device first. `POST /session/stop` calls `history`; if the device's open job has `consent == 1`, it inserts the rows into `transcripts`; then it calls `leave`. History or leave errors are logged and the route still returns 204.

- [ ] **Step 1: Write failing tests** (httpx mocked with `respx`, add it to requirements):
  - `test_join_body_shape`: `body["properties"]["advanced_features"]["enable_tools"] is True`; the mcp endpoint is `"https://gb.example/mcp/"`; the headers carry `X-Device-Id == "mosaico-01"`; the system message equals `SYSTEM_PROMPT`.
  - `test_llm_override`: with `LLM_URL=https://my.llm/v1/chat/completions` and `LLM_MODEL=qwen`, both appear in the body.
  - `test_start_returns_session` (respx join → `{"agent_id":"A1","status":"RUNNING"}`): 200 with `uid=="1001"` and `agent_id=="A1"`.
  - `test_restart_keeps_job`: start_job + add_finding; session start, stop, start again; `job_log` still has the finding and there is exactly one open job.
  - `test_stop_saves_transcript_only_with_consent`: history returns 2 rows; with consent=1 there are 2 transcript rows, with consent=0 there are 0.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4:** PASS.
- [ ] **Step 5: Commit** `"server: ConvoAI join/leave/speak/history and device session routes"`

### Task S6: MCP tools + deploy + live smoke test

**Files:**
- Create: `server/app/tools.py`, `server/tests/test_tools.py`, `server/deploy/gigbuddy.service`
- Modify: `server/app/main.py` (mount MCP)

**Interfaces:**
- Consumes: everything from S3, S4 and S7 (`cancel_fall_alert`; add it after S7, or stub it to return "No fall alert pending" until then).
- `mcp = FastMCP("gigbuddy")`, with tools named exactly as in the spec table. Each tool resolves its device via `get_http_headers().get("x-device-id", "mosaico-01")` (from `fastmcp.server.dependencies`), calls the S3/S4 function, and returns a short `str` that the LLM speaks from. It catches `NoOpenJob` → `jobs.NO_JOB` and `ValueError` → `f"Invalid: {e}"`.
- Mount: `mcp_app = mcp.http_app(path="/")`; `app = FastAPI(lifespan=mcp_app.lifespan)`; `app.mount("/mcp", mcp_app)`. The bearer check is a small ASGI middleware on the mounted app: no `Authorization: Bearer <MCP_TOKEN>` → 401.
- `gigbuddy.service`: `WorkingDirectory=/root/gigbuddy/server`, `EnvironmentFile=/root/gigbuddy/server/.env`, `ExecStart=/root/gigbuddy/server/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8100`, `Restart=always`.

- [ ] **Step 1: Write failing tests** (in-memory `fastmcp.Client(tools.mcp)`, async):
  - `test_tool_names`: `{t.name for t in await c.list_tools()} >= {"start_job","record_consent","get_next_step","add_finding","get_job_log","request_approval","create_agreement","cancel_fall_alert"}`.
  - `test_no_job_message`: calling `get_next_step` returns text == `NO_JOB`.
  - `test_full_job_via_tools`: start_job → record_consent(True) → get_next_step (text contains "Step 1") → add_finding → request_approval → create_agreement; the result text contains `"RM"` and `"ag_"`.
  - `test_mcp_http_requires_token`: TestClient POST `/mcp/` without a token → 401.
- [ ] **Step 2:** FAIL. **Step 3: Implement.** **Step 4:** PASS. **Step 5: Commit** `"server: MCP tools over streamable HTTP with bearer auth"`.
- [ ] **Step 6: Deploy.** The user adds a Cloudflare dashboard public hostname (e.g. `gigbuddy.<domain>`) → `http://localhost:8100`. Then: rsync `server/` to `/root/gigbuddy/server` (excluding `.venv`, `.env`, `*.db`); create a venv on the server, `pip install -r requirements.txt`, write `.env`; copy the unit to `/etc/systemd/system/` and `systemctl enable --now gigbuddy`.
- [ ] **Step 7: Live smoke test.**
  - `curl https://<host>/health` → `{"ok":true}`.
  - `python -c` a FastMCP `Client("https://<host>/mcp/", auth="<MCP_TOKEN>")` that lists tools → 8+ names.
  - `curl -X POST -H "X-Device-Key: …" https://<host>/device/mosaico-01/session/start` → 200 with `agent_id`; then join the channel from the Agora web demo or the device and say "Service for Encik Ali, 2 units". `journalctl -u gigbuddy` should show the `start_job` tool call. If ConvoAI never calls `/mcp`, apply the spec's fallback (`llm.tools` HTTPS tools) as a new task before continuing.

### Task S7: Fall alerts + Telegram (P1)

**Files:**
- Create: `server/app/fall.py`, `server/tests/test_fall.py`
- Modify: `server/app/device_api.py` (`POST /fall`, `fall_ok` action), `server/app/tools.py` (`cancel_fall_alert`)

**Interfaces:**
- `ALERT_DELAY_S = 15` (overridable in tests).
- `async report_fall(device_id) -> bool` (False if one is already pending). It logs a `fall` event if a job is open and sets the `alert` view `{"text":"Are you OK? Tap if you are OK","seconds":15}`. If `ACTIVE[device_id]` exists, it calls `convoai.speak(agent_id, "I felt a fall. Are you OK?")`, then schedules `asyncio.create_task(_escalate(device_id))`.
- `cancel(device_id) -> bool`: cancels the pending task, logs "fall: cancelled, OK", sets the screen back to `idle`.
- `async send_telegram(text:str)`: `POST https://api.telegram.org/bot<TOKEN>/sendMessage {"chat_id","text"}`. It is a no-op with a warning log when the token is unset.
- Escalation text: `"⚠️ GigBuddy fall alert\nDevice: <id>\nJob: <customer or none>\nTime: <HH:MM>\nNo response for 15 s."`

- [ ] **Step 1: Write failing tests** (`ALERT_DELAY_S=0.1`, `send_telegram` monkeypatched to append to a list):
  - `test_alert_after_delay`: report, sleep 0.2 s → 1 message containing "fall alert".
  - `test_cancel_prevents_alert`: report, cancel, sleep 0.2 s → 0 messages, screen `idle`.
  - `test_double_report_single_alert`: report twice → the second returns False; 1 message.
  - `test_fall_ok_action_cancels`: POST `/action {"action":"fall_ok","ref":""}` within the window → 0 messages.
- [ ] **Step 2:** FAIL. **Step 3: Implement.** **Step 4:** PASS. **Step 5: Commit** `"server: fall alert with 15 s escalation to Telegram"`. Redeploy (S6 Step 6, rsync + `systemctl restart gigbuddy`).

### Task S8: SOP photo check (P2, only if the camera module is in the kit)

**Files:** Create `server/app/vision.py`, `server/tests/test_vision.py`. Modify `device_api.py` (`POST /photo`) and `tools.py` (`check_sop_photo`).

**Interfaces:**
- `save_photo(device_id, jpeg:bytes) -> str`: saves to `photos/<id>.jpg` and logs a `photo` event with ref = photo id. Accepts only bodies ≤ 2 MB that start with `\xff\xd8`, otherwise 400.
- `async check(device_id) -> str`: uses the latest photo and the current step's `checkpoint`. It POSTs to `LLM_URL` with `VISION_MODEL` and a user message holding the text "Checkpoint: <criteria>. Answer PASS or UNSURE, then one short reason." plus `image_url` `data:image/jpeg;base64,…`. It returns the model text, or "No photo yet" / "This step has no photo checkpoint".

- [ ] Steps: tests (respx-mocked LLM returns "PASS cover removed" → the tool returns it; a non-JPEG returns 400; no checkpoint returns the message), then FAIL, implement, PASS, commit `"server: vision SOP photo check"`.

### Task S9: Audio recording (P2, needs an S3-compatible bucket)

Do this only if a bucket and its credentials are available. Use Agora Cloud Recording (`acquire` → `start` in `individual` audio mode at `record_consent(True)` → `stop` at session stop) and store the file key in a `recordings` table. The job page links to the file. Same TDD cycle with respx; commit `"server: Agora cloud recording after consent"`.

---

## Track F: firmware

All firmware commands run in `firmware/`. Build: `bash scripts/idf.sh build`. Flash and monitor: `bash scripts/idf.sh -p <port> flash monitor`. Host tests: `bash tests/host/run_gigbuddy_tests.sh` and `bash tests/ui/run_ui_tests.sh`.

### Task F1: Vendor the firmware and get a baseline build

**Files:** Create `firmware/` (a copy of the upstream repo at `2da83b2`, without `.git` or `mosaico_mybot.bin`). Modify `firmware/.gitignore` (add `sdkconfig.local`, `build*/`, `managed_components/`, `third_party/` if the bootstrap fetches it), and add an upstream note to the root `README.md`.

- [ ] **Step 1:** `git clone https://github.com/qiuyanli1990/mosaico-BotStation /tmp/mb && rsync -a --exclude .git --exclude mosaico_mybot.bin /tmp/mb/ firmware/`
- [ ] **Step 2:** `cd firmware && python3 scripts/bootstrap.py --install-idf && bash scripts/idf.sh --preview set-target esp32s31 && bash scripts/idf.sh build` → `build/*.bin` produced.
- [ ] **Step 3:** Flash the stock build. The device boots and shows the Wi-Fi screen. This is the baseline: any later breakage is ours.
- [ ] **Step 4: Commit** `"firmware: vendor MyBot firmware (upstream 2da83b2)"`

### Task F2: Screen protocol parser (host-tested)

**Files:** Create `firmware/main/screen_protocol.{c,h}`, `firmware/tests/host/test_screen_protocol.c`, `firmware/tests/host/run_gigbuddy_tests.sh` (clang `-std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined`, compiling `managed_components/espressif__cjson/cJSON/cJSON.c` with the stubs dir). Modify `firmware/main/CMakeLists.txt` (add sources).

**Interfaces:**
```c
typedef enum { VIEW_IDLE, VIEW_STEP, VIEW_APPROVAL, VIEW_AGREEMENT, VIEW_QR, VIEW_ALERT } view_kind_t;
typedef struct {
    int version; view_kind_t kind;
    int n, total, seconds;
    char id[24], title[65], detail[257], item[97], url[193], caption[65], text[129];
    char lines[8][65]; int line_count; double price_rm, total_rm;
} screen_view_t;
bool screen_parse(const char *json, screen_view_t *out);  /* false on malformed JSON or unknown view */
```

- [ ] **Step 1: Write failing tests** (plain `assert`):
  - The spec's `step` example parses `n==3`, `total==8`, kind STEP.
  - `approval` gives `price_rm==120.0` and `id=="ap_1"`.
  - `agreement` with 10 lines gives `line_count==8`.
  - A 300-char title is truncated to 64 with a NUL terminator.
  - `{"view":"dance"}` → false; `"not json"` → false.
- [ ] **Step 2:** `bash tests/host/run_gigbuddy_tests.sh` → FAIL. **Step 3: Implement** with cJSON and `snprintf` copies. **Step 4:** PASS.
- [ ] **Step 5: Commit** `"firmware: screen view JSON parser with host tests"`

### Task F3: Server client + replace Bot Station in the session flow

**Files:** Create `firmware/main/gigbuddy_client.{c,h}` and `firmware/main/screen_poll.{c,h}`. Modify `firmware/main/session.c`, `firmware/main/app_main.c`, `firmware/main/Kconfig.projbuild` and `firmware/sdkconfig.local.example`.

**Interfaces:**
```c
esp_err_t gb_session_start(bot_station_conversation_t *out); /* POST /session/start, fills app_id, channel, uid, agent_uid, agent_id */
esp_err_t gb_session_stop(void);
esp_err_t gb_get_screen(int since, char *json, size_t cap, int *http_status);
esp_err_t gb_post_action(const char *action, const char *ref);
esp_err_t gb_post_sign(const char *agreement_id, const char *strokes_json, char *url, size_t cap);
esp_err_t gb_post_fall(void);
void screen_poll_start(void);  /* task: every 1000 ms while session_requested(), else 5000 ms; on 200 parse + views_show() under lvgl lock */
```
- Kconfig adds `GIGBUDDY_API_BASE` (string), `GIGBUDDY_DEVICE_ID` (default `"mosaico-01"`) and `GIGBUDDY_DEVICE_KEY` (string). The HTTP pattern copies `v2v_client.c` `request()`: esp_http_client, crt bundle, 12 s timeout, 8 KB response limit, plus the `X-Device-Key` header.
- `session.c`: replace `bot_station_start_conversation` → `gb_session_start` and `bot_station_stop_conversation(...)` → `gb_session_stop()`. Leave `agora_auth_create_session` and `start_webrtc` unchanged.
- `app_main.c`: skip `bot_station_init()`, set pairing ready via `app_state` so the session auto-start logic is unchanged, and call `screen_poll_start()`. Keep `bot_station.c` in the build. `// ponytail: Bot Station kept compiled but unused; delete after the demo`.
- Until F4/F5 land, `views_show` is a stub that logs the view kind.

- [ ] **Step 1:** Build → compile errors are expected until done; fix to a clean build.
- [ ] **Step 2: Hardware check:**
  - Flash with `sdkconfig.local` pointing at the deployed server.
  - Monitor shows `WHIP credential ready: channel=gb_mosaico-01_…`.
  - The agent greeting is heard from the speaker.
  - Saying "Service for Encik Ali, 2 units" shows `start_job` in `journalctl -u gigbuddy` on the server.
  - After "what's next", the monitor logs `view kind=STEP` within about 1.5 s.
- [ ] **Step 3: Commit** `"firmware: start ConvoAI sessions via GigBuddy server, poll screen views"`

### Task F4: Avatar (idle screen)

**Files:** Create `firmware/main/avatar.{c,h}`. Modify `firmware/main/ui.c` (the idle/home screen hosts the avatar; a tap on the avatar calls `session_request(!session_requested())`) and `firmware/tests/ui/test_ui.c` (preview cases).

**Interfaces:**
```c
typedef enum { AVATAR_SLEEPY, AVATAR_IDLE, AVATAR_LISTENING, AVATAR_THINKING, AVATAR_SPEAKING, AVATAR_ALERT } avatar_mood_t;
lv_obj_t *avatar_create(lv_obj_t *parent);   /* 480x480, black bg (AMOLED) */
void avatar_set_mood(avatar_mood_t mood);
avatar_mood_t avatar_mood_from_state(const char *agent_state, bool session_active); /* "" + !active → SLEEPY; "silent"/"" + active → IDLE; listening/thinking/speaking map 1:1 */
```
- Look: an original mascot, "Buddy", in a flat, friendly mascot-app style. It must not copy any existing character such as Duolingo's owl: no owl, no beak, no Duolingo green.
  - Body: a chubby rounded blob about 260×240 px, teal `#2EC4B6`, with a darker `#1A9E92` 6 px outline.
  - Hat: a yellow hard hat `#FFC93C` on top, made of a rounded-top rect plus a brim bar.
  - Eyes: big white ovals about 70×84 px with black pupils of 34 px, each with a white 10 px highlight dot.
  - Face: pink cheeks `#FF8FA3` at 40% opacity and a small dark smile arc.
  - Background: black (AMOLED).
  - Everything is built from `lv_obj` shapes (radius `LV_RADIUS_CIRCLE`, borders), so no image assets are needed.
- Idle motion: the body breathes with a scale of 100↔103% over 2 s, using `lv_obj_set_style_transform_scale_x/y`. Blink squashes the eyes to 8 px for 120 ms every 3–6 s at random.
- Mood changes:
  - LISTENING: a quick hop (y −18 px, squash 110/90% on landing), eyes 10% bigger, pupils centred.
  - THINKING: pupils up and to the side, hat tilts 8°, three dots pulse above the head.
  - SPEAKING: the mouth becomes an open rounded rect whose height animates 10↔34 px every 150 ms, with a slight body bob.
  - SLEEPY: eyes become closed arcs, the hat slides down 10 px, and a "z" floats up and fades.
  - ALERT: eyes wide with small pupils, body tinted coral `#FF6B6B`, the hat pops up 20 px, and a shake of ±6 px.
- Each mood change plays a 150 ms squash-and-stretch so transitions feel bouncy.
- Burn-in guard: the whole mascot drifts ±8 px every 60 s. `// ponytail: drift timer is the only burn-in guard`.
- The mood is updated from the existing `app_state` agent_state each UI tick.

- [ ] **Step 1:** Add a host test `avatar_mood_from_state` mapping (6 asserts) to `run_gigbuddy_tests.sh` → FAIL → implement → PASS.
- [ ] **Step 2:** Add preview cases for each mood in `tests/ui/test_ui.c`, run `bash tests/ui/run_ui_tests.sh`, and open the generated previews in `build-ui-host/`. The faces should read as cute and distinct at 480×480.
- [ ] **Step 3:** Flash. The idle device shows a blinking face; talking makes it switch listening → thinking → speaking.
- [ ] **Step 4: Commit** `"firmware: animated avatar idle screen driven by agent state"`

### Task F5: Views + signature pad

**Files:** Create `firmware/main/views.{c,h}`. Modify `firmware/tests/ui/test_ui.c` (one preview per view).

**Interfaces:**
```c
void views_show(const screen_view_t *v);   /* VIEW_IDLE → avatar; others replace it full screen */
size_t views_strokes_json(char *out, size_t cap); /* [[[x,y],...],...], points thinned to ≥4 px apart, max 400 points */
```
- **step:** "Step n/N" header (Montserrat 28), title (20), detail wrapped (20). The round screen needs a safe inset of about 60 px.
- **approval:** item, "RM 120.00" large (40), big green Approve and red Reject buttons. A tap sends `gb_post_action("approve"|"reject", id)`; the buttons disable after the first tap.
- **agreement:** lines, a Total row, a signature canvas (about 360×160, touch draws white lines) with Clear and Sign. Sign → `gb_post_sign` → keep showing a spinner until the next poll brings `qr`. Empty canvas → Sign disabled.
- **qr:** `lv_qrcode` 280 px with the caption below (enable `CONFIG_LV_USE_QRCODE=y` in `sdkconfig.defaults`).
- **alert:** red background, text, a seconds countdown, and a full-screen tap target → `gb_post_action("fall_ok","")`.

- [ ] **Step 1:** Add host previews for all 5 views, run the UI tests, and inspect the previews: text fits inside the circle and buttons are at least 80 px.
- [ ] **Step 2:** Add a host test for `views_strokes_json` thinning: 1000 collinear points 1 px apart → ≤ 400 points, valid JSON (parse with cJSON).
- [ ] **Step 3:** Flash and run the full spec demo script, steps 1–6. The PDF opens from the QR on a phone.
- [ ] **Step 4: Commit** `"firmware: step, approval, agreement+signature, QR and alert views"`

### Task F6: Fall detection + AI button + vibration (P1)

**Files:** Create `firmware/main/fall_detect.{c,h}`, `firmware/main/imu.{c,h}` and `firmware/tests/host/test_fall_detect.c`. Modify `firmware/main/idf_component.yml` (`espressif/bmi270: "^1.1.0"`), `Kconfig.projbuild` (thresholds) and `app_main.c` (`imu_start()`).

**Interfaces:**
```c
typedef struct { float freefall_g, impact_g, still_tol_g; int freefall_ms, impact_window_ms, still_ms; } fall_config_t;
/* Kconfig defaults (milli-g / ms): FREEFALL 400 for 80 ms, IMPACT 2500 within 1000 ms, STILL 1000±150 for 2000 ms */
typedef struct { fall_config_t cfg; int state; int64_t t_mark; } fall_detector_t;
void fall_detect_init(fall_detector_t *d, fall_config_t cfg);
bool fall_detect_feed(fall_detector_t *d, float ax, float ay, float az, int64_t t_ms); /* true exactly once per fall, then re-arms */
void imu_start(void); /* 50 Hz task: read BMI270 accel on the BSP I2C bus at 0x69, feed detector; on fall → vibrate GPIO8 3×200 ms, local alert view, gb_post_fall() */
```
- State machine: ARMED → (|a| < freefall_g for ≥ freefall_ms) FREEFALL → (|a| > impact_g within impact_window_ms) IMPACT → (|a| within 1±still_tol_g for still_ms) report → ARMED. Movement during the still phase means the fall is not reported (they got up) → ARMED. A timeout in any state → ARMED.
- Find the BSP's I2C handle getter in `third_party/esp-mosaico-bsp` (`grep -rn "i2c_get\|i2c_master_bus_handle" third_party/esp-mosaico-bsp`) and use it. Do not create a second bus.
- AI button GPIO7 (active low, 50 ms debounce) → `session_request(!session_requested())`, polled in the same IMU task.
- Log `|a|` at 10 Hz under `CONFIG_GIGBUDDY_IMU_LOG` for threshold tuning.

- [ ] **Step 1: Write failing host tests** with synthetic traces at 20 ms:
  - 1 g for 1 s → no fall.
  - 0.2 g for 200 ms, 3.5 g spike, 1 g for 2.5 s → exactly one true.
  - The same trace but with motion of 1.6 g during stillness → no fall.
  - A 3.5 g spike with no free-fall (a bump) → no fall.
  - Two falls in sequence → two trues (re-arm works).
- [ ] **Step 2:** FAIL. **Step 3: Implement** `fall_detect.c`, then `imu.c`. **Step 4:** Host tests PASS; build clean.
- [ ] **Step 5: Hardware check:**
  - Wear the device on a lanyard and drop it about 40 cm onto a cushion: vibration, then the alert view. If a session is live, the agent asks "Are you OK?". Tapping cancels.
  - Repeat without tapping: the Telegram message arrives about 15 s later.
  - Walking or bending for 1 min: no alert. Tune the Kconfig values from the `|a|` log if needed.
  - Press the AI button: the session toggles.
- [ ] **Step 6: Commit** `"firmware: BMI270 fall detection, vibration, AI button"`

### Task F7: Camera capture (P2, only if the module is in the kit)

Spike first: check whether `esp_capture` (already a dependency) has a video source for the Mosaico camera on the left header H2. If there is none within 30 min, drop it. If there is: on a `step` view whose step has a checkpoint, show a "Photo" button. It captures one JPEG, then `POST /device/{id}/photo` and tells the technician to say "check my work". Commit `"firmware: checkpoint photo capture"`.

---

## Demo checklist (after the P0 tasks)

- [ ] Run spec demo steps 1–6 end to end three times without a reset.
- [ ] Job page `/jobs/<id>?key=…` shows the log, transcript and PDF.
- [ ] Record the 2-minute video by 15:00, with avatar close-ups and a shot of the QR → PDF on a phone.
