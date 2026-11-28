# PRD: GigBuddy Technician Co-Pilot (hackathon MVP)

Nov 28, 2026 · Tan Hao Wen, Lim Jia Le · Business case: [BRD](../../BRD-technician-copilot.md)

GigBuddy is an ESP-Mosaico clipped to a technician's shirt. The technician talks to it hands-free; an Agora ConvoAI agent answers, calls our backend tools, and drives the round screen. When nothing is on screen, a cute avatar shows what the agent is doing.

## Goals

Ship a working end-to-end demo of one Coway water dispenser circuit repair (breadboard rig: LED, resistor, servo as the dispense valve), recorded on video by 15:00:

1. Voice job flow: start job, consent, SOP steps, findings, recall, extra-work approval.
2. Digital agreement built from the conversation, signed on the touch screen, delivered as a PDF via QR code.
3. Fall detection with a voice and touch check, then a Telegram alert to the supervisor.

Non-goals: multi-tenant accounts, a supervisor app beyond a read-only job page, offline mode, court-grade e-signature, WhatsApp delivery, on-device STT/LLM/TTS.

## Users

- **Technician** (wearer): hands busy, often on a ladder, speaks English/Malay mix.
- **Customer**: reads the screen, taps Approve, signs, scans the QR.
- **Supervisor**: receives Telegram fall alerts, opens the job page.

## Feature requirements

Priority: P0 = must be in the video, P1 = should, P2 = stretch.

