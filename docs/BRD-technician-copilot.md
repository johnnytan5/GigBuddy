# BRD: Technician Co-Pilot

Nov 28, 2026 · @Tan Hao Wen

A clip-on voice co-pilot on ESP-Mosaico that walks field technicians through the SOP, turns the customer conversation into a signed digital agreement, and calls for help if they fall. It is sold to solo technicians (B2C) first, then to service fleets such as Coway's 5,000+ Codys (B2B).

## Problem and opportunity

Technicians work with dirty hands, often alone and up ladders, and they record jobs on paper or WhatsApp after the fact. That costs them in four places:

- **Disputes:** extra work agreed verbally on site gets contested later ("why RM380, you said RM150"), and "you broke it" claims have no before-photo to answer them.
- **Paperwork:** fleet technicians (for example Coway service staff) fill in forms in several places per visit; solo technicians invoice at night from memory.
- **Skill gaps:** juniors forget SOP steps, and seniors cannot supervise every job.
- **Safety:** falls are the largest cause of occupational accidents in Malaysia, and a technician working alone may not be found quickly.

A phone does not solve this: it needs clean hands, unlocking and typing, and it cannot sense a fall unless it is in a pocket and an app is running. A clip-on device that listens, talks back, sees through a camera and shows the customer a screen does.

## Market and demographics in Malaysia

The addressable workforce is large and mostly informal: 3.21 million own-account workers. One B2B fleet alone, Coway, has more than 5,000 service staff visiting over 2 million accounts. No official headcount of technicians exists, so the figures below are proxies.

