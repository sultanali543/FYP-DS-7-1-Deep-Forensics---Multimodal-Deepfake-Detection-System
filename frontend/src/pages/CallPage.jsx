import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import Icon from '../components/Icon.jsx';
import CallPanel from '../components/CallPanel.jsx';
import { SessionRows } from '../components/SessionTable.jsx';
import { Button, Card, Notice, PageHeading } from '../components/UI.jsx';
import { boxFromPoints, callSupport, CLIP_SECONDS, createTicker, recordClip, setCaptureRate, shareCall } from '../lib/callRecorder.js';
import { runBatch } from '../lib/batchQueue.js';
import { analysisService } from '../services/analysisService.js';

export default function CallPage({ isDemo, health, downloading, onRecord, onForget, onOpen, onReport }) {
  const [stream, setStream] = useState(null);
  const [box, setBox] = useState(null);
  const [seconds, setSeconds] = useState(8);
  const [phase, setPhase] = useState('idle');
  const [secondsLeft, setSecondsLeft] = useState(8);
  const [elapsed, setElapsed] = useState(0);
  const [checks, setChecks] = useState([]);
  const [error, setError] = useState('');
  const [floating, setFloating] = useState(null);
  const [live, setLive] = useState(null);
  const video = useRef(null);
  const controller = useRef(null);
  const ticker = useRef(null);
  const dragStart = useRef(null);
  const floatingRef = useRef(null);
  const streamRef = useRef(null);
  const kept = useRef([]); // clips of this call; they are dropped when sharing stops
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
    onForget(kept.current); kept.current = [];
    setStream(null); setBox(null); setPhase('idle'); setChecks([]); setLive(null);
    closeFloating();
  }, [closeFloating, onForget]);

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
      setElapsed(0); setLive(null); setPhase('checking');
      stopClock = ticker.current.every(1000, () => setElapsed(Math.round((performance.now() - started) / 1000)));
      let record = null;
      let problem = null;
      await runBatch([{ id: clip.name, file: clip }], {
        service: analysisService, signal: abort.signal, concurrency: 1, pollDelay: 700, sleep: ticker.current.sleep,
        onUpdate: (_, change) => { if (change.status === 'failed' && !change.result) problem = change.error; if (change.progress) setLive(change.progress); },
        onResult: (value) => { record = value; },
      });
      if (abort.signal.aborted) return;
      if (!record) throw new Error(problem || 'The clip could not be checked. Try again.');
      kept.current.push(record.id);
      onRecord(record, clip);
      setChecks((old) => [record, ...old]);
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

  const panel = <CallPanel {...{ phase, secondsLeft, seconds, elapsed, error, ready, sound, downloading, live }} result={latest} onCheck={check} onCancel={cancel}
    onOpen={() => { window.focus(); onOpen(latest); }} onReport={() => onReport(latest.id)} />;

  return <div className="page call-page">
    <PageHeading title="Call analysis" action={stream && <Button variant="secondary" onClick={endShare}>Stop sharing</Button>}>Check a video call while it is happening. Nothing is recorded until you press the button.</PageHeading>
    {isDemo ? <Notice tone="amber">Call analysis needs the trained models, so it does not run in demo mode. Follow README.md to start the connected app.</Notice>
      : support ? <Notice tone="amber">{support}</Notice> : <>
        {!health?.ready && <Notice tone="amber">{health?.reason || 'Connecting to the local models'}</Notice>}
        <div className={stream ? 'grid two call-grid' : ''}>
          <Card>
            {!stream && <div className="drop drop-tall"><Icon name="call" size={30} /><h2>Choose the call window</h2><p>Pick the browser tab with the call, or the whole screen for WhatsApp or Zoom. Turn on the sound option in the same window.</p><Button onClick={share} disabled={!health?.ready}>Choose call window</Button>{error && <p className="field-error" role="alert">{error}</p>}</div>}
            {/* The picture stays mounted because it is also the recording source. */}
            <div className="call-preview" hidden={!stream}
              onPointerDown={(event) => { if (working) return; event.currentTarget.setPointerCapture(event.pointerId); dragStart.current = { point: pointAt(event), before: box }; }}
              onPointerMove={(event) => { if (dragStart.current) setBox(boxFromPoints(dragStart.current.point, pointAt(event)) || dragStart.current.before); }}
              onPointerUp={() => { dragStart.current = null; }} onPointerCancel={() => { dragStart.current = null; }}>
              <video ref={video} autoPlay muted playsInline aria-label="Shared call" />
              {box && <span className="call-box" style={{ left: `${box.x * 100}%`, top: `${box.y * 100}%`, width: `${box.width * 100}%`, height: `${box.height * 100}%` }} />}
            </div>
            {stream && <><div className="player-controls"><fieldset className="segments" disabled={working}><legend className="visually-hidden">Recording length</legend>{CLIP_SECONDS.map((value) => <button type="button" key={value} aria-pressed={seconds === value} onClick={() => setSeconds(value)}>{value} seconds</button>)}</fieldset>{box && <Button variant="secondary" onClick={() => setBox(null)} disabled={working}>Use the whole picture</Button>}<span className="hint">Drag a box around the other person. Leave your own video outside it.</span></div>
              {!sound && <Notice tone="amber">No call sound is shared, so the voice cannot be checked and the call cannot be marked Real. Stop sharing, then choose again with the sound option on.</Notice>}</>}
          </Card>
          {stream && <div className="stack"><Card className="call-side">{floating ? <div className="call-panel"><Icon name="external" size={28} /><strong>The button is floating</strong><p>Go back to your call. The button and the result stay on top.</p></div> : panel}</Card>
            {'documentPictureInPicture' in window && <Card title="Keep it on top of the call"><p className="hint">A small window with this button stays above your call.</p><Button variant={floating ? 'secondary' : 'primary'} onClick={floating ? closeFloating : openFloating}>{floating ? 'Close floating button' : 'Open floating button'}</Button></Card>}</div>}
        </div>
        {checks.length > 0 && <Card title="Checks in this call"><SessionRows records={checks} onOpen={onOpen} /></Card>}
        <p className="hint">Tell the other person that you will record a few seconds, and get their permission first. Clips stay in this tab until you stop sharing, and the server deletes its copy after each check. Results can be wrong, so do not decide on a customer from this alone.</p>
      </>}
    {floating && createPortal(panel, floating.document.body)}
  </div>;
}