| ID | Feature (BRD #) | Pri | Acceptance criteria |
| --- | --- | --- | --- |
| FR-1 | Job start + consent (6) | P0 | "Service for Encik Ali, 2 units" creates a job. The agent asks for recording consent before anything else; consent yes/no is logged with a timestamp. No consent → no transcript is stored for that job. |
| FR-2 | Teach next step (2) | P0 | "What's next?" returns the next SOP step aloud and shows a step card "Step n/N" within 1.5 s of the tool call. |
| FR-3 | Findings + recall (1) | P0 | Findings are logged with time. "What did I do?" summarises the job log (steps, findings, approvals) in at most 3 sentences. |
| FR-4 | Extra-work approval (7) | P0 | The agent flags work outside the quote; the screen shows item + RM price with Approve / Reject; the first tap wins and is logged. |
| FR-5 | Digital agreement (7) | P0 | At job end the agent calls `create_agreement` with line items; the server computes the total; the screen shows lines + total + signature pad; after signing the screen shows a QR to a public PDF with job details, items, approvals, consent time and the signature. |
| FR-6 | Transcript (6) | P0 | On session stop, ConvoAI history is saved to the job (only if consent was given) and shown on the job page. Audio recording is P2 (needs a storage bucket for Agora Cloud Recording). |
| FR-7 | Fall detection (8) | P1 | Free-fall, then impact, then stillness on the BMI270 triggers vibration, an alert screen and (if a session is live) the agent saying "Are you OK?". A tap or a spoken "I'm OK" cancels. After 15 s without cancel, the supervisor gets a Telegram message with device, job and time. |
| FR-8 | SOP photo check (3) | P2 | At a checkpoint step, a photo is uploaded; a vision LLM checks the step's visible criteria and answers pass / unsure with a reason; the technician confirms. Depends on the camera module (left slot) being in the kit. |
| FR-9 | Avatar | P0 | Idle screen shows "Buddy", an original cute cartoon mascot drawn in LVGL: a teal blob with a yellow hard hat and big eyes, bouncy squash-and-stretch animation, no human face, not a copy of any existing character. Mood follows agent state: idle, listening, thinking, speaking; alert during a fall. |
| FR-10 | Start/stop | P0 | Pressing the AI button (GPIO7) or tapping the avatar starts a session; pressing again stops it. |

## Architecture

```
 Mosaico (C, ESP-IDF, MyBot fork)            Agora cloud                    Our server (FastAPI, 47.84.193.233:8100, via Cloudflare tunnel)
 ┌──────────────────────────────┐   WHIP/RTC  ┌──────────────────────┐ MCP  ┌──────────────────────────────────────────┐
 │ mic/speaker, AEC, WebRTC     │◄──────────►│ ConvoAI agent         │─────►│ /mcp  tools: start_job, get_next_step ...│
 │ avatar + views (LVGL)        │  datastream │ ASR → LLM → TTS       │      │ /device/{id}/*  session, screen, actions │
 │ IMU fall detector, button    │  (state,    └──────────────────────┘      │ /a/{token}.pdf  public agreement         │
 │ polls /device/{id}/screen    │ transcripts)        ▲ join/speak/history  │ /jobs/{id}      read-only job page       │
 └──────────────┬───────────────┘                     └───────────────────── │ SQLite, Telegram, vision LLM             │
                └──────────── HTTPS (X-Device-Key) ───────────────────────► └──────────────────────────────────────────┘
```

Session start: device → `POST /device/{id}/session/start` → server builds an RTC token and calls ConvoAI `join` with our MCP server, returns `{app_id, channel, uid, agent_uid, agent_id}` → device mints its own WHIP credential (existing `agora_auth_create_session`) and connects. This replaces Bot Station pairing; the rest of the MyBot media path is unchanged.

Screen: every tool that changes the screen sets the device's view and bumps a version. The device polls `GET /device/{id}/screen?since=<version>` every 1 s during a session and every 5 s otherwise.

## Interfaces

### Device API (header `X-Device-Key: <DEVICE_KEY>`, prefix `/device/{device_id}`)

| Method, path | Body | Response |
| --- | --- | --- |
| POST `/session/start` | none | 200 `{"app_id","channel","uid","agent_uid","agent_id"}` |
| POST `/session/stop` | none | 204 |
| GET `/screen?since=<int>` | none | 200 `{"version":int,"view":str,"data":{}}`, or 204 if `version <= since` |
| POST `/action` | `{"action":"approve"\|"reject"\|"fall_ok","ref":str}` | 204 |
| POST `/agreement/{agreement_id}/sign` | `{"strokes":[[[x,y],...],...]}` (screen px, 0–479) | 200 `{"url":str}` |
| POST `/fall` | none | 202 |
| POST `/photo?ref=<ph_n>` | JPEG bytes (`image/jpeg`, max 2 MB); `ref` optional (none = labelled by current SOP step) | 200 `{"photo_id":str}`, 400 not JPEG, 409 no job or already uploaded |

### Screen views

| view | data |
| --- | --- |
| `idle` | `{}` (device shows avatar) |
| `step` | `{"n":3,"total":8,"title":str,"detail":str}` |
| `approval` | `{"id":"ap_<n>","item":str,"price_rm":number}` |
| `agreement` | `{"id":"ag_<n>","lines":[str],"total_rm":number}` |
| `qr` | `{"url":str,"caption":str}` |
| `alert` | `{"text":str,"seconds":15}` |
| `photo` | `{"id":"ph_<n>","kind":str,"note":str,"capture":bool}`: show the label and a Snap button; `capture:true` means shoot now |

String limits on device: title 64, detail 256, item 96, each line 64, max 8 lines, url 192 bytes. The server truncates to these limits.

### MCP tools (streamable HTTP at `/mcp`, headers `Authorization: Bearer <MCP_TOKEN>`, `X-Device-Id: <device_id>`)

| Tool | Args | Effect / returns |
| --- | --- | --- |
| `start_job` | `customer_name:str, units:int=1, address:str="", quote_rm:float=0` | opens job (closes any open one for the device) |
| `record_consent` | `granted:bool` | logs consent |
| `get_next_step` | none | advances SOP pointer, shows `step` view, returns step text, or "All steps done" |
| `add_finding` | `text:str` | logs finding |
| `get_job_log` | none | timestamped lines of the job |
| `request_approval` | `item:str, price_rm:float` | shows `approval` view, returns approval id |
| `create_agreement` | `items:[{"desc":str,"price_rm":float}], notes:str=""` | stores agreement, shows `agreement` view, returns id + server total |
| `request_photo` | `kind:before\|after\|old_part\|new_part\|damage\|reading, note:str=""` | Shows the `photo` view with that label; the upload is stored under it |
| `take_photo` | none | Hands-free shot: sets `capture:true` on the pending request, or makes a step-labelled one |
| `list_parts` | `category:str=""` | Catalog parts with SKU, price, stock |
| `get_part_price` | `part:str` (SKU or name) | One part's price and stock |
| `find_part` | `description:str="", use_latest_photo:bool=False` | Up to 5 catalog matches; with a photo the vision model reads part type and printed ratings first |
| `quote_part` | `sku:str, qty:int=1` | Shows the part at the catalog price for Approve/Reject (price never comes from the LLM) |
| `check_sop_photo` | none | P2: vision verdict for latest photo vs current step criteria |
| `cancel_fall_alert` | none | cancels a pending fall alert |

Any tool with no open job (except `start_job`, `cancel_fall_alert`) returns "No open job. Ask for the customer's name and number of units first."

## Agent configuration

- LLM: OpenAI-compatible. Defaults `LLM_URL=https://openrouter.ai/api/v1/chat/completions` (OpenRouter), `LLM_MODEL=openai/gpt-4o-mini`; override with your own endpoint via `LLM_URL`, `LLM_API_KEY`, `LLM_MODEL`. Vision uses the same URL and key with `VISION_MODEL` (default `openai/gpt-4o-mini`).
- ASR: Agora `ares`, `ASR_LANGUAGE` default `en-US`. TTS: `TTS_VENDOR` + `TTS_PARAMS` (JSON), from the hackathon's Agora credits.
- Greeting: "Hi, I'm GigBuddy. Who's the customer today, and how many units?"
- System prompt (exact):

> You are GigBuddy, a voice co-pilot clipped to a Malaysian field technician's shirt. Their hands are busy, so answer in one or two short sentences. Understand English, Malay and Manglish; reply in the language they used. Always: after a job starts, ask the customer for consent to record before anything else and call record_consent. Use get_next_step when they ask what to do next, add_finding when they report a problem or reading, get_job_log when they ask what they did. If work is needed that is not in the quoted job, say so and call request_approval with the item and price; never assume it was approved, check get_job_log. At the end, read back the items and call create_agreement. If you hear they fell or are hurt, ask if they are OK; if they say they are fine, call cancel_fall_alert. Never give electrical or gas safety advice beyond the SOP.

## Configuration (server `.env`)

`PUBLIC_BASE_URL, DEVICE_KEY, MCP_TOKEN, AGORA_APP_ID, AGORA_APP_CERT, AGORA_CUSTOMER_ID, AGORA_CUSTOMER_SECRET, LLM_URL, LLM_API_KEY, LLM_MODEL, VISION_MODEL, ASR_LANGUAGE, TTS_VENDOR, TTS_PARAMS, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, DB_PATH=./gigbuddy.db, PORT=8100`

Firmware (`sdkconfig.local`): `CONFIG_GIGBUDDY_API_BASE`, `CONFIG_GIGBUDDY_DEVICE_ID` (default `mosaico-01`), `CONFIG_GIGBUDDY_DEVICE_KEY`, existing `CONFIG_MYBOT_APP_ID`, `CONFIG_MYBOT_APP_CERT`, Wi-Fi.

## Non-functional

- Screen reflects a tool call within 1.5 s (1 s poll).
- Fall alert fires 15 s after detection unless cancelled; one alert per fall.
- PDPA: no transcript stored without consent; the PDF states consent time.
- Device key and MCP token are required on every device and MCP request; agreement PDFs use unguessable tokens.
- Malaysian names (Malay, Chinese, Tamil) must not crash PDF generation; characters the font cannot draw are replaced.

## Risks

| Risk | Mitigation |
| --- | --- |
| ConvoAI cannot reach `/mcp` or MCP transport mismatch | Smoke test with `curl` + FastMCP client first; fallback to `llm.tools` HTTPS tools hitting the same functions |
| Removing Bot Station breaks the firmware start flow | Keep `bot_station.c` in tree; swap only the calls in `session.c`; flash the stock build first as baseline |
| BMI270 shares the I2C bus with touch/codec | Use the BSP's I2C bus handle, not a new bus |
| Camera not in kit | FR-8 is P2; skip |
| Fall thresholds wrong | Thresholds in Kconfig; tune with logged samples |
| Firmware repo has no license file | Keep provenance (`SOURCE.md`), credit upstream in README, ask Agora staff |