| Figure | Value | Source |
| --- | --- | --- |
| Own-account workers (includes solo technicians) | 3.21M (Jul 2025) | [DOSM labour force](https://www.dosm.gov.my/portal-main/release-content/labour-force-statistics-july-2025) |
| Informal employment | 3.28M, 19.8% of employment (2025) | [DOSM informal sector survey](https://www.dosm.gov.my/portal-main/release-content/informal-sector-and-informal-employment-survey-report-2025) |
| Gig workers covered by the Gig Workers Act 2025 | about 1.64M (in force 31 Mar 2026) | [The Vibes](https://www.thevibes.com/articles/news/121349/gig-workers-act-2025-comes-into-force-to-safeguard-1.64-million-platform-based-employees) |
| Coway service staff ("Codys") | 5,000+ (undated) | [Coway Heart Service](https://www.coway.com.my/heartservice) |
| Coway Malaysia customer accounts | 2M+ (estimate, Jul 2026) | [The Star](https://www.thestar.com.my/business/business-news/2026/07/30/carlyles-bet-puts-seoul-water-purifiers-in-spotlight) |
| Coway purifier service interval | every 2 months | [Coway FAQ](https://www.coway.com.my/faq) |
| Aircond pros listed on one platform | 1,503 | [Recommend.my](https://recommend.my/professionals/air-conditioning?page=23) |
| Aircond servicing price | from RM60 per unit | [Recommend.my](https://recommend.my/service/air-conditioning) |
| Falls of persons, occupational accidents | 7,885 accidents, 88 deaths (2020) | [DOSM accident statistics 2020](https://www.dosm.gov.my/portal-main/release-content/big-data-analytics-national-occupational-accident-statistics-2020) |

**Estimate (ours, not a statistic):** 2M Coway accounts × 6 visits a year ≈ 12M service visits a year, or about 2,400 visits per Cody a year. Each of those visits produces a paper or app record today.

**Demographics:** we found no occupation-level data for technicians (age, gender, education). The self-employed group skews toward people without payslips, who struggle to prove income for loans ([StarProperty](https://www.starproperty.my/news/property-news/bank-loan-headaches-for-gig-workers/128261)). This is an open question to validate with technicians.

## Users and buyers

Start with solo technicians to prove the value and collect job data, then sell to fleets that already carry the paperwork, training and dispute costs. Prices below are hypotheses to test.

| Segment | Who | Main gain | Pricing hypothesis |
| --- | --- | --- | --- |
| B2C solo technician | Aircond, plumbing and electrical sole proprietors, often B40/M40 | Fewer disputes, invoice before leaving, job history as income proof, fall alert | Device about RM200 + small monthly fee for cloud AI |
| B2B small shop | 3 to 20 technicians | Owner sees every job, juniors follow SOP by voice, consistent quotes | Per technician per month |
| B2B platform | Recommend.my-style marketplaces | Evidence for customer disputes and the Gig Workers Act grievance process, quality control | Platform subsidises devices for top-rated workers |
| B2B enterprise fleet | Coway, Cuckoo, LG Subscribe, facility-management firms | Paperless digital agreements, audit trail, faster onboarding, worker safety | Fleet contract |

The user is always the technician. The buyer moves from the technician (B2C) to the employer or platform (B2B).

## Feature check

Six of the eight proposed features are worth building. Two should be cut: they distract from the work and weaken the case that this is not just a phone. Speech-to-text, the LLM and text-to-speech run in Agora's cloud; the Mosaico handles mic, speaker, screen, sensors and camera; our backend holds the SOPs, job log and tools.

| # | Feature | Verdict | How it runs | Hardware |
| --- | --- | --- | --- | --- |
| 7 | Digital agreement from the conversation (replaces paper forms like Coway's) | **Must, hero feature** | LLM fills a structured agreement from the talk; customer reviews on screen and taps or signs to confirm; PDF sent by WhatsApp or email | Mic, speaker, touch screen |
| 6 | Transcript and audio recording of the service agreement | **Must** | ConvoAI transcripts stored per job; audio via Agora recording or our backend (to verify); device asks for consent first | Mic |
| 1 | "Recall what I just did" | **Must** | Backend keeps a timestamped job log (findings, photos, steps); tool `get_job_log`, LLM summarises | Mic, speaker, screen |
| 2 | "Teach me the next step" | **Must** | SOP stored in backend; tool `get_next_step` tracks progress; screen shows the step card | Mic, speaker, screen |
| 3 | "Did I do it right per SOP?" | **Should, partial** | Photo at SOP checkpoints, vision LLM checks visible criteria (part fitted, cover closed, gauge reading); technician confirms. Not reliable for subtle faults | Camera module (left slot only) |
| 8 | Fall detection | **Should** | BMI270 accelerometer + gyroscope: free-fall, then impact spike, then stillness; device asks "Are you OK?"; no answer in about 15 s alerts the supervisor. Thresholds need tuning on the device | IMU, speaker, vibration |
| 4 | "I'm bored, talk to me" | **Free, not a feature** | The LLM can already chat; no build effort. Leave out of the pitch: chatting on a ladder is a safety risk | none extra |
| 5 | "Show me brainrot reels" | **Cut** | 480 × 480 screen, no video pipeline, and it contradicts the safety and anti-distraction story | none |

Fall detection only works if the device is worn (clip or headband). A dropped device looks like a fall, so the voice check is what stops false alarms.

## Hackathon MVP and demo flow

Build the four Must features end to end first; add fall detection, then the SOP photo check, only if time remains. Judges never run the code, so the 2-minute video is the product: record it by 15:00.

Demo script (one Coway water dispenser circuit repair, played on a breadboard rig: LED, resistor, servo as the dispense valve):

1. Technician presses the AI button: "Coway dispenser repair for Encik Ali, 1 unit." The device asks for recording consent and the customer agrees.
2. "What's the next step?" The device reads SOP step 5 (test the status LED circuit) aloud and shows it on screen.
3. Technician: "LED tak menyala, resistor hilang. Servo valve stuck." The agent asks one clarifying question and logs 2 findings.
4. Extra work: "Need a new valve servo." The agent quotes SG90 servo RM6.50 from the catalog as outside the agreed quote and turns the screen to the customer, who taps Approve.
5. "Recall what I did." The agent summarises the job in 3 lines.
6. End of job: the screen shows the digital agreement; the customer signs by touch; the PDF arrives on WhatsApp.
7. Fall demo (if built): drop the worn device onto a cushion; it asks "Are you OK?"; no reply triggers an alert on the supervisor's phone.

Stack: MyBot firmware on Mosaico (Agora RTC), Agora ConvoAI for voice, FastAPI backend with MCP tools (`get_next_step`, `add_finding`, `get_job_log`, `request_approval`, `create_agreement`), device polls the backend for screen updates.

## Impact in Malaysia

The impact lands at three levels. The outcomes below are what we will claim and later measure; none are measured yet.

| Level | Outcome | How to measure in a pilot |
| --- | --- | --- |
| Individual technician | Fewer payment disputes; paid before leaving; a job record that can serve as income proof for financing; help if they fall while working alone | Disputes per 100 jobs; days from job to payment; share of jobs with a complete record |
| Corporate fleet | Paperless agreements; consistent SOP compliance; faster onboarding of juniors; an audit trail for warranty and SLA claims | Minutes of paperwork per visit; SOP steps missed; weeks to independent work |
| Social | Safer solo work in the sector with the most fall accidents; financial inclusion for workers without payslips; dispute evidence under the Gig Workers Act 2025 | Fall alerts answered; loans or financing obtained with job records |

At fleet scale the paperwork saving compounds: across our estimate of 12M Coway visits a year, saving even 5 minutes per visit is about 1M working hours a year (our calculation, not a statistic).

## Risks and open questions

The biggest risk today is the voice integration: whether Bot Station lets the agent call our backend tools.

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Bot Station may not expose a custom LLM URL or MCP servers | Agent cannot call our tools | Ask Agora staff first; fallback: start the agent ourselves via the Agents SDK and change the firmware's start flow |
| Camera module may not be in our kit | No photo evidence or SOP photo check | Confirm with organisers; fallback: voice-only findings |
| Recording customers without consent | Breach of PDPA 2010 | Spoken consent at the start, logged with the job |
| Fall detection false alarms | Lost trust | Voice check before alerting; thresholds tuned on the device |
| Wi-Fi only, 65 mAh battery | Not usable all day in the field | Demo on USB power; production on a tethered phone hotspot and a bigger battery |
| On-screen signature is not a court-grade e-signature | Weaker legal standing | Pitch as "fewer disputes", not "legal protection" |

Open questions:

- [ ] Can a Bot Station agent use MCP tools or a custom LLM? (ask Agora staff)
- [ ] Does our kit include the camera module?
- [x] Which SOP do we demo? Coway water dispenser circuit repair (breadboard rig).
- [ ] Interview one or two technicians on paperwork time and disputes per month.

## Sources

Figures come from web search summaries of these pages; open each before quoting it in the pitch.

- [DOSM Labour Force Statistics, Jul 2025](https://www.dosm.gov.my/portal-main/release-content/labour-force-statistics-july-2025)
- [DOSM Informal Sector and Informal Employment Survey 2025](https://www.dosm.gov.my/portal-main/release-content/informal-sector-and-informal-employment-survey-report-2025)
- [DOSM National Occupational Accident Statistics 2020](https://www.dosm.gov.my/portal-main/release-content/big-data-analytics-national-occupational-accident-statistics-2020)
- [The Vibes: Gig Workers Act 2025 in force](https://www.thevibes.com/articles/news/121349/gig-workers-act-2025-comes-into-force-to-safeguard-1.64-million-platform-based-employees)
- [Ius Laboris: Gig Workers Act dispute process](https://iuslaboris.com/insights/malaysias-landmark-gig-workers-act-coming-into-effect/)
- [Coway Heart Service](https://www.coway.com.my/heartservice)
- [Coway FAQ](https://www.coway.com.my/faq)
- [The Star: Coway accounts in Malaysia](https://www.thestar.com.my/business/business-news/2026/07/30/carlyles-bet-puts-seoul-water-purifiers-in-spotlight)
- [Recommend.my aircond professionals](https://recommend.my/professionals/air-conditioning?page=23)
- [Recommend.my aircond service](https://recommend.my/service/air-conditioning)
- [StarProperty: bank loan headaches for gig workers](https://www.starproperty.my/news/property-news/bank-loan-headaches-for-gig-workers/128261)
- [ESP-Mosaico V1.2 user guide](https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32s31/esp-mosaico/user_guide.html)
- [Mosaico MyBot firmware](https://github.com/qiuyanli1990/mosaico-BotStation)
- [Agora: start agent API (tools, MCP)](https://docs.agora.io/en/api-reference/api-ref/conversational-ai/join)
