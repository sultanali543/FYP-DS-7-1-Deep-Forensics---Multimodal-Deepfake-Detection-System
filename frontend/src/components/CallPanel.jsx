import { Ring } from './Charts.jsx';
import { Button } from './UI.jsx';
import { average, channelsOf, verdictOf } from '../lib/channels.js';

/** The small panel that stays on top of the call. It also works inside the page. */
export default function CallPanel({ phase, secondsLeft, seconds, elapsed, live, result, error, ready, sound, downloading, onCheck, onCancel, onOpen, onReport }) {
  if (phase === 'recording') return <div className="call-panel" role="status">
    <div className="ring tone-picture" style={{ '--size': '122px' }}><svg viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="52" /><circle className="ring-arc ring-count" cx="60" cy="60" r="52" pathLength="100" style={{ strokeDashoffset: 100 - secondsLeft / seconds * 100 }} /></svg><div><b>{secondsLeft}</b><small>seconds</small></div></div>
    <strong>Recording the call</strong><p>Keep the person in view.</p><Button variant="secondary" onClick={onCancel}>Cancel</Button>
  </div>;
  if (phase === 'checking') {
    const scores = [average(live?.picture?.scores || []), average(live?.voice?.scores || [])];
    return <div className="call-panel" role="status">
      <div className="ring-pair"><Ring value={scores[0]} tone="picture" label="Picture" size={92} empty="..." /><Ring value={scores[1]} tone="voice" label="Voice" size={92} empty="..." /></div>
      <strong>Checking picture and voice</strong><p>{elapsed} s. You can keep talking.</p><Button variant="secondary" onClick={onCancel}>Stop waiting</Button>
    </div>;
  }
  if (phase === 'done' && result) {
    const verdict = verdictOf(result);
    const { picture, voice } = channelsOf(result);
    return <div className="call-panel" role="status">
      <b className={`verdict tone-${verdict.tone}`}>{verdict.name}</b>
      {result.final && <div className="ring-pair"><Ring value={picture.score} tone="picture" label="Picture" size={92} /><Ring value={voice.score} tone="voice" label="Voice" size={92} /></div>}
      <p>{result.final?.reason || result.error || result.reason || 'This clip could not be checked. Mark one clear face and try again.'}</p>
      <Button onClick={onCheck} disabled={!ready}>Check again</Button>
      <div className="row"><Button variant="secondary" onClick={onOpen}>Open result</Button>{result.report_available && <Button variant="secondary" onClick={onReport} disabled={downloading}>{downloading ? 'Preparing' : 'Report'}</Button>}</div>
    </div>;
  }
  return <div className="call-panel">
    <strong className="call-ready">Ready when you are</strong>
    {error ? <p className="field-error" role="alert">{error}</p> : <p>{!ready ? 'Choose the call window first.' : sound ? `Records ${seconds} seconds.` : `Records ${seconds} seconds, without sound.`}</p>}
    <Button onClick={onCheck} disabled={!ready}>Check this call</Button>
  </div>;
}
