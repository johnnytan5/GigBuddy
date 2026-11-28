import Script from "next/script";

// Static markup; public/player.js draws the device screen and plays the scripted run into these ids.
export default function Page() {
  return (
    <>
    <div className="wrap">
      <header>
        <h1>GigBuddy: a voice co-pilot for repair technicians</h1>
        <p>A replay of one real flow: fixing the status-LED circuit of a Coway water dispenser. The technician talks, Buddy listens, calls its tools (job log, camera, vision, parts catalog, agreement) and drives the 480 × 480 Mosaico screen. At the end the customer signs on the device and the supervisor gets the service report on Telegram.</p>
      </header>
      <div className="bar">
        <button id="play" className="primary" type="button">▶ Play</button>
        <button id="restart" type="button">↺ Restart</button>
        <button data-speed="1" type="button" aria-pressed="true">1×</button>
        <button data-speed="2" type="button">2×</button>
        <button data-speed="4" type="button">4×</button>
        <div className="progress" aria-hidden="true"><div id="prog"></div></div>
        <span className="clock" id="clock">0:00</span>
      </div>
    
      <div className="main">
        <section className="mat" aria-label="Simulated ESP-Mosaico device">
          <div className="device">
            <div className="shell"></div><div className="bezel"></div>
            <canvas id="screen" width="480" height="480" aria-label="Device screen"></canvas>
            <div className="aibtn"></div><div className="under" style={{ left: '13.9%' }}></div><div className="under" style={{ left: '62.2%' }}></div>
          </div>
          <div className="status" id="status">Press play</div>
        </section>
        <section className="panel">
          <h2>Conversation and tool calls</h2>
          <div className="feed" id="feed" aria-live="polite"></div>
        </section>
      </div>
    
      <div className="lower">
        <section className="panel">
          <h2>Photo evidence (device camera)</h2>
          <div className="photos" id="photos">
            <figure className="empty">before</figure><figure className="empty">new part</figure><figure className="empty">after</figure>
          </div>
        </section>
        <section className="panel">
          <h2>Supervisor's Telegram</h2>
          <div id="tg"><p className="wait">The service report arrives here when the technician says &quot;send the report&quot;.</p></div>
        </section>
      </div>
      <footer>Scripted replay for viewing without a device. The lines, tool calls and results are taken from a run against the live GigBuddy server; prices come from the parts catalog, never from the model.</footer>
    </div>
      <Script src="https://cdnjs.cloudflare.com/ajax/libs/qrcode-generator/1.4.4/qrcode.min.js" strategy="beforeInteractive" />
      <Script src="/player.js" strategy="afterInteractive" />
    </>
  );
}
