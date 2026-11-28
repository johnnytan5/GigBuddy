// Demo replay player: Buddy avatar + job screens (mirrors firmware avatar.c / views.c) and the scripted run.
(() => {
/* ---------------- Buddy avatar (mirrors firmware avatar.c) ---------------- */
const cv = document.getElementById('screen'), g = cv.getContext('2d');
const C = { TEAL:'#2EC4B6', TEAL_DARK:'#1A9E92', CORAL:'#FF6B6B', HAT:'#FFC93C', HAT_DARK:'#E0A800', CHEEK:'#FF8FA3', INK:'#1B1B2F',
  TEXT:'#FFFFFF', MUTED:'#9FB3C8', ACCENT:'#FFC93C', GREEN:'#2BB673', RED:'#E5484D', BTN:'#2A2F3A', SIG:'#15181F' };
const EYE_H = 84, reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const ease = p => p < .5 ? 4*p*p*p : 1 - Math.pow(-2*p + 2, 3) / 2;
const loop = (from, to, ms, delay, t0) => now => { if (reduce) return from; let t = now - t0 - delay; if (t < 0) return from;
  t %= 2*ms; const p = t < ms ? t/ms : 2 - t/ms; return from + (to - from) * ease(p); };
const once = (from, to, ms, t0) => now => { const t = now - t0; if (t >= 2*ms || reduce) return from; const p = t < ms ? t/ms : 2 - t/ms; return from + (to-from)*ease(p); };
const S = { mood: null, eyeH: 10, pdx: 0, pdy: 0, psz: 34, hatTy: 0, hatRot: 0, showSmile: true, showMouth: false, showZzz: false, showDots: false, anims: {}, blinkAt: 0, blinkStart: -1 };
function setMood(m) {
  if (m === S.mood) return; S.mood = m; const t = performance.now(); const A = S.anims = {};
  Object.assign(S, { hatTy: 0, hatRot: 0, showSmile: true, showMouth: false, showZzz: false, showDots: false, blinkStart: -1 });
  const eyes = (h, dx, dy, sz) => Object.assign(S, { eyeH: h, pdx: dx, pdy: dy, psz: sz });
  if (m === 'sleepy') { eyes(10, 0, 0, 34); S.hatTy = 10; S.showZzz = true; A.zzz = loop(0, -24, 1400, 0, t); A.body = loop(256, 248, 2200, 0, t); }
  if (m === 'idle') { eyes(EYE_H, 0, 6, 34); A.body = loop(256, 250, 1000, 0, t); }
  if (m === 'listening') { eyes(EYE_H + 8, 0, 0, 36); A.rigTy = loop(0, -18, 180, 0, t); }
  if (m === 'thinking') { eyes(EYE_H, 12, -18, 30); S.hatRot = 8; S.showDots = true; A.dots = [0,1,2].map(i => loop(51, 255, 400, i*200, t)); }
  if (m === 'speaking') { eyes(EYE_H, 0, 4, 34); S.showSmile = false; S.showMouth = true; A.mouth = loop(10, 34, 150, 0, t); A.rigTy = loop(0, -5, 300, 0, t); }
  if (m !== 'sleepy') A.squash = once(256, 220, 75, t);
}
function rr(x, y, w, h, r) { r = Math.min(r, w/2, h/2); g.beginPath(); g.roundRect(x, y, w, h, r); }
function fillRR(x, y, w, h, r, c, a = 1) { g.globalAlpha = a; g.fillStyle = c; rr(x, y, w, h, r); g.fill(); g.globalAlpha = 1; }
const FONT = { 14: [14, 16], 20: [20, 22], 28: [28, 31], 40: [40, 44] };
function wrapLines(s, px, maxW) { g.font = `500 ${px}px Montserrat, sans-serif`; const out = [];
  for (const para of String(s).split('\n')) { let line = '';
    for (const w of para.split(' ')) { const t = line ? line + ' ' + w : w; if (g.measureText(t).width > maxW && line) { out.push(line); line = w; } else line = t; }
    out.push(line); } return out; }
function text(s, px, color, y, w = 440) { const [sz, lh] = FONT[px]; const lines = wrapLines(s, sz, w);
  g.fillStyle = color; g.textAlign = 'center'; g.textBaseline = 'middle'; lines.forEach((l, i) => g.fillText(l, 240, y + lh*i + lh/2)); return y + lh*lines.length; }
function button(label, color, w, h, x, y, pressed = false) { const bx = 240 - w/2 + x, by = 480 - h + y;
  fillRR(bx, by, w, h, h/2, color, pressed ? .6 : 1); g.fillStyle = '#fff'; g.font = '500 20px Montserrat, sans-serif';
  g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(label, bx + w/2, by + h/2 + 1); return { x: bx, y: by }; }
function drawBuddy(now) {
  const A = S.anims, rigTy = A.rigTy ? A.rigTy(now) : 0, sq = A.squash ? A.squash(now) : 256;
  if (S.mood !== 'sleepy' && !reduce && now > S.blinkAt) { S.blinkStart = now; S.blinkAt = now + 3000 + Math.random()*3000; }
  let eyeH = S.eyeH; if (S.blinkStart >= 0 && S.mood !== 'sleepy' && now - S.blinkStart < 120) eyeH = once(S.eyeH, 8, 60, S.blinkStart)(now);
  g.save(); g.translate(90, 60 + rigTy); g.translate(150, 340); g.scale((512 - sq)/256, sq/256); g.translate(-150, -340);
  const bv = A.body ? A.body(now) : 256;
  g.save(); g.translate(20, 100); g.translate(130, 240); g.scale((512 - bv)/256, bv/256); g.translate(-130, -240);
  fillRR(0, 0, 260, 240, 120, C.TEAL_DARK); fillRR(6, 6, 248, 228, 114, C.TEAL);
  for (const ex of [80, 180]) { const x0 = ex - 35, y0 = 100 - eyeH/2; fillRR(x0, y0, 70, eyeH, 999, '#fff');
    if (S.eyeH >= 20) { g.save(); g.beginPath(); g.rect(x0, y0, 70, eyeH); g.clip(); const pcx = ex + S.pdx, pcy = 100 + S.pdy, r = S.psz/2;
      g.fillStyle = C.INK; g.beginPath(); g.arc(pcx, pcy, r, 0, 7); g.fill(); g.fillStyle = '#fff'; g.beginPath(); g.arc(pcx + r - 10, pcy - r + 10, 5, 0, 7); g.fill(); g.restore(); } }
  for (const cx of [42, 218]) fillRR(cx - 18, 140, 36, 20, 999, C.CHEEK, .4);
  if (S.showSmile) { g.strokeStyle = C.INK; g.lineWidth = 7; g.lineCap = 'round'; g.beginPath(); g.arc(130, 142, 31.5, Math.PI/6, 5*Math.PI/6); g.stroke(); }
  if (S.showMouth) { const mh = A.mouth(now); fillRR(108, 182 - mh/2, 44, mh, 14, C.INK); }
  g.restore();
  g.save(); g.translate(40, 34 + S.hatTy); g.translate(110, 100); g.rotate(S.hatRot*Math.PI/180); g.translate(-110, -100);
  fillRR(30, 0, 160, 90, 80, C.HAT); g.save(); rr(30, 0, 160, 90, 0); g.clip(); fillRR(101, 0, 18, 90, 9, C.HAT_DARK); g.restore(); fillRR(0, 78, 220, 22, 11, C.HAT_DARK);
  g.restore();
  if (S.showDots) A.dots.forEach((f, i) => fillRR(274 - 26*i, 4 + 6*i, 16, 16, 8, '#fff', f(now)/255));
  if (S.showZzz) { g.font = '500 28px Montserrat, sans-serif'; g.fillStyle = C.MUTED; g.textAlign = 'right'; g.textBaseline = 'top'; g.fillText('z z', 290, 12 + A.zzz(now)); }
  g.restore();
}

/* ---------------- job screens (mirrors firmware views.c) ---------------- */
let view = { k: 'idle' }, flashAt = -1e9, tap = null;
function drawCamIcon(cx, cy) { g.strokeStyle = '#fff'; g.lineWidth = 2.5; rr(cx - 13, cy - 10, 26, 20, 3); g.stroke();
  g.beginPath(); g.moveTo(cx - 10, cy + 7); g.lineTo(cx - 2, cy - 1); g.lineTo(cx + 3, cy + 4); g.lineTo(cx + 6, cy + 1); g.lineTo(cx + 11, cy + 7); g.stroke(); }
let qrCache = null;
function drawQR(url, x, y, size) {
  if (typeof qrcode !== 'function') { text('Scan for your PDF', 20, '#000', y + size/2 - 11); return; }
  if (!qrCache || qrCache.url !== url) { const q = qrcode(0, 'M'); q.addData(url); q.make(); qrCache = { url, q, n: q.getModuleCount() }; }
  const { q, n } = qrCache, m = size / n; g.fillStyle = '#000';
  for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (q.isDark(r, c)) g.fillRect(x + Math.floor(c*m), y + Math.floor(r*m), Math.ceil(m), Math.ceil(m));
}
function drawView(now) {
  const d = view;
  if (d.k !== 'idle') { g.fillStyle = '#000'; g.fillRect(0, 0, 480, 480); }
  if (d.k === 'photo') {
    text('PHOTO', 20, C.MUTED, 70); text(d.kind, 40, C.ACCENT, 110); text(d.note, 28, C.TEXT, 175);
    const b = button('    Snap', C.GREEN, 200, 90, 0, -80); drawCamIcon(b.x + 52, b.y + 45);
  } else if (d.k === 'approval') {
    text('EXTRA WORK', 20, C.ACCENT, 80); text(d.item, 28, C.TEXT, 120); text(`RM ${d.price.toFixed(2)}`, 40, C.TEXT, 200);
    if (d.done) text('Approved', 20, C.GREEN, 262);
    button('Approve', C.GREEN, 150, 80, -82, -90, d.done); button('Reject', C.RED, 150, 80, 82, -90, d.done);
  } else if (d.k === 'agreement') {
    let y = 52; d.lines.forEach(l => { text(l, 14, C.TEXT, y); y += 20; });
    text(`Total RM ${d.total.toFixed(2)}`, 20, C.ACCENT, y + 4);
    const cy = Math.max(y + 36, 236); g.fillStyle = C.SIG; g.fillRect(90, cy, 300, 120);
    g.strokeStyle = '#fff'; g.lineWidth = 3; g.lineCap = g.lineJoin = 'round';
    const p = d.signStart ? Math.min(1, (now - d.signStart) / 1400) : 0; const total = SIG.reduce((a, s) => a + s.length, 0); let left = Math.floor(p * total);
    for (const s of SIG) { if (left < 2) break; g.beginPath(); s.slice(0, left).forEach(([x, yy], i) => i ? g.lineTo(90 + x, cy + yy) : g.moveTo(90 + x, cy + yy)); g.stroke(); left -= s.length; }
    g.font = '500 14px Montserrat, sans-serif'; g.fillStyle = C.MUTED; g.textAlign = 'center'; g.textBaseline = 'top'; g.fillText('Customer: sign above', 240, cy + 124);
    button('Clear', C.BTN, 120, 60, -70, -30); button('Sign', C.GREEN, 120, 60, 70, -30, d.signed);
  } else if (d.k === 'qr') {
    fillRR(90, 70, 300, 300, 24, '#fff'); drawQR(d.url, 110, 90, 260); text('Scan for your service agreement', 20, C.TEXT, 400);
  }
  const f = (now - flashAt) / 260; if (f >= 0 && f < 1) { g.fillStyle = `rgba(255,255,255,${1 - f})`; g.fillRect(0, 0, 480, 480); }
  if (tap && now - tap.at < 500) { const r = (now - tap.at) / 500; g.strokeStyle = `rgba(255,255,255,${1 - r})`; g.lineWidth = 4; g.beginPath(); g.arc(tap.x, tap.y, 10 + 30*r, 0, 7); g.stroke(); }
}
const LABEL = { before: 'BEFORE', new_part: 'NEW PART', after: 'AFTER' };
const SIG = [[[20,70],[40,40],[60,30],[75,55],[80,85],[95,60],[115,35],[130,62],[140,88],[160,55],[185,40],[205,70]],[[215,60],[240,48],[265,58],[280,40]]];
function frame(now) { g.fillStyle = '#000'; g.fillRect(0, 0, 480, 480); drawBuddy(now); drawView(now); requestAnimationFrame(frame); }

/* ---------------- the script ---------------- */
const PDF = new URL('sample-service-report.pdf', location.href).href;
const AG_LINES = ['Diagnosis and inspection fee RM50.00', 'LED 5 mm green RM0.20'];
const say = (who, t) => ({ say: who, t });
const tool = (name, args, result, fx = null) => ({ tool: name, args, result, fx });
const SCRIPT = [
  say('buddy', "Hi, I'm GigBuddy. Who's the customer today?"),
  say('tech', 'Hi Buddy. Customer is Puan Siti Aminah, her Coway dispenser status light is not on.'),
  tool('start_job', { customer_name: 'Puan Siti Aminah', address: 'No. 8, Jalan USJ 9/5, Subang Jaya' }, 'Job #1 started for Puan Siti Aminah. Ask the customer for recording consent.'),
  say('buddy', 'Job started. Puan Siti, may I record this visit for the service report?'),
  say('cust', 'Yes, you can record.'),
  tool('record_consent', { granted: true }, 'Consent recorded: yes.'),
  say('buddy', 'Thank you. Recording is on.'),
  say('tech', 'Take a before photo of the circuit. Snap.'),
  tool('request_photo', { kind: 'before', note: 'status LED circuit, LED dark' }, 'ph_1 on screen.', { screen: { k: 'photo', kind: 'BEFORE', note: 'status LED circuit, LED dark' } }),
  tool('take_photo', {}, 'Photo ph_1 saved (before).', { snap: 'before', note: 'status LED circuit, LED dark' }),
  say('buddy', 'Before photo saved.'),
  say('tech', 'The green status LED is not lighting at all.'),
  tool('add_finding', { text: 'Green status LED dark on power-on', step_number: 2 }, 'Logged.'),
  say('buddy', 'Noted. Want me to look at the wiring?'),
  say('tech', 'Yes Buddy, look at the circuit. Is it wired right?'),
  tool('look_at_photo', { question: 'Is the green LED wired correctly, with the right polarity and a resistor in series?' },
    'The LED is the right way round and a resistor is in series. The wiring looks correct, but the LED is not lit.'),
  say('buddy', 'Wiring looks right: correct polarity and the resistor is there. The LED itself may be dead.'),
  tool('add_finding', { text: 'Wiring and resistor OK, green LED suspected dead', step_number: 5 }, 'Logged.'),
  say('tech', 'Yeah, LED is burnt. Quote one new green LED.'),
  tool('quote_part', { sku: 'LED-5-GRN', qty: 1 }, 'Approval ap_1 on screen: LED 5 mm green, RM0.20 (catalog price).', { screen: { k: 'approval', item: 'LED 5 mm green', price: 0.20 } }),
  { approve: true },
  say('buddy', 'Puan Siti approved the new green LED, RM 0.20.'),
  say('tech', 'Photo of the new LED before I fit it. Snap.'),
  tool('take_photo', { kind: 'new_part' }, 'Photo ph_2 saved (new part).', { screen: { k: 'photo', kind: 'NEW PART', note: 'new green LED before fitting' }, snap: 'new_part', note: 'new green LED before fitting' }),
  say('buddy', 'New part photo saved.'),
  say('tech', 'Okay new LED in, it lights up green now. After photo, snap.'),
  tool('add_finding', { text: 'Green LED replaced, status light working', step_number: 7 }, 'Logged.'),
  tool('take_photo', { kind: 'after' }, 'Photo ph_3 saved (after).', { screen: { k: 'photo', kind: 'AFTER', note: 'green LED lit' }, snap: 'after', note: 'green LED lit' }),
  say('buddy', 'After photo saved. Nice fix.'),
  say('tech', 'Did I forget anything?'),
  tool('check_progress', {}, 'Logged: steps 2, 5, 7. Not logged: 1 Isolate power, 3 Open panel, 4 Inspect board, 6 Valve actuator, 8 Power-on test.'),
  say('buddy', 'Two things: test the dispense valve, and do a power-on dispense test.'),
  say('tech', 'Valve works and it dispenses fine, I tested it. Okay wrap up: diagnosis fee and the LED.'),
  tool('add_finding', { text: 'Valve and power-on dispense test passed', step_number: 8 }, 'Logged.'),
  tool('create_agreement', { items: [{ sku: 'SVC-DIAG' }, { sku: 'LED-5-GRN' }] }, 'Agreement ag_1 on screen, total RM50.20. Ask the customer to sign.',
    { screen: { k: 'agreement', lines: AG_LINES, total: 50.20 } }),
  say('buddy', 'Puan Siti, that is the diagnosis fee RM 50 and the LED RM 0.20, total RM 50.20. Please sign on the screen.'),
  { sign: true },
  say('buddy', 'Signed, thank you. Scan the QR for your copy.'),
  say('tech', 'Send the report to my supervisor.'),
  tool('send_job_report', {}, 'Service report SR-20261128-0001 sent to the supervisor on Telegram (PDF + 3 photos).', { telegram: true }),
  say('buddy', 'Report SR-20261128-0001 is with your supervisor. Good job today.'),
];

/* ---------------- player ---------------- */
const feed = document.getElementById('feed'), statusEl = document.getElementById('status'), playBtn = document.getElementById('play');
let speed = 1, playing = false, run = 0, idx = 0, elapsed = 0, lastTick = 0;
const WHO = { buddy: ['Buddy', 'buddy'], tech: ['Technician', 'tech'], cust: ['Customer', 'cust'] };
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function add(html, cls) { const el = document.createElement('div'); el.className = cls; el.innerHTML = html; feed.appendChild(el); feed.scrollTop = feed.scrollHeight; }
function wait(ms, my) { return new Promise(res => { let left = ms; let prev = performance.now();
  const step = now => { if (my !== run) return; if (playing) { left -= (now - prev) * speed; } prev = now; left <= 0 ? res() : requestAnimationFrame(step); };
  requestAnimationFrame(step); }); }
function addPhoto(kind, note) { const fig = document.getElementById('photos').children[{ before: 0, new_part: 1, after: 2 }[kind]];
  fig.className = ''; fig.innerHTML = `<img src="photo-${kind}.jpg" alt="${esc(kind)} photo: ${esc(note)}"><figcaption>${LABEL[kind]} · ${esc(note)}</figcaption>`; }
function showTelegram() {
  document.getElementById('tg').innerHTML = `<div class="tg">
    <a class="doc" href="${PDF}" target="_blank" rel="noopener"><span>PDF</span><div>SR-20261128-0001.pdf<small>GigBuddy service report · 2 pages</small></div></a>
    <p>🧰 <b>GigBuddy service report</b> SR-20261128-0001
<b>Puan Siti Aminah</b> · No. 8, Jalan USJ 9/5, Subang Jaya · 1 unit(s)
Technician: Tan Hao Wen · SOP: 4/8 steps · status closed
Findings: Green status LED dark on power-on; Wiring and resistor OK, green LED suspected dead; Green LED replaced, status light working; Valve and power-on dispense test passed
Extra work: LED 5 mm green RM0.20 — approved
Charges: Diagnosis and inspection fee RM50.00; LED 5 mm green RM0.20
<b>Total: RM50.20</b>, signed ✅</p>
    <div class="pages"><a href="${PDF}" target="_blank" rel="noopener"><img src="report-0.jpg" alt="Service report page 1"></a><a href="${PDF}" target="_blank" rel="noopener"><img src="report-1.jpg" alt="Service report page 2"></a></div>
  </div>`; }
async function play(my) {
  while (idx < SCRIPT.length && my === run) {
    const s = SCRIPT[idx];
    if (s.say) {
      const [label, cls] = WHO[s.say];
      if (s.say === 'buddy') { setMood('speaking'); statusEl.textContent = 'Buddy is speaking'; }
      else { setMood('listening'); statusEl.textContent = 'Buddy is listening'; }
      add(`<b>${label}</b>${esc(s.t)}`, `msg ${cls}`);
      await wait(900 + s.t.length * 45, my);
      if (s.say !== 'buddy') { setMood('thinking'); statusEl.textContent = 'Buddy is thinking'; await wait(500, my); }
    } else if (s.tool) {
      setMood('thinking'); statusEl.textContent = `tool: ${s.tool}`;
      add(`→ <code>${s.tool}</code>(${esc(JSON.stringify(s.args).slice(1, -1))})`, 'tool');
      const e = s.fx || {};
      if (e.screen) { view = { ...e.screen }; await wait(1200, my); }
      if (e.snap) {
        if (!e.screen) { view = { k: 'photo', kind: LABEL[e.snap], note: e.note }; await wait(900, my); }
        flashAt = performance.now(); add(`device camera snaps → POST /photo (${e.snap})`, 'dev'); addPhoto(e.snap, e.note);
        await wait(600, my); view = { k: 'idle' };
      }
      if (e.telegram) { await wait(800, my); showTelegram(); }
      await wait(700, my);
      add(`← ${esc(s.result)}`, 'tool');
      await wait(400, my);
    } else if (s.approve) {
      statusEl.textContent = 'Customer taps Approve'; await wait(1200, my);
      tap = { x: 158, y: 350, at: performance.now() }; view.done = true; add('customer taps Approve → POST /action approve ap_1', 'dev'); await wait(1200, my);
      view = { k: 'idle' };
    } else if (s.sign) {
      statusEl.textContent = 'Customer signs on the screen'; await wait(800, my);
      view.signStart = performance.now(); await wait(1700, my);
      tap = { x: 310, y: 420, at: performance.now() }; view.signed = true; add('customer signs → POST /agreement/ag_1/sign → PDF rendered', 'dev'); await wait(700, my);
      view = { k: 'qr', url: PDF }; await wait(1200, my);
    }
    idx++; document.getElementById('prog').style.width = `${100 * idx / SCRIPT.length}%`;
  }
  if (my === run && idx >= SCRIPT.length) { setMood('idle'); statusEl.textContent = 'Done. Open the PDF or scan the QR.'; playing = false; playBtn.textContent = '↺ Replay'; }
}
function reset() { run++; idx = 0; elapsed = 0; feed.innerHTML = ''; view = { k: 'idle' }; setMood('sleepy'); statusEl.textContent = 'Press play';
  document.getElementById('prog').style.width = '0'; document.getElementById('clock').textContent = '0:00';
  document.getElementById('photos').innerHTML = ['before', 'new_part', 'after'].map(k => `<figure class="empty">${LABEL[k].toLowerCase()}</figure>`).join('');
  document.getElementById('tg').innerHTML = '<p class="wait">The service report arrives here when the technician says "send the report".</p>'; }
playBtn.addEventListener('click', () => {
  if (idx >= SCRIPT.length) reset();
  if (!playing && idx === 0 && !feed.children.length) { playing = true; play(run); }
  else playing = !playing;
  playBtn.textContent = playing ? '❚❚ Pause' : '▶ Play';
});
document.getElementById('restart').addEventListener('click', () => { reset(); playing = true; playBtn.textContent = '❚❚ Pause'; play(run); });
document.querySelectorAll('[data-speed]').forEach(b => b.addEventListener('click', () => { speed = Number(b.dataset.speed);
  document.querySelectorAll('[data-speed]').forEach(o => o.setAttribute('aria-pressed', o === b)); }));
setInterval(() => { if (playing) { elapsed += speed; const s = Math.floor(elapsed); document.getElementById('clock').textContent = `${Math.floor(s/60)}:${String(s%60).padStart(2, '0')}`; } }, 1000);
setMood('sleepy');
(document.fonts ? document.fonts.load('500 28px Montserrat') : Promise.resolve()).catch(() => {}).finally(() => requestAnimationFrame(frame));
})();
