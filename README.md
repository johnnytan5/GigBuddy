# GigBuddy

**A clip-on voice co-pilot for field technicians.** GigBuddy listens, talks back, sees through a camera and turns the conversation on site into a signed service agreement and a professional service report. It is built on ESP-Mosaico and Agora Conversational AI.

Team **Romeo & Juliet** (Tan Hao Wen, Lim Jia Le) · Physical AI Hackathon Malaysia 2026

![GigBuddy pitch cover: the ESP-Mosaico showing the GigBuddy home screen](docs/images/pitch-cover.jpg)

---

## Part 1: The business

### The problem

Technicians work with dirty hands, often alone and up ladders. They record jobs on paper or WhatsApp after the fact. That costs them in four places:

- **Disputes.** Extra work agreed verbally on site gets contested later ("why RM380, you said RM150"). "You broke it" claims have no before-photo to answer them.
- **Paperwork.** Fleet technicians fill in forms in several places per visit. Solo technicians invoice at night from memory.
- **Skill gaps.** Juniors forget SOP steps, and seniors cannot supervise every job.
- **Safety.** Falls are the largest cause of occupational accidents in Malaysia (7,885 accidents and 88 deaths in 2020, [DOSM](https://www.dosm.gov.my/portal-main/release-content/big-data-analytics-national-occupational-accident-statistics-2020)). A technician working alone may not be found quickly.

A phone does not solve this. It needs clean hands, unlocking and typing, and it cannot sense a fall unless it is in a pocket with an app running.

### The product

GigBuddy clips onto the technician. They talk to it hands-free while they work. The customer sees and signs on its screen.

| What the technician says or does | What GigBuddy does |
| --- | --- |
| "Customer is Puan Siti, her dispenser light is off." | Opens the job and asks the customer for recording consent |
| Describes what they find while working | Logs each finding quietly, with the time and the SOP step it covers |
| "Look at the LED, is it the right way round?" | Takes a photo and answers from a vision model |
| "Snap a before photo." | Captures photo evidence for the report |
| "Quote one 220 ohm resistor." | Prices the part from the catalog and shows it to the customer to approve on screen |
| "Did I forget anything?" | Checks the job against the SOP and names at most two gaps |
| "Wrap up." | Builds the agreement from catalog prices; the customer signs by touch and gets a QR code for the PDF |
| "Send the report to my supervisor." | Sends the service report PDF and photos to Telegram |
| Falls (impact over 2.5 g, then stillness) | Asks "Are you OK?" and alerts the supervisor if there is no answer in 15 seconds |

GigBuddy is an assistant, not a script. It only brings up the SOP when the technician asks for the next step or whether they missed something.

<table>
<tr>
<td width="50%"><img src="docs/images/home-screen.png" alt="GigBuddy home screen on the 480 by 480 device display: clock, Wi-Fi, session timer, Buddy listening, Stop button and volume"></td>
<td width="50%"><img src="docs/images/device.png" alt="ESP-Mosaico device showing the GigBuddy home screen"></td>
</tr>
<tr>
<td align="center">The device screen during a session (Buddy is listening)</td>
<td align="center">The same screen on the ESP-Mosaico</td>
</tr>
</table>

What the technician and supervisor get at the end of a job:

<table>
<tr>
<td width="62%"><img src="docs/images/service-report.jpg" alt="Service report PDF: customer and job details, SOP steps done, findings, approved parts, charges and total"></td>
<td width="38%"><img src="docs/images/phone-page.jpg" alt="Phone page for a job: SOP steps and the timestamped job log"></td>
</tr>
<tr>
<td align="center">Service report PDF, sent to Telegram and linked by QR (simulated job)</td>
<td align="center">Phone view of a live job, opened from the device's QR code</td>
</tr>
</table>

![Photo evidence taken by the device camera: before, the new part, and after](docs/images/photo-evidence.jpg)

*Photo evidence from the device camera during the breadboard demo: before, the new LED, and after.*

### Who it is for

The user is always the technician. The buyer starts as the technician (B2C) and moves to the employer or platform (B2B). Prices are hypotheses we still need to test.

| Segment | Who | Main gain | Pricing hypothesis |
| --- | --- | --- | --- |
| Solo technician (B2C) | Aircond, plumbing and electrical sole proprietors | Fewer disputes, invoice before leaving, job history as proof of income, fall alert | Device about RM200 plus a small monthly fee for cloud AI |
| Small shop | 3 to 20 technicians | Owner sees every job; juniors follow the SOP by voice; consistent quotes | Per technician per month |
| Platform | Recommend.my-style marketplaces | Evidence for customer disputes and the Gig Workers Act grievance process | Platform subsidises devices for top-rated workers |
| Enterprise fleet | Coway, Cuckoo, LG Subscribe, facility-management firms | Paperless agreements, audit trail, faster onboarding, worker safety | Fleet contract |

### Market in Malaysia

| Figure | Value | Source |
| --- | --- | --- |
| Own-account workers (includes solo technicians) | 3.21M (Jul 2025) | [DOSM](https://www.dosm.gov.my/portal-main/release-content/labour-force-statistics-july-2025) |
| Gig workers covered by the Gig Workers Act 2025 | about 1.64M | [The Vibes](https://www.thevibes.com/articles/news/121349/gig-workers-act-2025-comes-into-force-to-safeguard-1.64-million-platform-based-employees) |
| Coway service staff ("Codys") | 5,000+ | [Coway](https://www.coway.com.my/heartservice) |
| Coway Malaysia customer accounts | 2M+ (estimate) | [The Star](https://www.thestar.com.my/business/business-news/2026/07/30/carlyles-bet-puts-seoul-water-purifiers-in-spotlight) |
| Coway service interval | every 2 months | [Coway FAQ](https://www.coway.com.my/faq) |

**Our estimate, not a statistic:** 2M Coway accounts × 6 visits a year ≈ 12M service visits a year. Each visit produces a paper or app record today. Saving 5 minutes of paperwork per visit adds up to about 1M working hours a year for one fleet.

### Impact

None of these outcomes has been measured yet. The last column says how a pilot would measure them.

| Level | Outcome | How a pilot would measure it |
| --- | --- | --- |
| Technician | Fewer payment disputes; paid before leaving; a job record that can prove income for financing; help after a fall | Disputes per 100 jobs; days from job to payment |
| Fleet | Paperless agreements; consistent SOP compliance; faster onboarding; an audit trail for warranty claims | Minutes of paperwork per visit; SOP steps missed |
| Society | Safer solo work; financial inclusion for workers without payslips; evidence under the Gig Workers Act 2025 | Fall alerts answered; financing obtained with job records |

### The demo

The demo plays a Coway water dispenser repair on a breadboard: a status LED, a resistor, and an SG90 servo standing in for the dispense valve. The technician finds a missing resistor, quotes one, takes before and after photos, checks the SOP and wraps up. The customer signs on the device, and the supervisor gets the report on Telegram. The whole flow takes under two minutes.

The full business case is in [docs/BRD-technician-copilot.md](docs/BRD-technician-copilot.md).

### Risks we know about

| Risk | Mitigation |
| --- | --- |
| Recording customers without consent breaches PDPA 2010 | Spoken consent at the start of every job, logged with the job; live captions only after consent |
| Fall detection false alarms (a dropped device looks like a fall) | A voice check before alerting; the threshold is tunable on the device |
| Wi-Fi only, small battery | Demo on USB power; for production, a phone hotspot and a bigger battery |
| An on-screen signature is not a court-grade e-signature | Pitched as "fewer disputes", not "legal protection" |

---

## Part 2: The technology

### Architecture

![GigBuddy architecture: ESP-Mosaico device, Agora cloud with the ConvoAI voice agent, the GigBuddy server with MCP tools, and outputs to Telegram and the customer's phone](docs/images/architecture.png)

The same flow as a Mermaid diagram:

```mermaid
flowchart LR
  subgraph Device["ESP-Mosaico (firmware/)"]
    MIC[Mic + speaker] --- UI[480×480 touch screen<br/>LVGL]
    CAM[Camera] --- IMU[BMI270 IMU<br/>fall check]
  end
  subgraph Agora["Agora cloud"]
    RTC[RTC channel]
    CONVO[ConvoAI agent<br/>ASR → LLM → TTS]
  end
  subgraph Server["GigBuddy server (server/)"]
    API[FastAPI<br/>device + phone + public API]
    MCP[MCP tools]
    DB[(SQLite<br/>jobs, events, photos,<br/>agreements, parts FTS5)]
  end
  LLM[LLM + vision model<br/>OpenAI-compatible]
  TG[Telegram<br/>supervisor]
  PHONE[Customer / technician phone]

  MIC <-- "audio (WHIP)" --> RTC
  RTC <--> CONVO
  CONVO -- "tool calls" --> MCP
  CONVO --> LLM
  UI -- "poll screen, taps, signature, photos, fall" --> API
  API --> DB
  MCP --> DB
  MCP -- "look_at_photo" --> LLM
  API -- "report PDF + photos" --> TG
  PHONE -- "QR: /m/{token}, /a/{token}.pdf" --> API
```

How a session runs:

1. The technician presses the orange AI button. The device calls `POST /device/{id}/session/start`. The server starts an Agora ConvoAI agent with the system prompt, the voice settings and the server's MCP endpoint, then returns channel credentials.
2. The device joins the Agora channel over WHIP with a string user ID. Speech recognition, the LLM and text-to-speech all run in Agora's cloud.
3. When the agent calls a tool (for example `quote_part`), the tool runs on our server. It writes to SQLite and can change what the device screen shows.
4. The device polls `GET /device/{id}/screen` and draws the current view: the avatar, an SOP step, an approval, the agreement, a QR code, a photo prompt or a fall alert. Taps, signatures, photos and fall events go back through the device API.
5. Prices always come from the parts catalog, never from the LLM.

### Repository layout

| Path | What it is |
| --- | --- |
| `server/` | FastAPI and FastMCP backend: job log, tools, PDF reports, Telegram, phone page |
| `firmware/` | ESP-IDF firmware for ESP-Mosaico, forked from [mosaico-BotStation](https://github.com/qiuyanli1990/mosaico-BotStation) (see [firmware/README.md](firmware/README.md) and [firmware/SOURCE.md](firmware/SOURCE.md)) |
| `demo/` | Next.js page that replays a scripted run with a simulated device screen, so it works without hardware |
| `docs/` | BRD, PRD and implementation plan |

### MCP tools

The voice agent can call these tools. They are defined in `server/app/tools.py`.

| Tool | Purpose |
| --- | --- |
| `start_job`, `record_consent` | Open a job for a customer and log recording consent |
| `add_finding`, `get_job_log` | Log a finding (with its SOP step) and recall the job so far |
| `get_next_step`, `check_progress` | SOP guidance, only when the technician asks |
| `request_photo`, `take_photo` | Show a photo prompt on screen and trigger the camera |
| `look_at_photo` | Take a photo and answer a visual question with the vision model |
| `list_parts`, `get_part_price`, `find_part`, `quote_part` | Search the parts catalog (FTS5) and quote a part to the customer for on-screen approval |
| `request_approval` | Ask the customer to approve extra work on screen |
| `create_agreement` | Build the agreement from catalog SKUs and show it for signature |
| `show_job_link` | Show a QR code for the phone view |
| `send_job_report` | Send the service report PDF and photos to the supervisor's Telegram |
| `cancel_fall_alert` | Cancel a fall alert after the technician says they are fine |

### HTTP endpoints

| Prefix | Who calls it | Routes |
| --- | --- | --- |
| `/device/{id}` | The Mosaico (header `X-Device-Key`) | `GET /screen`, `POST /action`, `POST /agreement/{id}/sign`, `POST /photo`, `POST /fall`, `POST /session/start`, `POST /session/stop` |
| `/mcp/` | Agora ConvoAI (bearer `MCP_TOKEN`) | MCP over streamable HTTP |
| `/m/{token}` | Phone, from a QR code | Live job view, photos, parts list, phone photo upload, sign, report PDF |
| `/a/{token}.pdf` | Customer | Signed service report |
| `/jobs` | Supervisor (`?key=`) | Job list and job detail with photos, log and transcript |
| `/health` | Monitoring | Liveness |

### Run the server locally

Requires Python 3.11 or later.

```sh
cd server
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env          # then fill in the values below
.venv/bin/uvicorn app.main:app --port 8100
```

The main settings in `.env` (all keys are listed in `server/app/config.py`):

| Variable | Purpose |
| --- | --- |
| `PUBLIC_BASE_URL` | The public HTTPS URL Agora and phones use to reach the server |
| `DEVICE_KEY`, `MCP_TOKEN` | Shared secrets for the device API and the MCP endpoint |
| `AGORA_APP_ID`, `AGORA_APP_CERT`, `AGORA_CUSTOMER_ID`, `AGORA_CUSTOMER_SECRET` | Agora project and REST credentials |
| `LLM_PROVIDER` | `custom` (uses `LLM_URL`, `LLM_API_KEY`, `LLM_MODEL`), `openrouter` or `meta` |
| `VISION_MODEL` | Model for `look_at_photo` and part recognition |
| `ASR_VENDOR`, `ASR_LANGUAGE` | Speech recognition (Agora-managed Deepgram by default) |
| `TTS_VENDOR`, `TTS_VOICE` | Text-to-speech (empty `TTS_VENDOR` means Agora-managed MiniMax) |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Where service reports go |
| `ENABLE_STRING_UID` | Keep `true`: the device joins with a string user ID |

Keep `.env` out of git. It holds every secret the server uses.

### Tests and scripts

```sh
cd server
.venv/bin/python -m pytest -q                 # unit and integration tests (no network)
.venv/bin/python scripts/e2e_live.py          # end-to-end checks against the live server
.venv/bin/python scripts/simulate_run.py      # full scripted repair: real LLM and tools, simulated device
.venv/bin/python scripts/prompt_eval.py       # try the system prompt with fake tool results
.venv/bin/python scripts/resend_report.py 12  # re-render job 12's PDF and resend its report
```

`simulate_run.py` sends a real Telegram report, marked "SIMULATED RUN".

### Deploy

The server runs under systemd behind an HTTPS reverse proxy. The unit file is `server/deploy/gigbuddy.service` and expects the code in `/root/gigbuddy/server` with a `.venv` and `.env` there. After copying new code, run `systemctl restart gigbuddy`.

### Firmware

Build and install steps, including the Mosaico IDEA packaging, are in [firmware/README.md](firmware/README.md). In short, the firmware:

- joins the Agora channel over duplex WHIP;
- polls the server for the screen and draws it in LVGL;
- uploads camera photos and touch signatures;
- runs the BMI270 fall check.

### Demo page

```sh
cd demo
npm install
npm run dev
```

The page replays one recorded repair on a simulated 480 × 480 screen, with the tool calls, photos and the final report. It is static, so it can be hosted on Vercel without the server.

### Built with

ESP-Mosaico (ESP32-S31), ESP-IDF, LVGL, Agora RTC and Conversational AI, FastAPI, FastMCP, SQLite FTS5, fpdf2, httpx, the Telegram Bot API and Next.js.

## License

See [LICENSE](LICENSE). Third-party firmware components are listed in [firmware/THIRD_PARTY.md](firmware/THIRD_PARTY.md).
