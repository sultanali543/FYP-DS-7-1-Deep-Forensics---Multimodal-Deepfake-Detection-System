import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import Icon from '../components/Icon.jsx';
import CallPanel from '../components/CallPanel.jsx';
import { Button, Notice, PageHeading, VerdictBadge } from '../components/UI.jsx';
import { boxFromPoints, callSupport, CLIP_SECONDS, createTicker, recordClip, setCaptureRate, shareCall } from '../lib/callRecorder.js';
import { runBatch } from '../lib/batchQueue.js';
import { scorePercent } from '../lib/utils.js';
import { analysisService } from '../services/analysisService.js';

const clock = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit', second: '2-digit' });

export default function CallPage({ isDemo, health, downloading, onSingle, onBatch, onRecord, onOpen, onReport }) {
  const [stream, setStream] = useState(null);
  const [box, setBox] = useState(null);
  const [seconds, setSeconds] = useState(8);
  const [phase, setPhase] = useState('idle');
  const [secondsLeft, setSecondsLeft] = useState(8);
  const [elapsed, setElapsed] = useState(0);
  const [checks, setChecks] = useState([]);
  const [error, setError] = useState('');
  const [floating, setFloating] = useState(null);
  const video = useRef(null);
  const controller = useRef(null);
  const ticker = useRef(null);
  const dragStart = useRef(null);
  const floatingRef = useRef(null);
  const streamRef = useRef(null);
  const [support] = useState(() => isDemo ? null : callSupport());
  const sound = Boolean(stream?.getAudioTracks().length);
  const working = phase === 'recording' || phase === 'checking';
  const ready = Boolean(stream) && health?.ready === true && !working;
  const latest = checks[0];

  const closeFloating = useCallback(() => { floatingRef.current?.close(); floatingRef.current = null; setFloating(null); }, []);
  const endShare = useCallback(() => {
    controller.current?.abort();
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setStream(null); setBox(null); setPhase('idle'); setChecks([]);
    closeFloating();
  }, [closeFloating]);

  useEffect(() => () => { endShare(); ticker.current?.close(); ticker.current = null; }, [endShare]);
  useEffect(() => { if (video.current) video.current.srcObject = stream; }, [stream]);

  async function share() {
    setError('');
    try {
      const next = await shareCall();
      endShare();
      streamRef.current = next;
      next.getVideoTracks()[0].addEventListener('ended', () => { if (streamRef.current === next) endShare(); });
      setStream(next);
      setCaptureRate(next, false);
      analysisService.warmUp();
    } catch (problem) {
      if (problem.name !== 'NotAllowedError' && problem.name !== 'AbortError') setError('The call could not be shared. Try again, or choose the whole screen.');
    }
  }

  async function openFloating() {
    setError('');
    try {
      const small = await window.documentPictureInPicture.requestWindow({ width: 300, height: 270 });
      document.querySelectorAll('link[rel="stylesheet"], style').forEach((sheet) => small.document.head.append(sheet.cloneNode(true)));
      small.document.title = 'Deep Forensics';
      small.document.body.className = 'call-floating';
      small.addEventListener('pagehide', () => { if (floatingRef.current === small) { floatingRef.current = null; setFloating(null); } });
      floatingRef.current = small;
      setFloating(small);
    } catch { setError('The floating button could not open. Use the button on this page instead.'); }
  }

  async function check() {
    if (!ready) return;
    const abort = new AbortController();
    controller.current = abort;
    ticker.current ||= createTicker();
    setError(''); setSecondsLeft(seconds); setPhase('recording');
    analysisService.warmUp();
    let stopClock = () => {};
    try {
      await setCaptureRate(stream, true);
      let clip;
      try { clip = await recordClip({ video: video.current, box, audioTracks: stream.getAudioTracks(), seconds, ticker: ticker.current, onSecond: setSecondsLeft, signal: abort.signal }); }
      finally { setCaptureRate(stream, false); }
      const started = performance.now();
      setElapsed(0); setPhase('checking');
      stopClock = ticker.current.every(1000, () => setElapsed(Math.round((performance.now() - started) / 1000)));
      let record = null;
      let problem = null;
      await runBatch([{ id: clip.name, file: clip }], {
        service: analysisService, signal: abort.signal, concurrency: 1, pollDelay: 700, sleep: ticker.current.sleep,
        onUpdate: (_, change) => { if (change.status === 'failed' && !change.result) problem = change.error; },
        onResult: (value) => { record = value; },
      });
      if (abort.signal.aborted) return;
      if (!record) throw new Error(problem || 'The clip could not be checked. Try again.');
      onRecord(record);
      setChecks((old) => [{ record, clip, waited: Math.round((performance.now() - started) / 1000) }, ...old]);
      setPhase('done');
      analysisService.warmUp();
    } catch (problem) {
      if (problem.name === 'AbortError' || abort.signal.aborted) return;
      setError(problem.message); setPhase('idle');
    } finally { stopClock(); }
  }

  function cancel() { controller.current?.abort(); setPhase(latest ? 'done' : 'idle'); }

  const pointAt = (event) => {
    const area = event.currentTarget.getBoundingClientRect();
    return { x: (event.clientX - area.left) / area.width, y: (event.clientY - area.top) / area.height };
  };

  const panel = <CallPanel {...{ phase, secondsLeft, seconds, elapsed, error, ready, sound, downloading }} result={latest?.record} onCheck={check} onCancel={cancel}
    onOpen={() => { window.focus(); onOpen(latest.record, latest.clip); }} onReport={() => onReport(latest.record.id)} />;

  return <section className="call-page">
    <PageHeading eyebrow="CALL ANALYSIS" title="Check a video call while it is happening.">Record a few seconds of the call and see the result before it ends.</PageHeading>
    <div className="analysis-mode-switch" aria-label="Analysis mode"><button onClick={onSingle}><Icon name="scan" size={17} /> Single video</button><button onClick={onBatch}><Icon name="video" size={17} /> Batch upload</button><span className="active"><Icon name="call" size={17} /> Call analysis</span></div>
    {isDemo ? <Notice tone="amber">Call analysis needs the trained models, so it does not run in demo mode. Follow README.md to start the connected app.</Notice>
      : support ? <Notice tone="amber">{support}</Notice> : <>
        {!health?.ready && <Notice tone="amber">{health?.reason || 'Connecting to the local model…'}</Notice>}
        <Notice>Tell the other person that you will record a few seconds, and get their permission first.</Notice>
        <div className="call-layout">
          <div className="call-setup">
            <div className="call-step"><div><h2>1. Choose the call</h2><p>Pick the call’s browser tab, or the whole screen for WhatsApp or Zoom. Turn on the sound option in the same window.</p></div>
              {stream ? <Button variant="secondary" onClick={endShare} icon="close">Stop sharing</Button> : <Button onClick={share} icon="call" disabled={!health?.ready}>Choose call window</Button>}</div>
            {stream && !sound && <Notice tone="amber">No call sound is shared, so the voice cannot be checked and a call cannot be marked Real. Stop sharing, then choose again with the sound option on.</Notice>}
            <div className={`call-step ${stream ? '' : 'call-waiting'}`}><div><h2>2. Mark the person</h2><p>Drag a box around the other person’s video. Leave your own video outside the box.</p></div>{box && <button className="text-button" onClick={() => setBox(null)}>Use the whole picture</button>}</div>
            {/* The picture stays mounted because it is also the recording source. */}
            <div className="call-preview" hidden={!stream}
              onPointerDown={(event) => { if (working) return; event.currentTarget.setPointerCapture(event.pointerId); dragStart.current = { point: pointAt(event), before: box }; }}
              onPointerMove={(event) => { if (dragStart.current) setBox(boxFromPoints(dragStart.current.point, pointAt(event)) || dragStart.current.before); }}
              onPointerUp={() => { dragStart.current = null; }} onPointerCancel={() => { dragStart.current = null; }}>
              <video ref={video} autoPlay muted playsInline aria-label="Shared call" />
              {box && <span className="call-box" style={{ left: `${box.x * 100}%`, top: `${box.y * 100}%`, width: `${box.width * 100}%`, height: `${box.height * 100}%` }} />}
            </div>
            <div className={`call-step ${stream ? '' : 'call-waiting'}`}><div><h2>3. Go back to the call</h2><p>The floating button stays on top of your call. Click it whenever you want a check.</p></div>
              {'documentPictureInPicture' in window && <Button onClick={floating ? closeFloating : openFloating} variant={floating ? 'secondary' : 'primary'} icon="shield" disabled={!stream}>{floating ? 'Close floating button' : 'Open floating button'}</Button>}</div>
            <fieldset className="call-length" disabled={working}><legend>Recording length</legend>{CLIP_SECONDS.map((value) => <label key={value}><input type="radio" name="call-seconds" checked={seconds === value} onChange={() => setSeconds(value)} /><span>{value} seconds</span></label>)}</fieldset>
          </div>
          <div className="call-side">
            {floating ? <div className="call-elsewhere"><Icon name="external" size={26} /><strong>The button is floating</strong><p>Switch to your call. The button and the result stay on top.</p></div> : <div className="call-inline">{panel}</div>}
            {checks.length > 0 && <div className="call-checks"><h2>This call</h2>{checks.map(({ record, clip, waited }) => <button key={record.id} onClick={() => onOpen(record, clip)}><span><strong>{clock.format(new Date(record.created_at))}</strong><small>Picture {scorePercent(record.final?.visual?.score)}, voice {scorePercent(record.final?.audio?.score)}. Ready in {waited} s</small></span><VerdictBadge verdict={record.final?.verdict} status={record.status} /></button>)}</div>}
          </div>
        </div>
        <p className="batch-footnote">Nothing is recorded until you click the button. Clips stay in this tab until you stop sharing, and the backend deletes its copy after each check. Results are saved in Video sessions. They can be wrong, so do not decide on a customer from this result alone.</p>
      </>}
    {floating && createPortal(panel, floating.document.body)}
  </section>;
}
